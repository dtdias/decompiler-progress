"""Authorized, isolated OpenEdge compilation experiments."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import platform

from .binary_diff import diff_r_code
from .corpus import extract_procedures
from .samples import write_controlled_experiments, write_stability_experiments, write_stability_holdout
from .literal_hypothesis import file_sha256, locate_candidate, profile_fingerprint, read_frozen_rule
from .stability import analyze_case, derive_stable_case_deltas, observed_volatile_spans


DRIVER_SOURCE = """DEFINE VARIABLE sourcePath AS CHARACTER NO-UNDO.
DEFINE VARIABLE outputDirectory AS CHARACTER NO-UNDO.
DEFINE VARIABLE statusPath AS CHARACTER NO-UNDO.
DEFINE VARIABLE messageIndex AS INTEGER NO-UNDO.

ASSIGN
  sourcePath = ENTRY(1, SESSION:PARAMETER, "|")
  outputDirectory = ENTRY(2, SESSION:PARAMETER, "|")
  statusPath = ENTRY(3, SESSION:PARAMETER, "|").

COMPILE VALUE(sourcePath) SAVE INTO VALUE(outputDirectory) NO-ERROR.

OUTPUT TO VALUE(statusPath).
PUT UNFORMATTED "ERROR=" ERROR-STATUS:ERROR SKIP.
PUT UNFORMATTED "MESSAGE_COUNT=" ERROR-STATUS:NUM-MESSAGES SKIP.
DO messageIndex = 1 TO ERROR-STATUS:NUM-MESSAGES:
  PUT UNFORMATTED ERROR-STATUS:GET-MESSAGE(messageIndex) SKIP.
