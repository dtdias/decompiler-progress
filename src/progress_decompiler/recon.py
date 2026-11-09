"""Reconstruction experiment: decode R-code, generate ABL, recompile, compare bytes.

For every case the original source is compiled twice, the decoder sees only the resulting R-code, the
generator sees only the decoded program, and the generated source is compiled twice at the same path.
Equality is judged on bytes inside the verified segment ranges after masking every byte that is
volatile between compiles (inside either pair of repeats, or in any derivation cell). Nothing is
executed: OpenEdge only compiles, and the R-code is only read.

Cases are of three kinds. ``gate`` cases decide the result. ``control`` cases must be refused by the
decoder (a decode is a false positive and fails). ``exploratory`` cases are reported and never gate.
The plan (code hashes, case plan, derivation mask) is frozen in a JSON file before the holdout runs;
a changed decoder, generator or harness invalidates it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import random
import tempfile

from . import openedge
from .assign_decoder import DecodeResult, decode_assign_literals
from .assign_generator import generate_source
from .encoding import write_reconstructed_source
from .opcode_stride import DECLARED_VARIABLES, derivation_volatile_mask, file_sha256, load_cells
from .samples import assert_safe_output_directory
from .segments import parse_segments_from_bytes, verified_segment_ranges

PLAN_FORMAT = "progress-r-reconstruction-plan-v1"
RESULT_FORMAT = "progress-r-reconstruction-result-v1"
PROFILES = ("normal", "min-size")
CONTROL_PROCEDURE = "FixedExperimentControl"
BODY_PROCEDURE = "StrideProbe"
SOURCE_STEM = "program"
REPEATS = 2
ROUNDS_DECLARED = 2
FROZEN_FILES = ("assign_rules.py", "assign_decoder.py", "assign_generator.py", "recon.py")


@dataclass(frozen=True)
class ReconCase:
    case_id: str
    kind: str  # "gate" | "control" | "exploratory"
    names: tuple[str, ...]
    statements: tuple[str, ...]
    expect: tuple[tuple[str, str], ...]  # (profile, "identical" | "unknown" | "report")

    def __post_init__(self) -> None:
        if self.kind not in {"gate", "control", "exploratory"}:
            raise ValueError("unknown case kind")
        if len(self.names) != len(DECLARED_VARIABLES):
            raise ValueError("a case declares exactly twelve variables")

    def expectation(self, profile: str) -> str:
        return dict(self.expect)[profile]


def _assigns(names: tuple[str, ...], pairs: tuple[tuple[int, int], ...]) -> tuple[str, ...]:
    return tuple(f"ASSIGN {names[number - 1]} = {literal}." for number, literal in pairs)


def recon_source(case: ReconCase) -> str:
    """Original controlled source: the shape the decoder is allowed to understand."""
    declarations = "".join(f"DEFINE VARIABLE {name} AS INTEGER NO-UNDO.\r\n" for name in case.names)
    body = "".join(f"  {statement}\r\n" for statement in case.statements)
    return (
        "/* Reconstruction holdout, round 2. */\r\n"
        + declarations
        + f"PROCEDURE {CONTROL_PROCEDURE}:\r\n  RETURN.\r\nEND PROCEDURE.\r\n"
        + f"PROCEDURE {BODY_PROCEDURE}:\r\n"
        + body
        + "END PROCEDURE.\r\n"
    )


_BOTH = lambda value: (("normal", value), ("min-size", value))  # noqa: E731
_GATE_PAIRS: tuple[tuple[str, tuple[tuple[int, int], ...]], ...] = (
    ("n2-zero-one", ((11, 2147483647), (5, 0))),
    ("n3-int-max", ((8, 1), (8, 2), (2, 3))),
    ("n4-zeros", ((10, 0), (10, 0), (4, 0), (1, 0))),
    ("n5-mixed", ((7, 31337), (3, 4660), (9, 1450744508), (7, 1073741824), (12, 2147483645))),
    (
        "n7-boundaries",
        ((2, 1), (4, 126), (6, 129), (8, 32766), (10, 32769), (12, 8388607), (1, 2147483647)),
    ),
    (
        "n12-permutation",
        (
            (3, 508114207), (10, 36420915), (6, 871003562), (1, 24819037), (12, 640215388), (8, 193557420),
            (4, 77281904), (11, 359804661), (2, 925116073), (7, 14260598), (9, 482733119), (5, 60975342),
        ),
    ),
    (
        "n19-repeats",
        tuple(
            zip(
                (6, 6, 1, 11, 3, 9, 9, 2, 12, 5, 5, 5, 8, 4, 10, 10, 7, 1, 12),
                (254, 257, 65534, 65537, 16777214, 16777218, 2000000, 87654321, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23),
            )
        ),
    ),
)
_REORDERED_NAMES = (
    "quebecVal01", "romeoValue2", "sierraVal03", "tangoValue4", "uniformV005", "papaValue06",
    "oscarValue7", "novemberV08", "limaValue09", "kiloValue10", "julietVal11", "indiaValu12",
)


def _build_cases() -> tuple[ReconCase, ...]:
    names = DECLARED_VARIABLES
    cases: list[ReconCase] = [
        ReconCase(f"gate-{label}", "gate", names, _assigns(names, pairs), _BOTH("identical"))
        for label, pairs in _GATE_PAIRS
    ]
    cases.append(
        ReconCase(
            "gate-n1-single",
            "gate",
            names,
            _assigns(names, ((9, 777001),)),
            (("normal", "unknown"), ("min-size", "identical")),
        )
    )
    cases.append(
        ReconCase(
            "explore-names-reordered",
            "exploratory",
            _REORDERED_NAMES,
            _assigns(_REORDERED_NAMES, ((8, 101), (2, 202), (11, 303), (1, 404), (8, 505))),
            _BOTH("report"),
        )
    )
    cases.append(
        ReconCase(
            "explore-no-assign-keyword",
            "exploratory",
            names,
            tuple(f"{names[number - 1]} = {literal}." for number, literal in ((6, 71), (10, 83), (3, 97))),
            _BOTH("report"),
        )
    )
    cases += [
        ReconCase("control-increment-n4", "control", names, tuple(f"ASSIGN {names[3]} = {names[3]} + 1." for _ in range(4)), _BOTH("unknown")),
        ReconCase("control-negative-n3", "control", names, _assigns(names, ((4, 9), (5, -1), (6, 10))), _BOTH("unknown")),
        ReconCase("control-over-domain-n20", "control", names, _assigns(names, tuple(((index * 5) % 12 + 1, 3000 + index) for index in range(20))), _BOTH("unknown")),
        ReconCase("control-over-domain-n24", "control", names, _assigns(names, tuple(((index * 7) % 12 + 1, 4000 + index) for index in range(24))), _BOTH("unknown")),
        ReconCase(
            "control-variable-copy",
            "control",
            names,
            (f"ASSIGN {names[6]} = 21.", f"ASSIGN {names[7]} = {names[6]}.", f"ASSIGN {names[8]} = 23."),
            _BOTH("unknown"),
        ),
        ReconCase(
            "control-if-statement",
            "control",
            names,
            (
                f"ASSIGN {names[2]} = 5.",
                f"IF {names[2]} = 5 THEN ASSIGN {names[3]} = 6.",
                f"ASSIGN {names[4]} = 7.",
            ),
            _BOTH("unknown"),
        ),
    ]
    return tuple(cases)


RECON_CASES = _build_cases()


# --------------------------------------------------------------------------------------------
# Freezing
# --------------------------------------------------------------------------------------------


def _json_sha256(payload: object) -> str:
    return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")).hexdigest()


def code_hashes(package_directory: Path | None = None) -> dict[str, str]:
    """SHA-256 of the frozen modules with line endings normalised, so a checkout cannot change them."""
    directory = package_directory or Path(__file__).resolve().parent
    hashes: dict[str, str] = {}
    for name in FROZEN_FILES:
        data = (directory / name).read_bytes().replace(b"\r\n", b"\n")
        hashes[name] = sha256(data).hexdigest()
    return hashes


def case_plan() -> list[dict[str, object]]:
    return [
        {
            "case_id": case.case_id,
            "kind": case.kind,
            "expect": dict(case.expect),
            "source_sha256": sha256(recon_source(case).encode("cp850")).hexdigest(),
        }
        for case in RECON_CASES
    ]


def freeze_plan(derivation_reports: dict[str, Path]) -> dict[str, object]:
    """Pre-register the experiment: code, cases, gate and the derivation volatile mask per profile."""
    if set(derivation_reports) != set(PROFILES):
        raise ValueError("a derivation report is required for each profile")
    masks: dict[str, list[list[object]]] = {}
    report_hashes: dict[str, str] = {}
    for profile, report_path in derivation_reports.items():
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if report["openedge"]["compile_mode"] != profile or report["manifest"].get("phase") != "derivation":
            raise ValueError(f"{report_path} is not the {profile} derivation report")
        cells, errors = load_cells(report, report_path.resolve().parent)
        if errors or not cells:
            raise ValueError(f"derivation artifacts for {profile} are not verifiable: {errors[:2]}")
        masks[profile] = sorted([range_id, position] for range_id, position in derivation_volatile_mask(cells))
        report_hashes[profile] = file_sha256(report_path)
    cases = case_plan()
    return {
        "format": PLAN_FORMAT,
        "result_class": "metadata",
        "claim": "Pre-registration of the reconstruction holdout; frozen before any holdout compilation.",
        "frozen_at": datetime.now(timezone.utc).isoformat(),
        "code_sha256": code_hashes(),
        "cases_sha256": _json_sha256(cases),
        "cases": cases,
        "derivation_report_sha256": report_hashes,
        "derivation_volatile_mask": masks,
        "rounds_declared": ROUNDS_DECLARED,
        "gate": (
            "every gate case decodes, recompiles, and matches the original byte for byte inside every "
            "verified segment range (and in file length) after masking volatile bytes; every control is "
            "refused by the decoder; every R-code under the reference corpus is refused; corrupted "
            "inputs never raise. Exploratory cases never gate."
        ),
    }


# --------------------------------------------------------------------------------------------
# Compile and compare
# --------------------------------------------------------------------------------------------


def _ranges(data: bytes) -> dict[str, tuple[int, int]] | None:
    try:
        return {item.range_id: (item.offset, item.size) for item in verified_segment_ranges(parse_segments_from_bytes(data))}
    except (ValueError, IndexError):
        return None


class _Compiler:
    def __init__(self, config: openedge.OpenEdgeConfig, compile_mode: str, compile_source: Path, workspace: Path, driver: Path):
        self.config = config
        self.compile_mode = compile_mode
        self.compile_source = compile_source
        self.workspace = workspace
        self.driver = driver
        self.counter = 0

    def compile(self, source_bytes: bytes) -> bytes | None:
        self.compile_source.write_bytes(source_bytes)
        self.counter += 1
        workdir = self.workspace / f"slot-{self.counter}"
        (workdir / "temp").mkdir(parents=True, exist_ok=True)
        result = openedge._compile_with_retries(
            self.compile_source, self.driver, self.config, workdir, compiler=openedge._compile_one
        )
        return result["r_code"].read_bytes() if "r_code" in result else None


def _program_signature(result: DecodeResult) -> object:
    if result.program is None:
        return None
    program = result.program
    return (
        program.profile,
        program.variables,
        tuple((procedure.name for procedure in program.procedures)),
        tuple((statement.variable, statement.literal) for statement in program.statements),
    )


def _mask_positions(mask: set[tuple[str, int]], ranges: dict[str, tuple[int, int]]) -> set[int]:
    return {ranges[range_id][0] + position for range_id, position in mask if range_id in ranges}


def compare_in_ranges(
    original: bytes,
    recompiled: bytes,
    ranges: dict[str, tuple[int, int]],
    masked: set[int],
) -> dict[str, object]:
    """Byte comparison restricted to verified ranges; ``masked`` file offsets are not compared."""
    compared = 0
    skipped = 0
    different: list[dict[str, object]] = []
    for range_id, (offset, size) in sorted(ranges.items(), key=lambda item: item[1][0]):
        for position in range(offset, offset + size):
            if position in masked:
                skipped += 1
                continue
            compared += 1
            if position >= len(recompiled) or original[position] != recompiled[position]:
                different.append(
                    {
                        "range": range_id,
                        "relative": position - offset,
                        "original": original[position],
                        "recompiled": recompiled[position] if position < len(recompiled) else None,
                    }
                )
    outside = [
        position
        for position in range(min(len(original), len(recompiled)))
        if original[position] != recompiled[position]
        and not any(offset <= position < offset + size for offset, size in ranges.values())
    ]
    return {
        "bytes_compared": compared,
        "bytes_masked": skipped,
        "different_in_ranges": len(different),
        "differences": different[:8],
        "same_file_length": len(original) == len(recompiled),
        "outside_range_differences": len(outside),
        "outside_range_first": outside[:8],
    }


def _text_matches_original(generated: str, original: str) -> bool:
    def normalise(text: str) -> list[str]:
        return [line for line in text.replace("\r\n", "\n").split("\n") if line and not line.startswith("/*")]

    return normalise(generated) == normalise(original)


def _item(item_id: str, status: str, **detail: object) -> dict[str, object]:
    return {"item": item_id, "status": status, **detail}


def run_case(
    case: ReconCase,
    profile: str,
    compiler: _Compiler,
    mask: set[tuple[str, int]],
    artifacts: Path,
) -> dict[str, object]:
    """Compile, decode, regenerate and compare one case in one profile."""
    expectation = case.expectation(profile)
    item_id = f"{case.kind}:{case.case_id}"
    source = recon_source(case)
    original_source = source.encode("cp850")
    directory = artifacts / case.case_id
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "original.p").write_bytes(original_source)
    originals = [compiler.compile(original_source) for _ in range(REPEATS)]
    if any(data is None for data in originals):
        return _item(item_id, "inconclusive", reason="the original source did not compile")
    first, second = originals  # type: ignore[misc]
    for index, data in enumerate(originals, start=1):
        (directory / f"original-{index}.r").write_bytes(data)  # type: ignore[arg-type]
    decoded = decode_assign_literals(first)
    again = decode_assign_literals(second)
    detail: dict[str, object] = {
        "expected": expectation,
        "decoded": decoded.status == "decoded",
        "decode_reason": decoded.reason,
        "original_sha256": [sha256(data).hexdigest() for data in originals],  # type: ignore[arg-type]
    }
    if _program_signature(decoded) != _program_signature(again):
        return _item(item_id, "fail", reason="decoding differs between two compiles of the same source", **detail)

    if decoded.program is None:
        if expectation == "unknown":
            return _item(item_id, "pass", **detail)
        status = "reported" if expectation == "report" else "fail"
        return _item(item_id, status, reason=decoded.reason or "decoder refused a supported case", **detail)
    if expectation == "unknown":
        return _item(item_id, "fail", reason="false positive: the decoder accepted an out-of-family input", **detail)

    generated = generate_source(decoded.program)
    generated_path = directory / "generated.p"
    write_reconstructed_source(generated_path, generated)
    generated_bytes = generated_path.read_bytes()
    recompiled = [compiler.compile(generated_bytes) for _ in range(REPEATS)]
    detail["generated_sha256"] = sha256(generated_bytes).hexdigest()
    detail["text_matches_original"] = _text_matches_original(generated, source)
    detail["procedure_names"] = [procedure.name for procedure in decoded.program.procedures]
    if any(data is None for data in recompiled):
        return _item(item_id, "fail" if expectation == "identical" else "reported", reason="the generated source did not compile", **detail)
    third, fourth = recompiled  # type: ignore[misc]
    for index, data in enumerate(recompiled, start=1):
        (directory / f"recompiled-{index}.r").write_bytes(data)  # type: ignore[arg-type]
    ranges = _ranges(first)
    if ranges is None or _ranges(third) != ranges or _ranges(second) != ranges or _ranges(fourth) != ranges:
        return _item(item_id, "fail" if expectation == "identical" else "reported", reason="verified segment ranges differ between original and recompiled", **detail)
    masked = (
        {i for i in range(min(len(first), len(second))) if first[i] != second[i]}
        | {i for i in range(min(len(third), len(fourth))) if third[i] != fourth[i]}
        | _mask_positions(mask, ranges)
    )
    comparison = compare_in_ranges(first, third, ranges, masked)
    # The mask must never hide a decoded element: those bytes are what the experiment is about.
    hidden = sorted(
        {
            position
            for statement in decoded.program.statements
            for provenance in (statement.literal_provenance, statement.target_provenance)
            for position in range(provenance.offset, provenance.offset + provenance.length)
            if position in masked
        }
    )
    detail.update(comparison)
    detail["masked_decoded_bytes"] = hidden[:8]
    identical = comparison["different_in_ranges"] == 0 and comparison["same_file_length"] and not hidden
    if expectation == "report":
        return _item(item_id, "reported", identical=identical, **detail)
    return _item(item_id, "pass" if identical else "fail", identical=identical, **detail)


def corpus_control(corpus: Path) -> dict[str, object]:
    """Every R-code in the read-only reference corpus must be refused."""
    decoded: list[str] = []
    total = 0
    for path in sorted(corpus.rglob("*.r")) if corpus.is_dir() else []:
        total += 1
        if decode_assign_literals(path.read_bytes()).status == "decoded":
            decoded.append(path.name)
    if total == 0:
        return _item("control:reference-corpus", "reported", reason="no .r files found", files=0)
    return _item("control:reference-corpus", "fail" if decoded else "pass", files=total, decoded=decoded[:5])


def corruption_control(data: bytes, seed: int = 20260511, flips: int = 400) -> dict[str, object]:
    """Truncations are refused and arbitrary byte flips never raise."""
    generator = random.Random(seed)
    problems: list[str] = []
    for cut in (0, 1, 64, 200, 912, len(data) // 2, len(data) - 1):
        try:
            if decode_assign_literals(data[:cut]).status != "unknown":
                problems.append(f"truncation at {cut} decoded")
        except Exception as error:  # noqa: BLE001 - any exception from untrusted input is a failure
            problems.append(f"truncation at {cut} raised {type(error).__name__}")
    decoded = 0
    for _ in range(flips):
        mutated = bytearray(data)
        mutated[generator.randrange(len(mutated))] ^= generator.randrange(1, 256)
        try:
            decoded += decode_assign_literals(bytes(mutated)).status == "decoded"
        except Exception as error:  # noqa: BLE001
            problems.append(f"flip raised {type(error).__name__}: {error}")
            break
    return _item("control:corruption", "fail" if problems else "pass", flips=flips, still_decoded=decoded, problems=problems[:5])


# --------------------------------------------------------------------------------------------
# Runner
# --------------------------------------------------------------------------------------------


def run_reconstruction_holdout(
    output_directory: Path,
    config: openedge.OpenEdgeConfig,
    plan_path: Path,
    *,
    compile_mode: str,
    compile_directory: Path,
    corpus_directory: Path = Path("referencias"),
    plan_sha256: str | None = None,
) -> dict[str, object]:
    """Run the frozen reconstruction plan in one compile profile."""
    if compile_mode not in PROFILES:
        raise ValueError("compile_mode must be normal or min-size")
    result: dict[str, object] = {
        "format": RESULT_FORMAT,
        "result_class": "metadata",
        "claim": "Recompilation equality check of decoded controlled samples; no behavior is executed.",
        "compile_mode": compile_mode,
        "plan_sha256": file_sha256(plan_path),
        "items": [],
        "errors": [],
    }
    errors: list[str] = result["errors"]  # type: ignore[assignment]

    def inconclusive(message: str) -> dict[str, object]:
        errors.append(message)
        result["status"] = "inconclusive"
        return result

    if plan_sha256 is not None and result["plan_sha256"] != plan_sha256.lower():
        return inconclusive("plan file SHA-256 differs from the frozen value")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan.get("format") != PLAN_FORMAT:
        return inconclusive("not a reconstruction plan")
    if plan["code_sha256"] != code_hashes():
        return inconclusive("decoder, generator, rules or harness changed after the plan was frozen")
    if plan["cases"] != case_plan() or plan["cases_sha256"] != _json_sha256(case_plan()):
        return inconclusive("case plan differs from the frozen plan")
    openedge.validate_openedge_config(config)
    assert_safe_output_directory(output_directory, corpus_directory)
    assert_safe_output_directory(compile_directory, corpus_directory)
    output_directory.mkdir(parents=True, exist_ok=True)
    compile_directory.mkdir(parents=True, exist_ok=True)
    mask = {(range_id, int(position)) for range_id, position in plan["derivation_volatile_mask"][compile_mode]}

    driver = output_directory / "_compile_driver.p"
    driver.write_bytes(openedge.controlled_driver_source(compile_mode).encode("cp850"))
    items: list[dict[str, object]] = []
    first_gate_bytes: bytes | None = None
    try:
        with tempfile.TemporaryDirectory(prefix="progress-r-reconstruction-") as temporary_directory:
            compiler = _Compiler(
                config,
                compile_mode,
                compile_directory / f"{SOURCE_STEM}.p",
                Path(temporary_directory),
                driver,
            )
            artifacts = output_directory / "raw-artifacts"
            for case in RECON_CASES:
                items.append(run_case(case, compile_mode, compiler, mask, artifacts))
            sample = artifacts / "gate-n5-mixed" / "original-1.r"
            if sample.exists():
                first_gate_bytes = sample.read_bytes()
    finally:
        driver.unlink(missing_ok=True)
    if first_gate_bytes is not None:
        items.append(corruption_control(first_gate_bytes))
    items.append(corpus_control(corpus_directory))
    failed = [item for item in items if item["status"] == "fail"]
    unresolved = [item for item in items if item["status"] == "inconclusive"]
    gated = [item for item in items if item["status"] in {"pass", "fail"}]
    result.update(
        {
            "openedge": {
                "executable_sha256": sha256(config.executable.read_bytes()).hexdigest(),
                "compile_mode": compile_mode,
                "flags": openedge.CONTROLLED_COMPILER_FLAGS,
            },
            "compile_source": str(compiler.compile_source),
            "gated_items": len(gated),
            "failed_items": len(failed),
            "inconclusive_items": len(unresolved),
            "status": "inconclusive" if unresolved and not failed else ("fail" if failed else "pass"),
            "items": items,
        }
    )
    return result
