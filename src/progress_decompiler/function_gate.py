"""Isolated, opt-in behavioural comparison of decoded functions against source oracles.

Derived from gate.py SHA-256 5117d7c7a2cac3dbb77cc4ef5881f3572920da9980d1eabe866216d1fd344a8a.
Only generated drivers and harnesses are executed; input R-code is never executed.
The harness executes copied oracle function bodies. Treat those bodies as executable
code and run this gate only on explicitly authorized, reviewed source oracles.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from itertools import islice, product
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from . import function_decoder, openedge
from .encoding import write_bytes_atomically
from .samples import assert_safe_output_directory

VECTORS = {
    "INTEGER": ("0", "1", "-1", "255", "65535", "2147483647", "?"),
    "CHARACTER": ("?", '""', '"  abc  "', '"x"', '"?"', '" a b "'),
    "LOGICAL": ("TRUE", "FALSE", "?"),
}
IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_-]*\Z")


def parameter_vectors(types: list[str]) -> list[tuple[str, ...]]:
    return list(islice(product(*(VECTORS[t.upper()] for t in types)), 64))


def extract_oracle_function(source: str, name: str) -> str | None:
    if not IDENTIFIER.fullmatch(name):
        return None
    matches = list(re.finditer(rf"\bFUNCTION\s+{re.escape(name)}\s+RETURNS\b.*?\bEND\s+FUNCTION\s*\.", source, re.I | re.S))
    return matches[0].group(0) if len(matches) == 1 else None


def build_harness(name: str, reconstructed: str, oracle: str, parameter_types: list[str]) -> tuple[str, list[tuple[str, ...]]]:
    if not IDENTIFIER.fullmatch(name):
        raise ValueError("invalid function name")
    vectors = parameter_vectors(parameter_types)
    pattern = rf"\bFUNCTION\s+{re.escape(name)}\b"
    rec, rec_count = re.subn(pattern, f"FUNCTION Rec_{name}", reconstructed, count=1, flags=re.I)
    ora, ora_count = re.subn(pattern, f"FUNCTION Ora_{name}", oracle, count=1, flags=re.I)
    if rec_count != 1 or ora_count != 1:
        raise ValueError("function declaration missing")
    lines = ["DEFINE VARIABLE vR AS CHARACTER NO-UNDO.", "DEFINE VARIABLE vO AS CHARACTER NO-UNDO.", rec, ora, "OUTPUT TO VALUE(SESSION:PARAMETER)."]
    for i, args in enumerate(vectors):
        joined = ", ".join(args)
        lines += [f'vR = STRING(Rec_{name}({joined})). IF vR = ? THEN vR = "<?>".',
                  f'vO = STRING(Ora_{name}({joined})). IF vO = ? THEN vO = "<?>".',
                  f'PUT UNFORMATTED "{i}|" (IF vR = vO THEN "SAME" ELSE "DIFF") SKIP.']
    lines += ["OUTPUT CLOSE.", "QUIT."]
    return "\n".join(lines) + "\n", vectors


def _hash(data: bytes) -> str:
    return sha256(data).hexdigest()


def _p_bytes(source: str) -> bytes:
    return source.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\r\n").encode("cp850", errors="strict")


def _parameter_types(abl: str) -> list[str]:
    match = re.search(r"\bRETURNS\s+\w+\s*\((.*?)\)\s*:", abl, re.I | re.S)
    if not match:
        raise ValueError("unsupported function signature")
    params = match.group(1).strip()
    if not params:
        return []
    result = []
    for param in params.split(","):
        match = re.fullmatch(r"\s*INPUT\s+([A-Za-z][A-Za-z0-9_-]*)\s+AS\s+(INTEGER|CHARACTER|LOGICAL)\s*", param, re.I)
        if not match:
            raise ValueError("unsupported parameter")
        result.append(match.group(2).upper())
    return result


def run_function_gate(paths: list[Path], *, corpus_root: Path, output_dir: Path, config: openedge.OpenEdgeConfig) -> dict:
    corpus_root = corpus_root.resolve()
    output_dir = output_dir.resolve()
    assert_safe_output_directory(output_dir, corpus_root)
    openedge.validate_openedge_config(config)
    output_dir.mkdir(parents=True, exist_ok=False)
    summary = {"rule_id": function_decoder.RULE_ID, "rule_sha256": function_decoder.RULE_SHA256, "files": []}
    for path in sorted((Path(p).resolve() for p in paths), key=str):
        data = path.read_bytes()
        entry = {"r_code": str(path), "r_sha256": _hash(data), "functions": []}
        try:
            items = function_decoder.decode_functions(data)
        except Exception as error:
            entry.update(status="refused", reason=f"{type(error).__name__}: {error}")
            summary["files"].append(entry)
            continue
        if not items:
            continue
        entry["functions"] = [dict(item) for item in items]
        summary["files"].append(entry)
        decoded = [item for item in entry["functions"] if item["status"] == "decoded"]
        if not decoded:
            continue
        try:
            relative = path.relative_to(corpus_root)
            oracle_path = corpus_root / relative.with_suffix(".p")
        except ValueError:
            relative = Path(f"external-{_hash(str(path).encode('utf-8'))[:16]}") / path.name
            candidates = sorted(corpus_root.rglob(path.stem + ".p"))
            oracle_path = candidates[0] if len(candidates) == 1 else None
        out = output_dir / relative.parent / relative.stem
        out.mkdir(parents=True, exist_ok=False)
        source = "\n\n".join(item["abl"] for item in sorted(decoded, key=lambda item: item["block_offset"])) + "\n"
        source_bytes = _p_bytes(source)
        out_source = out / f"{path.stem}-reconstructed.p"
        out_source.write_bytes(source_bytes)
        entry["reconstructed_p_sha256"] = _hash(source_bytes)
        with tempfile.TemporaryDirectory(prefix="progress-function-gate-") as tmp:
            work = Path(tmp)
            (work / "temp").mkdir()
            reconstructed_path = work / out_source.name
            reconstructed_path.write_bytes(source_bytes)
            driver = work / "driver.p"
            driver.write_bytes(_p_bytes(openedge.controlled_driver_source("normal")))
            compilation = openedge._compile_one(reconstructed_path, driver, config, work)
            compilation.pop("r_code", None)
            entry["compilation"] = compilation
            oracle_source = oracle_path.read_bytes().decode("cp850") if oracle_path is not None and oracle_path.is_file() else None
            entry["oracle_sha256"] = _hash(oracle_path.read_bytes()) if oracle_source is not None else None
            for item in decoded:
                item["calls"] = []
                oracle = extract_oracle_function(oracle_source, item["name"]) if oracle_source is not None else None
                if oracle is None:
                    item["behaviour"] = "no-oracle"
                    continue
                if compilation.get("status") != "compiled":
                    item["behaviour"] = "compile-failed"
                    continue
                try:
                    types = _parameter_types(item["abl"])
                    harness, vectors = build_harness(item["name"], item["abl"], oracle, types)
                    harness_bytes = _p_bytes(harness)
                except (KeyError, ValueError, UnicodeEncodeError) as error:
                    item.update(behaviour="unsupported", reason=str(error))
                    continue
                harness_path = work / "harness.p"
                harness_path.write_bytes(harness_bytes)
                (out / f"{item['name']}-harness.p").write_bytes(harness_bytes)
                item["harness_sha256"] = _hash(harness_bytes)
                result_path = work / "result.txt"
                result_path.unlink(missing_ok=True)
                environment = os.environ.copy()
                environment.update(DLC=str(config.dlc), WRKDIR=str(config.wrkdir), PATH=str(config.dlc / "bin") + os.pathsep + environment.get("PATH", ""), PROPATH=str(work))
                try:
                    process = subprocess.run([str(config.executable), "-b", "-p", str(harness_path), "-param", str(result_path), "-T", str(work / "temp"), "-cpinternal", "IBM850", "-cpstream", "IBM850"], cwd=work, env=environment, capture_output=True, timeout=config.timeout_seconds, check=False, shell=False)
                except subprocess.TimeoutExpired:
                    item["behaviour"] = "timeout"
                    continue
                item["run_return_code"] = process.returncode
                item["run_stdout"] = process.stdout.decode("cp850", errors="replace")[-4000:]
                item["run_stderr"] = process.stderr.decode("cp850", errors="replace")[-4000:]
                rows = result_path.read_text(encoding="cp850").splitlines() if result_path.is_file() else []
                expected = [f"{i}|" for i in range(len(vectors))]
                if process.returncode or len(rows) != len(vectors) or any(not (row == prefix + "SAME" or row == prefix + "DIFF") for row, prefix in zip(rows, expected)):
                    item.update(behaviour="run-failed", rows=rows)
                    continue
                item["calls"] = [{"arguments": list(args), "status": row.split("|")[1]} for args, row in zip(vectors, rows)]
                item["behaviour"] = "diff" if any(call["status"] == "DIFF" for call in item["calls"]) else "same"
    statuses = Counter(item["status"] for entry in summary["files"] for item in entry["functions"])
    behaviours = Counter(item.get("behaviour") for entry in summary["files"] for item in entry["functions"] if item["status"] == "decoded")
    calls = Counter(call["status"] for entry in summary["files"] for item in entry["functions"] for call in item.get("calls", []))
    summary["totals"] = {"files_with_decoded": sum(any(item["status"] == "decoded" for item in entry["functions"]) for entry in summary["files"]), "functions": dict(statuses), "refused_reasons": dict(Counter(item.get("reason", "unknown") for entry in summary["files"] for item in entry["functions"] if item["status"] == "refused")), "behaviours": dict(behaviours), "calls": dict(calls), "compilations": dict(Counter(entry["compilation"]["status"] for entry in summary["files"] if "compilation" in entry))}
    write_bytes_atomically(output_dir / "gate-summary.json", (json.dumps(summary, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    return summary