END.
OUTPUT CLOSE.
QUIT.
"""


@dataclass(frozen=True)
class OpenEdgeConfig:
    executable: Path
    dlc: Path
    wrkdir: Path
    timeout_seconds: int = 120
    version: str = "unknown"


class OpenEdgeConfigurationError(ValueError):
    pass


def validate_openedge_config(config: OpenEdgeConfig) -> None:
    if not config.executable.is_file():
        raise OpenEdgeConfigurationError(f"OpenEdge executable not found: {config.executable}")
    if not config.dlc.is_dir():
        raise OpenEdgeConfigurationError(f"OpenEdge DLC not found: {config.dlc}")
    if not config.wrkdir.is_dir():
        raise OpenEdgeConfigurationError(f"OpenEdge WRKDIR not found: {config.wrkdir}")
    if not 1 <= config.timeout_seconds <= 3600:
        raise OpenEdgeConfigurationError("timeout_seconds must be from 1 to 3600")


def _compile_one(source: Path, driver: Path, config: OpenEdgeConfig, workdir: Path) -> dict[str, object]:
    output_directory = workdir / "rcode"
    output_directory.mkdir(parents=True, exist_ok=True)
    for old_output in output_directory.glob("*.r"):
        old_output.unlink()
    status_path = workdir / "compiler.status"
    status_path.unlink(missing_ok=True)
    command = [
        str(config.executable),
        "-b",
        "-p",
        str(driver),
        "-param",
        "|".join((str(source), str(output_directory), str(status_path))),
        "-T",
        str(workdir / "temp"),
        "-cpinternal",
        "IBM850",
        "-cpstream",
        "IBM850",
    ]
    environment = os.environ.copy()
    environment.update(
        {
            "DLC": str(config.dlc),
            "WRKDIR": str(config.wrkdir),
            "PATH": str(config.dlc / "bin") + os.pathsep + environment.get("PATH", ""),
            "PROPATH": str(source.parent),
        }
    )
    try:
        process = subprocess.run(
            command,
            cwd=workdir,
            env=environment,
            capture_output=True,
            text=True,
            timeout=config.timeout_seconds,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"status": "compiler_timeout", "source": source.name}
    result: dict[str, object] = {
        "status": "runtime_failed" if process.returncode else "compiled",
        "return_code": process.returncode,
        "stdout": process.stdout[-4000:],
        "stderr": process.stderr[-4000:],
        "source": source.name,
    }
    if not status_path.is_file():
        result["status_missing"] = True
        if process.returncode == 0:
            result["status"] = "status_missing"
    else:
        result["compiler_status"] = status_path.read_text(encoding="cp850", errors="replace")[-4000:]
        if "ERROR=YES" in str(result["compiler_status"]).upper():
            result["status"] = "compiler_error"
    r_code = output_directory / f"{source.stem}.r"
    if process.returncode == 0 and r_code.is_file() and result["status"] == "compiled":
        data = r_code.read_bytes()
        result.update(
            {
                "r_code": r_code,
                "r_code_size": len(data),
                "r_code_sha256": sha256(data).hexdigest(),
                "procedures": [item.name for item in extract_procedures(r_code)],
            }
        )
    elif process.returncode == 0:
        result["status"] = "r_code_missing"
    return result


def _profile(config: OpenEdgeConfig, driver: Path, manifest: dict[str, object]) -> dict[str, object]:
    profile = {
        "openedge_version": config.version,
        "executable_sha256": sha256(config.executable.read_bytes()).hexdigest(),
        "driver_sha256": sha256(driver.read_bytes()).hexdigest(),
        "flags": ["-b", "-cpinternal", "IBM850", "-cpstream", "IBM850"],
        "platform": platform.platform(),
        "manifest_sha256": sha256(
            json.dumps(manifest, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest(),
    }
    profile["profile_fingerprint_sha256"] = profile_fingerprint(profile)
    return profile


def _span_offsets(delta: dict[str, object]) -> set[int]:
    offsets: set[int] = set()
    for span in delta.get("stable_delta_spans", []):
        left = span["left_span"]
        offsets.update(range(left["start"], left["end"]))
    return offsets


def _summarize_axes(deltas: list[dict[str, object]]) -> dict[str, object]:
    literal_sets = [_span_offsets(item) for item in deltas if item.get("changed_axis") == "literal" and item.get("role") == "derivation"]
    target_sets = [_span_offsets(item) for item in deltas if item.get("changed_axis") == "target" and item.get("role") == "derivation"]
    literal_union = set().union(*literal_sets) if literal_sets else set()
    literal_consistent = set.intersection(*literal_sets) if literal_sets else set()
    target_union = set().union(*target_sets) if target_sets else set()
    return {
        "literal_consistent": sorted(literal_consistent),
        "literal_inconsistent": sorted(literal_union - literal_consistent),
        "target_only": sorted(target_union - literal_union),
        "shared_confounded": sorted(target_union & literal_union),
    }


def _candidate_literal_offsets(deltas: list[dict[str, object]]) -> set[int]:
    literal = [_span_offsets(item) for item in deltas if item.get("changed_axis") == "literal" and item.get("role") == "derivation"]
    target = [_span_offsets(item) for item in deltas if item.get("changed_axis") == "target" and item.get("role") == "derivation"]
    return set.union(*literal) - set.union(*target) if literal and target else set()


def _summarize_diff(diff: dict[str, object], left_label: str, right_label: str) -> dict[str, object]:
    result = dict(diff)
    result["left"]["path"] = left_label
    result["right"]["path"] = right_label
    return result


def run_openedge_experiments(
    output_directory: Path,
    config: OpenEdgeConfig,
) -> dict[str, object]:
    """Compile paired sources twice, compare outputs, then delete temporary R-code."""
    validate_openedge_config(config)
    manifest = write_controlled_experiments(output_directory)
    driver_source = output_directory / "_compile_driver.p"
    driver_source.write_bytes(DRIVER_SOURCE.encode("cp850"))
    experiments: list[dict[str, object]] = []
    with tempfile.TemporaryDirectory(prefix="progress-r-openedge-") as temporary_directory:
        root = Path(temporary_directory)
        for item in manifest["experiments"]:
            runs: dict[str, list[dict[str, object]]] = {"baseline": [], "variant": []}
            paths: dict[str, list[Path]] = {"baseline": [], "variant": []}
            for side in ("baseline", "variant"):
                source = output_directory / item[f"{side}_source"]
                for repeat in (1, 2):
                    workdir = root / item["identifier"] / side / str(repeat)
                    (workdir / "temp").mkdir(parents=True, exist_ok=True)
                    result = _compile_one(source, driver_source, config, workdir)
                    runs[side].append({key: value for key, value in result.items() if key != "r_code"})
                    if "r_code" in result:
                        paths[side].append(result["r_code"])
            summary: dict[str, object] = {
                "identifier": item["identifier"],
                "construct": item["construct"],
                "procedure_name": item["procedure_name"],
                "runs": runs,
            }
            for side in ("baseline", "variant"):
                if len(paths[side]) == 2:
                    repeat_diff = diff_r_code(paths[side][0], paths[side][1])
                    summary[f"{side}_repeatability"] = {
                        "deterministic": runs[side][0].get("r_code_sha256") == runs[side][1].get("r_code_sha256"),
                        "diff": _summarize_diff(repeat_diff, f"{side}.repeat1", f"{side}.repeat2"),
                    }
            if len(paths["baseline"]) == 2 and len(paths["variant"]) == 2:
                variant_diff = diff_r_code(paths["baseline"][0], paths["variant"][0])
                summary["baseline_variant_diff"] = _summarize_diff(
                    variant_diff, "baseline.r", "variant.r"
                )
            experiments.append(summary)
    driver_source.unlink(missing_ok=True)
    return {
        "result_class": "metadata",
        "claim": "OpenEdge controlled compilation and byte differential evidence; no opcode interpretation claimed.",
        "openedge": {
            "executable": str(config.executable),
            "dlc": str(config.dlc),
            "wrkdir": str(config.wrkdir),
            "timeout_seconds": config.timeout_seconds,
        },
        "manifest": manifest,
        "experiments": experiments,
    }


def run_stability_experiments(
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    repeats: int = 5,
    batches: int = 2,
) -> dict[str, object]:
    """Measure observed byte volatility and conservative case deltas."""
    if not 3 <= repeats <= 20:
        raise ValueError("repeats must be from 3 to 20")
    if not 1 <= batches <= 5:
        raise ValueError("batches must be from 1 to 5")
    validate_openedge_config(config)
    manifest = write_stability_experiments(output_directory)
    driver_source = output_directory / "_compile_driver.p"
    driver_source.write_bytes(DRIVER_SOURCE.encode("cp850"))
    profile = _profile(config, driver_source, manifest)
    observations: dict[str, list[bytes]] = {item["case_id"]: [] for item in manifest["cases"]}
    run_records: list[dict[str, object]] = []
    try:
        with tempfile.TemporaryDirectory(prefix="progress-r-stability-") as temporary_directory:
            outer = Path(temporary_directory)
            runnable_cases = {
                item["case_id"]
                for item in manifest["cases"]
                if item["changed_axis"] != "holdout"
            }
            for batch in range(1, batches + 1):
                batch_root = outer / f"batch-{batch}"
                for repeat in range(1, repeats + 1):
                    for item in manifest["cases"]:
                        if item["case_id"] not in runnable_cases:
                            continue
                        source = output_directory / item["source_file"]
                        workdir = batch_root / "canonical"
                        workdir.mkdir(parents=True, exist_ok=True)
                        (workdir / "temp").mkdir(parents=True, exist_ok=True)
                        canonical_source = workdir / "program.p"
                        canonical_source.write_bytes(source.read_bytes())
                        result = _compile_one(canonical_source, driver_source, config, workdir)
                        record = {
                            "batch": batch,
                            "repeat": repeat,
                            "case_id": item["case_id"],
                            "source_sha256": item["source_sha256"],
                            **{key: value for key, value in result.items() if key != "r_code"},
                        }
                        if "r_code" in result:
                            data = result["r_code"].read_bytes()
                            observations[item["case_id"]].append(data)
                            record.update({"r_code_size": len(data), "r_code_sha256": sha256(data).hexdigest()})
                        run_records.append(record)
    finally:
        driver_source.unlink(missing_ok=True)

    case_reports: dict[str, dict[str, object]] = {}
    volatility: dict[str, list] = {}
    for item in manifest["cases"]:
        case_id = item["case_id"]
        report = (
            analyze_case(case_id, observations[case_id])
            if observations[case_id]
            else {
                "case_id": case_id,
                "observation_count": 0,
                "observed_sizes": [],
                "coordinate_model": "inconclusive",
                "observed_volatile_spans": [],
                "observed_stable_byte_count": 0,
                "stable_span_digest": None,
                "status": "no-observations",
            }
        )
        case_reports[case_id] = {**report, "changed_axis": item["changed_axis"]}
    for case_id, data in observations.items():
        _, spans = observed_volatile_spans(data) if data else ("inconclusive", [])
        volatility[case_id] = spans

    deltas = []
    case_by_id = {item["case_id"]: item for item in manifest["cases"]}
    for comparison in manifest["comparisons"]:
        left_case = comparison["left_case"]
        right_case = comparison["right_case"]
        deltas.append(
            {
                **derive_stable_case_deltas(
                    left_case,
                    observations[left_case],
                    right_case,
                    observations[right_case],
                    volatility[left_case],
                    volatility[right_case],
                    changed_axis=comparison["axis"],
                    comparison_id=comparison["comparison_id"],
                ),
                "role": comparison["role"],
                "left_source_sha256": case_by_id[left_case]["source_sha256"],
                "right_source_sha256": case_by_id[right_case]["source_sha256"],
            }
        )
    candidate_offsets = _candidate_literal_offsets(deltas)
    field_observations: dict[str, list[str]] = {}
    if len(candidate_offsets) == 2 and candidate_offsets == set(range(min(candidate_offsets), min(candidate_offsets) + 2)):
        field_start = min(candidate_offsets)
        field_observations = {
            case_id: sorted({data[field_start : field_start + 2].hex() for data in values})
            for case_id, values in observations.items()
            if values
        }
    return {
        "result_class": "metadata",
        "claim": "Observed repeat stability and controlled case deltas only; no opcode semantics, procedure-body recovery, or source reconstruction claimed.",
        "profile": profile,
        "repeats_per_batch": repeats,
        "batches": batches,
        "manifest": manifest,
        "runs": run_records,
        "cases": case_reports,
        "case_deltas": deltas,
        "axis_summary": _summarize_axes(deltas),
        "field_observations": field_observations,
    }


def run_literal_holdout(
    rule_path: Path,
    rule_sha256: str,
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    repeats: int = 5,
    batches: int = 2,
) -> dict[str, object]:
    """Blindly validate a frozen rule; never fit or modify it."""
    if repeats != 5 or batches != 2:
        raise ValueError("holdout requires exactly 5 repeats and 2 batches")
    validate_openedge_config(config)
    rule = read_frozen_rule(rule_path, rule_sha256)
    output_directory.mkdir(parents=True, exist_ok=True)
    holdout = write_stability_holdout(output_directory)
    if holdout["source_sha256"] != rule["preregistered_holdout"]["source_sha256"]:
        raise ValueError("holdout source SHA-256 mismatch")
    driver_source = output_directory / "_compile_driver.p"
    driver_source.write_bytes(DRIVER_SOURCE.encode("cp850"))
    current_profile = _profile(config, driver_source, {"format": "holdout-profile"})
    if current_profile["profile_fingerprint_sha256"] != rule["profile"]["profile_fingerprint_sha256"]:
        driver_source.unlink(missing_ok=True)
        raise ValueError("compiler profile fingerprint mismatch")
    expected = rule["preregistered_holdout"]["expected_hex"]
    runs: list[dict[str, object]] = []
    try:
        with tempfile.TemporaryDirectory(prefix="progress-r-literal-holdout-") as temporary_directory:
            outer = Path(temporary_directory)
            source = output_directory / holdout["source_file"]
            for batch in range(1, batches + 1):
                workdir = outer / f"batch-{batch}" / "canonical"
                for repeat in range(1, repeats + 1):
                    workdir.mkdir(parents=True, exist_ok=True)
                    (workdir / "temp").mkdir(parents=True, exist_ok=True)
                    canonical_source = workdir / "program.p"
                    canonical_source.write_bytes(source.read_bytes())
                    result = _compile_one(canonical_source, driver_source, config, workdir)
                    record: dict[str, object] = {
                        "batch": batch,
                        "repeat": repeat,
                        "compile_status": result.get("status"),
                        "return_code": result.get("return_code"),
                    }
                    if "r_code" in result:
                        data = result["r_code"].read_bytes()
                        matches = locate_candidate(data, rule)
                        record["locator_match_count"] = len(matches)
                        if len(matches) == 1:
                            start, actual = matches[0]
                            record.update({
                                "field_start": start,
                                "field_end_exclusive": start + len(actual),
                                "expected_hex": expected,
                                "actual_hex": actual.hex(),
                                "outcome": "matched" if actual.hex() == expected else "mismatch",
                            })
                        else:
                            record["outcome"] = "inconclusive_locator"
                    else:
                        record["outcome"] = "inconclusive_compilation"
                    runs.append(record)
    finally:
        driver_source.unlink(missing_ok=True)
    matched = sum(item.get("outcome") == "matched" for item in runs)
    status = "holdout_prediction_supported" if matched == len(runs) == 10 else (
        "hypothesis_refuted" if all(item.get("outcome") == "mismatch" for item in runs) else "inconclusive_locator"
    )
    return {
        "format": "progress-r-literal-holdout-result-v1",
        "result_class": "metadata",
        "claim": "Blind test of a frozen profile-scoped candidate literal-storage prediction; no opcode or instruction-operand interpretation.",
        "frozen_rule": {"rule_id": rule["rule_id"], "sha256": rule_sha256},
        "profile_match": True,
        "source_hash_match": True,
        "runs": runs,
        "summary": {
            "required_observations": 10,
            "successful_observations": sum(item.get("compile_status") == "compiled" for item in runs),
            "matched_observations": matched,
            "status": status,
        },
        "not_claimed": [
            "confirmed literal-pool boundaries",
            "instruction operand decoding",
            "opcode decoding",
            "ASSIGN reconstruction",
            "functional decompilation",
        ],
        "rule_sha256_after_run": file_sha256(rule_path),
    }
