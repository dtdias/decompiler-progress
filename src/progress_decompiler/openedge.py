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
from typing import Callable

from .binary_diff import diff_r_code
from .corpus import extract_procedures
from .samples import (
    ASSIGN_INSTRUCTION_PATH_DERIVATION_CASES,
    ASSIGN_INSTRUCTION_PATH_DERIVATION_COMPARISONS,
    ASSIGN_INSTRUCTION_PATH_HOLDOUT_CASES,
    ASSIGN_INSTRUCTION_PATH_HOLDOUT_COMPARISONS,
    OPCODE_COUNT_ALIGNED_DERIVATION_EXPERIMENTS,
    OPCODE_COUNT_ALIGNED_HOLDOUT_EXPERIMENTS,
    OPCODE_COUNT_PATH_MATRIX_HOLDOUT_CASES,
    OPCODE_BOUNDARY_HOLDOUT_EXPERIMENTS,
    OPCODE_COUNT_DERIVATION_EXPERIMENTS,
    OPCODE_COUNT_HOLDOUT_EXPERIMENTS,
    OPCODE_HOLDOUT_EXPERIMENTS,
    ControlledExperiment,
    write_assign_instruction_experiments,
    write_assign_instruction_holdouts,
    write_assign_instruction_path_matrix,
    write_assign_operand_experiments,
    write_assign_operand_holdouts,
    write_controlled_experiments,
    write_opcode_count_path_matrix,
    write_stability_experiments,
    write_stability_holdout,
)
from .literal_hypothesis import file_sha256, locate_candidate, profile_fingerprint, read_frozen_rule
from .assign_operand_hypothesis import (
    analyze_assign_operand_report,
    expected_holdout_fields,
    file_sha256 as assign_file_sha256,
    locate_field,
    read_frozen_rule as read_frozen_assign_rule,
)
from .assign_instruction_hypothesis import (
    COMPILE_MODES,
    OBSERVATIONS_PER_CASE,
    analyze_assign_instruction_report,
    file_sha256 as instruction_file_sha256,
    locate_frame,
    read_frozen_rule as read_frozen_instruction_rule,
)
from .stability import analyze_case, derive_stable_case_deltas, observed_volatile_spans
from .segments import segment_byte_evidence


MAX_COMPILE_ATTEMPTS = 3
RETRYABLE_COMPILE_STATUSES = frozenset(
    {"runtime_failed", "compiler_timeout", "status_missing"}
)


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


ASSIGN_COMPILER_FLAGS = ["-b", "-cpinternal", "IBM850", "-cpstream", "IBM850"]
CONTROLLED_COMPILER_FLAGS = ["-b", "-cpinternal", "IBM850", "-cpstream", "IBM850"]


ASSIGN_DRIVER_SOURCE = """DEFINE VARIABLE sourcePath AS CHARACTER NO-UNDO.
DEFINE VARIABLE outputDirectory AS CHARACTER NO-UNDO.
DEFINE VARIABLE statusPath AS CHARACTER NO-UNDO.
DEFINE VARIABLE listingPath AS CHARACTER NO-UNDO.
DEFINE VARIABLE xrefPath AS CHARACTER NO-UNDO.
DEFINE VARIABLE debugListPath AS CHARACTER NO-UNDO.
DEFINE VARIABLE rcodePath AS CHARACTER NO-UNDO.
DEFINE VARIABLE rcodeInfoPath AS CHARACTER NO-UNDO.
DEFINE VARIABLE messageIndex AS INTEGER NO-UNDO.
DEFINE VARIABLE saveError AS LOGICAL NO-UNDO.
DEFINE VARIABLE saveMessageCount AS INTEGER NO-UNDO.
DEFINE VARIABLE oracleError AS LOGICAL NO-UNDO.
DEFINE VARIABLE oracleMessageCount AS INTEGER NO-UNDO.

ASSIGN
  sourcePath = ENTRY(1, SESSION:PARAMETER, "|")
  outputDirectory = ENTRY(2, SESSION:PARAMETER, "|")
  statusPath = ENTRY(3, SESSION:PARAMETER, "|")
  listingPath = ENTRY(4, SESSION:PARAMETER, "|")
  xrefPath = ENTRY(5, SESSION:PARAMETER, "|")
  debugListPath = ENTRY(6, SESSION:PARAMETER, "|")
  rcodePath = ENTRY(7, SESSION:PARAMETER, "|")
  rcodeInfoPath = ENTRY(8, SESSION:PARAMETER, "|").

COMPILE VALUE(sourcePath) SAVE INTO VALUE(outputDirectory) NO-ERROR.
ASSIGN
  saveError = ERROR-STATUS:ERROR
  saveMessageCount = ERROR-STATUS:NUM-MESSAGES.

COMPILE VALUE(sourcePath)
  LISTING VALUE(listingPath)
  XREF VALUE(xrefPath)
  DEBUG-LIST VALUE(debugListPath)
  NO-ERROR.
ASSIGN
  oracleError = ERROR-STATUS:ERROR
  oracleMessageCount = ERROR-STATUS:NUM-MESSAGES.

OUTPUT TO VALUE(statusPath).
PUT UNFORMATTED "ERROR=" saveError SKIP.
PUT UNFORMATTED "MESSAGE_COUNT=" saveMessageCount SKIP.
PUT UNFORMATTED "ORACLE_ERROR=" oracleError SKIP.
PUT UNFORMATTED "ORACLE_MESSAGE_COUNT=" oracleMessageCount SKIP.
DO messageIndex = 1 TO saveMessageCount:
  PUT UNFORMATTED ERROR-STATUS:GET-MESSAGE(messageIndex) SKIP.
END.
OUTPUT CLOSE.

RCODE-INFO:FILE-NAME = rcodePath.
OUTPUT TO VALUE(rcodeInfoPath).
PUT UNFORMATTED "FILE-NAME=" RCODE-INFO:FILE-NAME SKIP.
PUT UNFORMATTED "CRC-VALUE=" RCODE-INFO:CRC-VALUE SKIP.
PUT UNFORMATTED "MD5-VALUE=" RCODE-INFO:MD5-VALUE SKIP.
PUT UNFORMATTED "CODEPAGE=" RCODE-INFO:CODEPAGE SKIP.
PUT UNFORMATTED "LANGUAGES=" RCODE-INFO:LANGUAGES SKIP.
PUT UNFORMATTED "DISPLAY-TYPE=" RCODE-INFO:DISPLAY-TYPE SKIP.
OUTPUT CLOSE.
QUIT.
"""


def assign_instruction_driver_source(compile_mode: str) -> str:
    """Return sidecar driver with explicit normal or MIN-SIZE compilation."""
    if compile_mode not in {"normal", "min-size"}:
        raise ValueError("compile_mode must be normal or min-size")
    if compile_mode == "normal":
        return ASSIGN_DRIVER_SOURCE
    source = ASSIGN_DRIVER_SOURCE.replace(
        "COMPILE VALUE(sourcePath) SAVE INTO VALUE(outputDirectory) NO-ERROR.",
        "COMPILE VALUE(sourcePath) SAVE INTO VALUE(outputDirectory) MIN-SIZE = TRUE NO-ERROR.",
        1,
    )
    source = source.replace(
        "COMPILE VALUE(sourcePath)\n  LISTING",
        "COMPILE VALUE(sourcePath) MIN-SIZE = TRUE\n  LISTING",
        1,
    )
    if "MIN-SIZE = TRUE" not in source:
        raise ValueError("failed to construct MIN-SIZE driver")
    return source


def controlled_driver_source(compile_mode: str) -> str:
    """Return controlled-pair compiler driver for explicit output profile."""
    if compile_mode not in {"normal", "min-size"}:
        raise ValueError("compile_mode must be normal or min-size")
    if compile_mode == "normal":
        return DRIVER_SOURCE
    return DRIVER_SOURCE.replace(
        "COMPILE VALUE(sourcePath) SAVE INTO VALUE(outputDirectory) NO-ERROR.",
        "COMPILE VALUE(sourcePath) SAVE INTO VALUE(outputDirectory) MIN-SIZE = TRUE NO-ERROR.",
        1,
    )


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


def _compile_identity(
    source: Path,
    driver: Path,
    config: OpenEdgeConfig,
    workdir: Path,
    *,
    compile_mode: str,
    flags: list[str],
) -> dict[str, object]:
    """Record every input that can alter a controlled compilation."""
    return {
        "source_path": str(source.resolve()),
        "source_sha256": sha256(source.read_bytes()).hexdigest(),
        "driver_path": str(driver.resolve()),
        "driver_sha256": sha256(driver.read_bytes()).hexdigest(),
        "compiler_path": str(config.executable.resolve()),
        "compiler_sha256": sha256(config.executable.read_bytes()).hexdigest(),
        "dlc_path": str(config.dlc.resolve()),
        "wrkdir_path": str(config.wrkdir.resolve()),
        "propath": str(source.parent.resolve()),
        "process_cwd": str(workdir.resolve()),
        "compile_mode": compile_mode,
        "flags": list(flags),
    }


def _effective_compile_cwd(result: dict[str, object], fallback: Path) -> Path:
    """Return the subprocess cwd recorded by the retry wrapper."""
    value = result.get("process_cwd")
    if isinstance(value, str) and Path(value).is_absolute():
        return Path(value)
    return fallback


def _decode_process_output(value: bytes | str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("cp850", errors="replace")[-4000:]
    return str(value)[-4000:]


def _status_value(text: str, key: str) -> str | None:
    prefix = f"{key}="
    for line in text.splitlines():
        if line.startswith(prefix):
            return line[len(prefix) :].strip().upper()
    return None


def _read_status(path: Path) -> tuple[str, str | None]:
    text = path.read_text(encoding="cp850", errors="replace")
    return text, _status_value(text, "ERROR")


def _compile_one(source: Path, driver: Path, config: OpenEdgeConfig, workdir: Path) -> dict[str, object]:
    output_directory = workdir / "rcode"
    output_directory.mkdir(parents=True, exist_ok=True)
    for old_output in output_directory.glob("*.r"):
        old_output.unlink()
    status_path = workdir / "compiler.status"
    status_path.unlink(missing_ok=True)
    command = [
        str(config.executable),
        *CONTROLLED_COMPILER_FLAGS[:1],
        "-p",
        str(driver),
        "-param",
        "|".join((str(source), str(output_directory), str(status_path))),
        "-T",
        str(workdir / "temp"),
        *CONTROLLED_COMPILER_FLAGS[1:],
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
            text=False,
            timeout=config.timeout_seconds,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"status": "compiler_timeout", "source": source.name}
    result: dict[str, object] = {
        "status": "runtime_failed" if process.returncode else "compiled",
        "return_code": process.returncode,
        "stdout": _decode_process_output(process.stdout),
        "stderr": _decode_process_output(process.stderr),
        "source": source.name,
    }
    if not status_path.is_file():
        result["status_missing"] = True
        if process.returncode == 0:
            result["status"] = "status_missing"
    else:
        status_text, error_value = _read_status(status_path)
        result["compiler_status"] = status_text[-4000:]
        result["compiler_error_value"] = error_value
        if error_value == "YES":
            result["status"] = "compiler_error"
        elif error_value != "NO":
            result["status"] = "compiler_status_invalid"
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


def _oracle_file(path: Path, kind: str) -> dict[str, object]:
    if not path.is_file():
        return {"kind": kind, "file": path.name, "exists": False}
    data = path.read_bytes()
    return {
        "kind": kind,
        "file": path.name,
        "exists": True,
        "size": len(data),
        "sha256": sha256(data).hexdigest(),
    }


def _compile_one_with_oracles(
    source: Path,
    driver: Path,
    config: OpenEdgeConfig,
    workdir: Path,
) -> dict[str, object]:
    """Compile ASSIGN case; sidecars remain audit-only and never enter parsing."""
    output_directory = workdir / "rcode"
    output_directory.mkdir(parents=True, exist_ok=True)
    for old_output in output_directory.glob("*.r"):
        old_output.unlink()
    oracle_directory = workdir / "oracles"
    oracle_directory.mkdir(parents=True, exist_ok=True)
    status_path = workdir / "compiler.status"
    rcode_info_path = oracle_directory / "rcode-info.txt"
    listing_path = oracle_directory / "program.listing"
    xref_path = oracle_directory / "program.xref"
    debug_list_path = oracle_directory / "program.debug-list"
    status_path.unlink(missing_ok=True)
    rcode_info_path.unlink(missing_ok=True)
    for path in (listing_path, xref_path, debug_list_path):
        path.unlink(missing_ok=True)
    rcode_path = output_directory / f"{source.stem}.r"
    command = [
        str(config.executable),
        *ASSIGN_COMPILER_FLAGS,
        "-p",
        str(driver),
        "-param",
        "|".join(
            (
                str(source),
                str(output_directory),
                str(status_path),
                str(listing_path),
                str(xref_path),
                str(debug_list_path),
                str(rcode_path),
                str(rcode_info_path),
            )
        ),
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
            text=False,
            timeout=config.timeout_seconds,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"status": "compiler_timeout", "source": source.name}
    result: dict[str, object] = {
        "status": "runtime_failed" if process.returncode else "compiled",
        "return_code": process.returncode,
        "stdout": _decode_process_output(process.stdout),
        "stderr": _decode_process_output(process.stderr),
        "source": source.name,
        "oracle_files": {
            "rcode_info": _oracle_file(rcode_info_path, "RCODE-INFO"),
            "listing": _oracle_file(listing_path, "LISTING"),
            "xref": _oracle_file(xref_path, "XREF"),
            "debug_list": _oracle_file(debug_list_path, "DEBUG-LIST"),
        },
    }
    if status_path.is_file():
        status_text, save_error_value = _read_status(status_path)
        result["compiler_status"] = status_text[-4000:]
        oracle_error_value = _status_value(status_text, "ORACLE_ERROR")
        result["compiler_error_value"] = save_error_value
        result["oracle_error_value"] = oracle_error_value
        if save_error_value == "YES":
            result["status"] = "compiler_error"
        elif save_error_value != "NO":
            result["status"] = "compiler_status_invalid"
        elif oracle_error_value == "YES":
            result["oracle_status"] = "oracle_error"
        elif oracle_error_value != "NO":
            result["oracle_status"] = "oracle_status_invalid"
    else:
        result["status_missing"] = True
        if process.returncode == 0:
            result["status"] = "status_missing"
    if rcode_info_path.is_file():
        result["rcode_info_text"] = rcode_info_path.read_text(encoding="cp850", errors="replace")[-4000:]
    if process.returncode == 0 and rcode_path.is_file() and result["status"] == "compiled":
        data = rcode_path.read_bytes()
        result.update(
            {
                "r_code": rcode_path,
                "r_code_size": len(data),
                "r_code_sha256": sha256(data).hexdigest(),
                "procedures": [item.name for item in extract_procedures(rcode_path)],
            }
        )
    elif process.returncode == 0:
        result["status"] = "r_code_missing"
    return result


def _attempt_record(result: dict[str, object], attempt: int, outcome: str) -> dict[str, object]:
    """Return JSON-safe attempt evidence without retaining temporary R-code paths."""
    record = {
        key: value
        for key, value in result.items()
        if key not in {"r_code", "attempts"}
    }
    record.update({"attempt": attempt, "outcome": outcome})
    return record


def _compile_audit_fields(result: dict[str, object]) -> dict[str, object]:
    return {
        key: result.get(key)
        for key in ("accepted", "accepted_attempt", "attempt_count", "attempts", "failure_class")
    }


def _compile_failure_class(result: dict[str, object]) -> str:
    """Classify failures before deciding whether a retry is safe."""
    status = result.get("status")
    if status == "compiler_error" or result.get("compiler_error_value") == "YES":
        return "compiler_error"
    if status == "compiler_status_invalid":
        return "invalid_compiler_status"
    if status == "r_code_missing":
        return "missing_r_code"
    if status in RETRYABLE_COMPILE_STATUSES:
        return "infrastructure"
    if status == "compiled" and "r_code" in result:
        return "accepted"
    return "non_retryable"


def _compile_with_retries(
    source: Path,
    driver: Path,
    config: OpenEdgeConfig,
    workdir: Path,
    *,
    compiler: Callable[[Path, Path, OpenEdgeConfig, Path], dict[str, object]] | None = None,
    max_attempts: int = MAX_COMPILE_ATTEMPTS,
) -> dict[str, object]:
    """Run one compile slot with fresh attempt directories and audit evidence."""
    if max_attempts < 1:
        raise ValueError("max_attempts must be positive")
    runner = compiler or _compile_one_with_oracles
    attempts: list[dict[str, object]] = []
    last_result: dict[str, object] | None = None
    workdir.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, max_attempts + 1):
        attempt_workdir = Path(
            tempfile.mkdtemp(prefix=f"attempt-{attempt}-", dir=workdir)
        )
        (attempt_workdir / "temp").mkdir(parents=True, exist_ok=True)
        result = dict(runner(source, driver, config, attempt_workdir))
        result.setdefault("process_cwd", str(attempt_workdir.resolve()))
        failure_class = _compile_failure_class(result)
        if failure_class == "accepted":
            attempts.append(_attempt_record(result, attempt, "accepted"))
            result = dict(result)
            result.update(
                {
                    "accepted": True,
                    "accepted_attempt": attempt,
                    "attempt_count": attempt,
                    "attempts": attempts,
                    "failure_class": None,
                }
            )
            return result

        attempts.append(_attempt_record(result, attempt, failure_class))
        last_result = result
        if failure_class != "infrastructure":
            break

    if last_result is None:
        raise RuntimeError("compiler produced no attempt result")
    result = dict(last_result)
    result.update(
        {
            "accepted": False,
            "accepted_attempt": None,
            "attempt_count": len(attempts),
            "attempts": attempts,
            "failure_class": attempts[-1]["outcome"],
        }
    )
    return result


def _slot_id(mode: str, batch: int, repeat: int, case_id: str) -> str:
    return f"{mode}/batch-{batch}/repeat-{repeat}/{case_id}"


def _instruction_execution_summary(
    runs: list[dict[str, object]],
    manifest: dict[str, object],
    modes: tuple[str, ...],
    batches: int,
    repeats: int,
) -> dict[str, object]:
    """Summarize accepted slots; retry attempts never inflate observations."""
    scheduled_slots = len(manifest["cases"]) * len(modes) * batches * repeats
    accepted_observations = sum(bool(item.get("accepted_observation")) for item in runs)
    failed_attempts = [
        {
            "slot_id": item["slot_id"],
            "attempt": attempt["attempt"],
            "status": attempt.get("status"),
            "failure_class": attempt.get("outcome"),
        }
        for item in runs
        for attempt in item.get("attempts", [])
        if attempt.get("outcome") != "accepted"
    ]
    failed_slots = [item["slot_id"] for item in runs if not item.get("accepted_observation")]
    accepted_by_case_mode: dict[str, int] = {}
    for item in runs:
        if item.get("accepted_observation"):
            key = f"{item['mode']}:{item['case_id']}"
            accepted_by_case_mode[key] = accepted_by_case_mode.get(key, 0) + 1
    required_per_case_mode = batches * repeats
    complete = (
        len(runs) == scheduled_slots
        and len({item.get("slot_id") for item in runs}) == scheduled_slots
        and accepted_observations == scheduled_slots
        and all(
            accepted_by_case_mode.get(f"{mode}:{case['case_id']}", 0) == required_per_case_mode
            for mode in modes
            for case in manifest["cases"]
        )
    )
    return {
        "scheduled_slots": scheduled_slots,
        "attempted_slots": len(runs),
        "accepted_observations": accepted_observations,
        "failed_slots": failed_slots,
        "failed_attempts": failed_attempts,
        "failed_attempt_count": len(failed_attempts),
        "required_observations_per_case_mode": required_per_case_mode,
        "accepted_by_case_mode": accepted_by_case_mode,
        "complete": complete,
    }


def _directory_fingerprint(path: Path, *, hash_files: bool) -> str:
    if not path.is_dir():
        return "missing"
    entries: list[list[object]] = []
    for root, directories, files in os.walk(path, followlinks=False):
        directories.sort()
        files.sort()
        for name in (*directories, *files):
            entry_path = Path(root) / name
            try:
                stat_result = entry_path.lstat()
            except OSError as error:
                raise OpenEdgeConfigurationError(
                    f"cannot fingerprint toolchain entry: {entry_path}"
                ) from error
            relative = entry_path.relative_to(path).as_posix()
            if entry_path.is_symlink():
                entry: list[object] = [relative, "symlink", os.readlink(entry_path)]
            elif entry_path.is_dir():
                entry = [relative, "directory", stat_result.st_mtime_ns]
            elif entry_path.is_file():
                entry = [relative, "file", stat_result.st_size, stat_result.st_mtime_ns]
                if hash_files:
                    entry.append(sha256(entry_path.read_bytes()).hexdigest())
            else:
                entry = [relative, "other", stat_result.st_mode]
            entries.append(entry)
    return sha256(json.dumps(entries, separators=(",", ":")).encode("utf-8")).hexdigest()


def _profile(
    config: OpenEdgeConfig,
    driver: Path,
    manifest: dict[str, object],
    *,
    flags: list[str] | None = None,
    compile_mode: str | None = None,
) -> dict[str, object]:
    selected_flags = flags or ["-b", "-cpinternal", "IBM850", "-cpstream", "IBM850"]
    profile = {
        "openedge_version": config.version,
        "executable_sha256": sha256(config.executable.read_bytes()).hexdigest(),
        "driver_sha256": sha256(driver.read_bytes()).hexdigest(),
        "flags": selected_flags,
        "platform": platform.platform(),
        "manifest_sha256": sha256(
            json.dumps(manifest, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest(),
    }
    if compile_mode is not None:
        profile["compile_mode"] = compile_mode
        profile["toolchain"] = {
            "executable_path": str(config.executable.resolve()),
            "dlc_path": str(config.dlc.resolve()),
            "wrkdir_path": str(config.wrkdir.resolve()),
            "dlc_tree_metadata_sha256": _directory_fingerprint(config.dlc, hash_files=False),
            "dlc_bin_content_sha256": _directory_fingerprint(config.dlc / "bin", hash_files=True),
            "wrkdir_content_sha256": _directory_fingerprint(config.wrkdir, hash_files=True),
            "version_source": "operator-config",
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
    *,
    corpus_directory: Path = Path("referencias"),
    retain_artifacts: bool = False,
    experiments: tuple[ControlledExperiment, ...] | None = None,
    manifest_format: str = "controlled-abl-experiments-v1",
    manifest_claim: str = "Paired inputs for controlled compilation; not recovered output.",
    compile_mode: str = "normal",
) -> dict[str, object]:
    """Compile paired sources twice, compare outputs, and optionally retain R-code."""
    validate_openedge_config(config)
    manifest = write_controlled_experiments(
        output_directory,
        corpus_directory=corpus_directory,
        experiments=experiments,
        manifest_format=manifest_format,
        manifest_claim=manifest_claim,
    )
    driver_source = output_directory / "_compile_driver.p"
    driver_source.write_bytes(controlled_driver_source(compile_mode).encode("cp850"))
    artifact_root = output_directory / "raw-artifacts"
    if retain_artifacts:
        artifact_root.mkdir(parents=True, exist_ok=True)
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
                    result = _compile_with_retries(
                        source,
                        driver_source,
                        config,
                        workdir,
                        compiler=_compile_one,
                    )
                    run_record = {key: value for key, value in result.items() if key != "r_code"}
                    run_record["compile_identity"] = _compile_identity(
                        source,
                        driver_source,
                        config,
                        _effective_compile_cwd(result, workdir),
                        compile_mode=compile_mode,
                        flags=CONTROLLED_COMPILER_FLAGS,
                    )
                    if "r_code" in result:
                        paths[side].append(result["r_code"])
                        if retain_artifacts:
                            data = result["r_code"].read_bytes()
                            retained = _retain_file(
                                result["r_code"],
                                artifact_root / item["identifier"] / side / f"repeat-{repeat}" / "program.r",
                                artifact_root,
                            )
                            _, segment_evidence = _segment_slices(data)
                            run_record["r_code_size"] = len(data)
                            run_record["r_code_sha256"] = sha256(data).hexdigest()
                            run_record["artifacts"] = {
                                "status": "retained",
                                "r_code": retained,
                                "segment_evidence": segment_evidence,
                            }
                    elif retain_artifacts:
                        run_record["artifacts"] = {
                            "status": "unavailable",
                            "reason": "r-code-not-produced",
                        }
                    runs[side].append(run_record)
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
            "compile_mode": compile_mode,
        },
        "manifest": manifest,
        "experiments": experiments,
        "artifact_retention": {
            "status": "enabled" if retain_artifacts else "disabled",
            "root": artifact_root.name if retain_artifacts else None,
            "claim": "Retained R-code and segment evidence are audit artifacts; R-code is never executed.",
        },
    }


def run_stability_experiments(
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    repeats: int = 5,
    batches: int = 2,
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Measure observed byte volatility and conservative case deltas."""
    if not 3 <= repeats <= 20:
        raise ValueError("repeats must be from 3 to 20")
    if not 1 <= batches <= 5:
        raise ValueError("batches must be from 1 to 5")
    validate_openedge_config(config)
    manifest = write_stability_experiments(output_directory, corpus_directory=corpus_directory)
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
                        result = _compile_with_retries(
                            canonical_source,
                            driver_source,
                            config,
                            workdir,
                            compiler=_compile_one,
                        )
                        record = {
                            "batch": batch,
                            "repeat": repeat,
                            "case_id": item["case_id"],
                            "source_sha256": item["source_sha256"],
                            **{key: value for key, value in result.items() if key != "r_code"},
                        }
                        record["compile_identity"] = _compile_identity(
                            canonical_source,
                            driver_source,
                            config,
                            _effective_compile_cwd(result, workdir),
                            compile_mode="normal",
                            flags=CONTROLLED_COMPILER_FLAGS,
                        )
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


def run_assign_operand_experiments(
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    repeats: int = 5,
    batches: int = 2,
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Run fixed-seed ASSIGN operand derivation matrix; do not consume holdouts."""
    if repeats != 5 or batches != 2:
        raise ValueError("ASSIGN operand derivation requires exactly 5 repeats and 2 batches")
    validate_openedge_config(config)
    manifest = write_assign_operand_experiments(output_directory, corpus_directory=corpus_directory)
    driver_source = output_directory / "_assign_operand_compile_driver.p"
    driver_source.write_bytes(ASSIGN_DRIVER_SOURCE.encode("cp850"))
    observations: dict[str, list[bytes]] = {item["case_id"]: [] for item in manifest["cases"]}
    run_records: list[dict[str, object]] = []
    try:
        profile = _profile(config, driver_source, manifest, flags=ASSIGN_COMPILER_FLAGS)
        with tempfile.TemporaryDirectory(prefix="progress-r-assign-operand-") as temporary_directory:
            outer = Path(temporary_directory)
            for batch in range(1, batches + 1):
                for repeat in range(1, repeats + 1):
                    for item in manifest["cases"]:
                        source = output_directory / item["source_file"]
                        workdir = outer / f"batch-{batch}" / item["case_id"] / f"repeat-{repeat}"
                        workdir.mkdir(parents=True, exist_ok=True)
                        (workdir / "temp").mkdir(parents=True, exist_ok=True)
                        canonical_source = workdir / "program.p"
                        canonical_source.write_bytes(source.read_bytes())
                        result = _compile_with_retries(
                            canonical_source,
                            driver_source,
                            config,
                            workdir,
                        )
                        record = {
                            "batch": batch,
                            "repeat": repeat,
                            "case_id": item["case_id"],
                            "source_sha256": item["source_sha256"],
                            **{key: value for key, value in result.items() if key != "r_code"},
                        }
                        record["compile_identity"] = _compile_identity(
                            canonical_source,
                            driver_source,
                            config,
                            _effective_compile_cwd(result, workdir),
                            compile_mode="normal",
                            flags=ASSIGN_COMPILER_FLAGS,
                        )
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
        values = observations[case_id]
        report = (
            analyze_case(case_id, values)
            if values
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
        case_reports[case_id] = {**report, "axis": item["axis"]}
        volatility[case_id] = observed_volatile_spans(values)[1] if values else []

    case_by_id = {item["case_id"]: item for item in manifest["cases"]}
    deltas: list[dict[str, object]] = []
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

    report: dict[str, object] = {
        "format": "progress-r-assign-operand-experiment-result-v1",
        "result_class": "metadata",
        "claim": "Controlled ASSIGN byte differentials and stable candidate references only; no opcode or source reconstruction claimed.",
        "oracle_policy": manifest["oracle_policy"],
        "profile": profile,
        "repeats_per_batch": repeats,
        "batches": batches,
        "manifest": manifest,
        "runs": run_records,
        "cases": case_reports,
        "case_deltas": deltas,
    }
    report["operand_evidence"] = analyze_assign_operand_report(report, observations)
    return report


def run_assign_operand_holdouts(
    rule_path: Path,
    rule_sha256: str,
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    repeats: int = 5,
    batches: int = 2,
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Blindly validate frozen ASSIGN operand mappings; never fit or modify rule."""
    if repeats != 5 or batches != 2:
        raise ValueError("ASSIGN operand holdout requires exactly 5 repeats and 2 batches")
    validate_openedge_config(config)
    rule = read_frozen_assign_rule(rule_path, rule_sha256)
    manifest = write_assign_operand_holdouts(output_directory, corpus_directory=corpus_directory)
    rule_holdouts = {item["case_id"]: item for item in rule["preregistered_holdouts"]}
    for item in manifest["cases"]:
        frozen = rule_holdouts.get(item["case_id"])
        if frozen is None or frozen["source_sha256"] != item["source_sha256"]:
            raise ValueError(f"holdout source SHA-256 mismatch: {item['case_id']}")
    driver_source = output_directory / "_assign_operand_compile_driver.p"
    driver_source.write_bytes(ASSIGN_DRIVER_SOURCE.encode("cp850"))
    current_profile = _profile(config, driver_source, manifest, flags=ASSIGN_COMPILER_FLAGS)
    try:
        if current_profile["profile_fingerprint_sha256"] != rule["profile"]["profile_fingerprint_sha256"]:
            raise ValueError("compiler profile fingerprint mismatch")
        runs: list[dict[str, object]] = []
        with tempfile.TemporaryDirectory(prefix="progress-r-assign-operand-holdout-") as temporary_directory:
            outer = Path(temporary_directory)
            for batch in range(1, batches + 1):
                for repeat in range(1, repeats + 1):
                    for item in manifest["cases"]:
                        frozen = rule_holdouts[item["case_id"]]
                        expected = expected_holdout_fields(rule, item["target"], item["literal_value"])
                        source = output_directory / item["source_file"]
                        workdir = outer / f"batch-{batch}" / item["case_id"] / f"repeat-{repeat}"
                        workdir.mkdir(parents=True, exist_ok=True)
                        (workdir / "temp").mkdir(parents=True, exist_ok=True)
                        canonical_source = workdir / "program.p"
                        canonical_source.write_bytes(source.read_bytes())
                        result = _compile_with_retries(
                            canonical_source,
                            driver_source,
                            config,
                            workdir,
                        )
                        record: dict[str, object] = {
                            "batch": batch,
                            "repeat": repeat,
                            "case_id": item["case_id"],
                            "source_sha256": item["source_sha256"],
                            "compile_status": result.get("status"),
                            "return_code": result.get("return_code"),
                            "oracle_files": result.get("oracle_files", {}),
                            **_compile_audit_fields(result),
                        }
                        record["compile_identity"] = _compile_identity(
                            canonical_source,
                            driver_source,
                            config,
                            _effective_compile_cwd(result, workdir),
                            compile_mode="normal",
                            flags=ASSIGN_COMPILER_FLAGS,
                        )
                        if "r_code" not in result:
                            record["outcome"] = "inconclusive_compilation"
                        else:
                            data = result["r_code"].read_bytes()
                            field_outcomes: dict[str, str] = {}
                            target_index = 0
                            for field_index, field in enumerate(rule["candidate_fields"]):
                                kind = str(field["kind"])
                                field_key = f"{kind}[{field_index}]"
                                matches = locate_field(data, field)
                                record[f"{field_key}_locator_match_count"] = len(matches)
                                if len(matches) != 1:
                                    field_outcomes[field_key] = "inconclusive_locator"
                                    continue
                                start, actual = matches[0]
                                actual_hex = actual.hex()
                                expected_hex = field["mapping"][
                                    item["target"]
                                    if kind == "target_operand_reference"
                                    else str(item["literal_value"])
                                ]
                                declared_expected = (
                                    expected["target"][target_index]
                                    if kind == "target_operand_reference"
                                    else expected["literal"]
                                )
                                if kind == "target_operand_reference":
                                    target_index += 1
                                record[field_key] = {
                                    "field_index": field_index,
                                    "field_start": start,
                                    "field_end_exclusive": start + len(actual),
                                    "expected_hex": expected_hex,
                                    "actual_hex": actual_hex,
                                }
                                field_outcomes[field_key] = (
                                    "matched"
                                    if actual_hex == expected_hex == declared_expected
                                    else "mismatch"
                                )
                            record["outcome"] = (
                                "matched"
                                if field_outcomes and all(value == "matched" for value in field_outcomes.values())
                                else "prediction_mismatch"
                                if any(value == "mismatch" for value in field_outcomes.values())
                                else "inconclusive_locator"
                            )
                        runs.append(record)
    finally:
        driver_source.unlink(missing_ok=True)

    outcomes = {item.get("outcome") for item in runs}
    matched = sum(item.get("outcome") == "matched" for item in runs)
    if len(runs) == 20 and matched == 20:
        status = "holdout_prediction_supported"
    elif "inconclusive_compilation" in outcomes:
        status = "inconclusive_compilation"
    elif "inconclusive_locator" in outcomes:
        status = "inconclusive_locator"
    elif outcomes == {"prediction_mismatch"}:
        status = "hypothesis_refuted"
    else:
        status = "mixed_prediction_results"
    return {
        "format": "progress-r-assign-operand-holdout-result-v1",
        "result_class": "metadata",
        "claim": "Blind test of frozen profile-scoped candidate ASSIGN operand-reference mappings; no opcode or source reconstruction.",
        "oracle_policy": rule["oracle_policy"],
        "frozen_rule": {"rule_id": rule["rule_id"], "sha256": rule_sha256},
        "profile_match": True,
        "source_hash_match": True,
        "runs": runs,
        "summary": {
            "required_observations": 20,
            "successful_observations": sum(item.get("compile_status") == "compiled" for item in runs),
            "matched_observations": matched,
            "status": status,
        },
        "not_claimed": [
            "literal-pool boundaries",
            "instruction boundaries",
            "opcode decoding",
            "procedure-body recovery",
            "functional decompilation",
        ],
        "rule_sha256_after_run": assign_file_sha256(rule_path),
    }


def _instruction_case_report(
    manifest: dict[str, object],
    observations: dict[str, list[bytes]],
) -> tuple[dict[str, dict[str, object]], list[dict[str, object]]]:
    case_reports: dict[str, dict[str, object]] = {}
    volatility: dict[str, list] = {}
    for item in manifest["cases"]:
        case_id = item["case_id"]
        values = observations[case_id]
        case_report = {
            **(
                analyze_case(case_id, values)
                if values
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
            ),
            "axis": item["axis"],
            "required_observations": OBSERVATIONS_PER_CASE,
        }
        case_report["complete"] = case_report["observation_count"] == OBSERVATIONS_PER_CASE
        if not case_report["complete"]:
            case_report["status"] = "inconclusive"
            case_report["incompleteness_reason"] = "required-observation-count-not-met"
        case_reports[case_id] = case_report
        volatility[case_id] = observed_volatile_spans(values)[1] if values else []

    case_by_id = {item["case_id"]: item for item in manifest["cases"]}
    deltas: list[dict[str, object]] = []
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
    return case_reports, deltas


def _segment_slices(data: bytes) -> tuple[dict[str, bytes], dict[str, object]]:
    """Return structurally verified segment payloads and audit evidence."""
    try:
        evidence = segment_byte_evidence(data)
    except (ValueError, OSError) as error:
        return {}, {
            "status": "unavailable",
            "result_class": "metadata",
            "claim": "Segment boundaries unavailable; no segment-local comparison admitted.",
            "reason": str(error),
        }
    if evidence.get("status") != "observed":
        return {}, evidence
    slices = {
        item["range_id"]: data[item["offset"] : item["end_exclusive"]]
        for item in evidence["ranges"]
    }
    return slices, evidence


def _segment_case_report(
    manifest: dict[str, object],
    observations: dict[str, list[dict[str, bytes]]],
) -> list[dict[str, object]]:
    """Compare only matching verified segment identities; never bridge unknown ranges."""
    reports: list[dict[str, object]] = []
    for comparison in manifest["comparisons"]:
        left_case = comparison["left_case"]
        right_case = comparison["right_case"]
        left_items = observations.get(left_case, [])
        right_items = observations.get(right_case, [])
        if (
            not left_items
            or not right_items
            or any(not item for item in left_items)
            or any(not item for item in right_items)
        ):
            reports.append(
                {
                    "comparison_id": comparison["comparison_id"],
                    "status": "inconclusive",
                    "reason": "missing-or-unparseable-segment-observations",
                    "segments": [],
                }
            )
            continue
        left_keys = {frozenset(item) for item in left_items}
        right_keys = {frozenset(item) for item in right_items}
        if len(left_keys) != 1 or len(right_keys) != 1 or left_keys != right_keys:
            reports.append(
                {
                    "comparison_id": comparison["comparison_id"],
                    "status": "inconclusive",
                    "reason": "segment-inventory-mismatch",
                    "left_inventory_count": len(left_keys),
                    "right_inventory_count": len(right_keys),
                    "segments": [],
                }
            )
            continue
        segment_deltas: list[dict[str, object]] = []
        for segment_id in sorted(next(iter(left_keys))):
            left_values = [item[segment_id] for item in left_items]
            right_values = [item[segment_id] for item in right_items]
            left_volatile = observed_volatile_spans(left_values)[1]
            right_volatile = observed_volatile_spans(right_values)[1]
            delta = derive_stable_case_deltas(
                left_case,
                left_values,
                right_case,
                right_values,
                left_volatile,
                right_volatile,
                changed_axis=comparison["axis"],
                comparison_id=comparison["comparison_id"],
            )
            delta["segment_id"] = segment_id
            segment_deltas.append(delta)
        reports.append(
            {
                "comparison_id": comparison["comparison_id"],
                "status": "observed",
                "reason": "matching-verified-segment-identities",
                "segments": segment_deltas,
            }
        )
    return reports


def _relative_artifact_path(root: Path, path: Path) -> str:
    return (Path(root.name) / path.relative_to(root)).as_posix()


def _retain_file(source: Path, destination: Path, root: Path) -> dict[str, object]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.tmp")
    try:
        shutil.copyfile(source, temporary)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    data = destination.read_bytes()
    return {
        "path": _relative_artifact_path(root, destination),
        "size": len(data),
        "sha256": sha256(data).hexdigest(),
    }


def run_opcode_holdout_experiments(
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Compile disjoint opcode-shape holdouts with retained audit artifacts."""
    return run_openedge_experiments(
        output_directory,
        config,
        corpus_directory=corpus_directory,
        retain_artifacts=True,
        experiments=OPCODE_HOLDOUT_EXPERIMENTS,
        manifest_format="controlled-abl-opcode-holdouts-v1",
        manifest_claim="Disjoint opcode-shape holdouts; not recovered output.",
    )


def run_opcode_boundary_holdout_experiments(
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Compile boundary-oriented REPEAT holdouts without assigning semantics."""
    return run_openedge_experiments(
        output_directory,
        config,
        corpus_directory=corpus_directory,
        retain_artifacts=True,
        experiments=OPCODE_BOUNDARY_HOLDOUT_EXPERIMENTS,
        manifest_format="controlled-abl-opcode-boundary-holdouts-v1",
        manifest_claim="Boundary-oriented REPEAT holdouts; not recovered output.",
    )


def _run_opcode_count_experiments(
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    experiments: tuple[ControlledExperiment, ...],
    phase: str,
    compile_mode: str,
    corpus_directory: Path,
) -> dict[str, object]:
    return run_openedge_experiments(
        output_directory,
        config,
        corpus_directory=corpus_directory,
        retain_artifacts=True,
        experiments=experiments,
        manifest_format=f"controlled-abl-opcode-count-{phase}-v1",
        manifest_claim=f"Count-discrimination {phase} matrix; not recovered output.",
        compile_mode=compile_mode,
    )


def run_opcode_count_derivation_experiments(
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    compile_mode: str = "normal",
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Compile count-axis derivation pairs with retained audit artifacts."""
    return _run_opcode_count_experiments(
        output_directory,
        config,
        experiments=OPCODE_COUNT_DERIVATION_EXPERIMENTS,
        phase="derivation",
        compile_mode=compile_mode,
        corpus_directory=corpus_directory,
    )


def run_opcode_count_holdout_experiments(
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    compile_mode: str = "normal",
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Compile disjoint count-axis holdouts with retained audit artifacts."""
    return _run_opcode_count_experiments(
        output_directory,
        config,
        experiments=OPCODE_COUNT_HOLDOUT_EXPERIMENTS,
        phase="holdout",
        compile_mode=compile_mode,
        corpus_directory=corpus_directory,
    )


def run_opcode_count_aligned_derivation_experiments(
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    compile_mode: str = "normal",
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Compile count derivation with layout identity fixed across the pair."""
    return _run_opcode_count_experiments(
        output_directory,
        config,
        experiments=OPCODE_COUNT_ALIGNED_DERIVATION_EXPERIMENTS,
        phase="aligned-derivation",
        compile_mode=compile_mode,
        corpus_directory=corpus_directory,
    )


def run_opcode_count_aligned_holdout_experiments(
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    compile_mode: str = "normal",
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Compile disjoint count holdout with layout identity fixed across profiles."""
    return _run_opcode_count_experiments(
        output_directory,
        config,
        experiments=OPCODE_COUNT_ALIGNED_HOLDOUT_EXPERIMENTS,
        phase="aligned-holdout",
        compile_mode=compile_mode,
        corpus_directory=corpus_directory,
    )


def run_opcode_count_path_matrix_experiments(
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    compile_mode: str = "normal",
    corpus_directory: Path = Path("referencias"),
    cases: tuple[tuple[str, int, str], ...] | None = None,
    phase: str = "derivation",
) -> dict[str, object]:
    """Compile two counts through two stable source paths, twice per cell."""
    if compile_mode not in {"normal", "min-size"}:
        raise ValueError("compile_mode must be normal or min-size")
    validate_openedge_config(config)
    manifest = write_opcode_count_path_matrix(
        output_directory,
        corpus_directory=corpus_directory,
        cases=cases,
        phase=phase,
    )
    driver_source = output_directory / "_compile_driver.p"
    driver_source.write_bytes(controlled_driver_source(compile_mode).encode("cp850"))
    artifact_root = output_directory / "raw-artifacts"
    artifact_root.mkdir(parents=True, exist_ok=True)
    cells: dict[str, list[dict[str, object]]] = {}
    observations: dict[str, list[bytes]] = {}
    retained_paths: dict[str, list[Path]] = {}
    source_paths: dict[str, str] = {}
    accepted = 0
    try:
        with tempfile.TemporaryDirectory(prefix="progress-r-opcode-count-path-matrix-") as temporary_directory:
            outer = Path(temporary_directory)
            for cell in manifest["cells"]:
                cell_id = str(cell["cell_id"])
                source_path = output_directory / str(cell["compile_source"])
                snapshot_path = output_directory / str(cell["source_snapshot"])
                source_data = snapshot_path.read_bytes()
                if sha256(source_data).hexdigest() != cell["source_sha256"]:
                    raise ValueError(f"source snapshot SHA-256 mismatch: {cell_id}")
                source_path.parent.mkdir(parents=True, exist_ok=True)
                source_path.write_bytes(source_data)
                source_paths[cell_id] = str(source_path.resolve())
                cells[cell_id] = []
                observations[cell_id] = []
                retained_paths[cell_id] = []
                for repeat in (1, 2):
                    workdir = outer / cell_id / f"repeat-{repeat}"
                    workdir.mkdir(parents=True, exist_ok=True)
                    (workdir / "temp").mkdir(parents=True, exist_ok=True)
                    result = _compile_with_retries(
                        source_path,
                        driver_source,
                        config,
                        workdir,
                        compiler=_compile_one,
                    )
                    record: dict[str, object] = {
                        "cell_id": cell_id,
                        "path_label": cell["path_label"],
                        "count_label": cell["count_label"],
                        "count": cell["count"],
                        "repeat": repeat,
                        "source_sha256": cell["source_sha256"],
                        **{key: value for key, value in result.items() if key != "r_code"},
                    }
                    record["compile_identity"] = _compile_identity(
                        source_path,
                        driver_source,
                        config,
                        _effective_compile_cwd(result, workdir),
                        compile_mode=compile_mode,
                        flags=CONTROLLED_COMPILER_FLAGS,
                    )
                    if "r_code" in result:
                        accepted += 1
                        data = result["r_code"].read_bytes()
                        observations[cell_id].append(data)
                        retained = _retain_file(
                            result["r_code"],
                            artifact_root / cell_id / f"repeat-{repeat}" / "program.r",
                            artifact_root,
                        )
                        retained_path = artifact_root / cell_id / f"repeat-{repeat}" / "program.r"
                        retained_paths[cell_id].append(retained_path)
                        _slices, segment_evidence = _segment_slices(data)
                        record.update(
                            {
                                "r_code_size": len(data),
                                "r_code_sha256": sha256(data).hexdigest(),
                                "artifacts": {
                                    "status": "retained",
                                    "r_code": retained,
                                    "segment_evidence": segment_evidence,
                                },
                            }
                        )
                    else:
                        record["artifacts"] = {
                            "status": "unavailable",
                            "reason": "r-code-not-produced",
                        }
                    cells[cell_id].append(record)
    finally:
        driver_source.unlink(missing_ok=True)

    repeatability: dict[str, dict[str, object]] = {}
    case_reports: dict[str, dict[str, object]] = {}
    volatility: dict[str, list] = {}
    for cell_id, runs in cells.items():
        paths = retained_paths[cell_id]
        case_report = analyze_case(cell_id, observations[cell_id]) if observations[cell_id] else {
            "case_id": cell_id,
            "observation_count": 0,
            "status": "no-observations",
        }
        case_reports[cell_id] = case_report
        volatility[cell_id] = observed_volatile_spans(observations[cell_id])[1] if observations[cell_id] else []
        repeatability[cell_id] = {
            "deterministic": len(runs) == 2
            and len(paths) == 2
            and runs[0].get("r_code_sha256") == runs[1].get("r_code_sha256"),
            "r_code_sha256": [run.get("r_code_sha256") for run in runs],
            "coordinate_model": case_report.get("coordinate_model"),
            "stable_span_digest": case_report.get("stable_span_digest"),
        }

    count_labels = [str(item["count_label"]) for item in manifest["cells"] if item["path_label"] == "path-a"]
    if len(count_labels) != 2:
        raise ValueError("count/path matrix requires exactly two count cases")
    comparison_pairs = (
        ("count_path_a", f"path-a/{count_labels[0]}", f"path-a/{count_labels[1]}", "count"),
        ("count_path_b", f"path-b/{count_labels[0]}", f"path-b/{count_labels[1]}", "count"),
        ("path_count_first", f"path-a/{count_labels[0]}", f"path-b/{count_labels[0]}", "path"),
        ("path_count_second", f"path-a/{count_labels[1]}", f"path-b/{count_labels[1]}", "path"),
    )
    comparisons: list[dict[str, object]] = []
    for comparison_id, left_cell, right_cell, axis in comparison_pairs:
        left_paths = retained_paths.get(left_cell, [])
        right_paths = retained_paths.get(right_cell, [])
        if len(left_paths) != 2 or len(right_paths) != 2:
            comparisons.append(
                {
                    "comparison_id": comparison_id,
                    "axis": axis,
                    "left_cell": left_cell,
                    "right_cell": right_cell,
                    "status": "inconclusive",
                    "reason": "missing-retained-r-code",
                }
            )
            continue
        diff = diff_r_code(left_paths[0], right_paths[0])
        stable_delta = derive_stable_case_deltas(
            left_cell,
            observations[left_cell],
            right_cell,
            observations[right_cell],
            volatility[left_cell],
            volatility[right_cell],
            changed_axis=axis,
            comparison_id=comparison_id,
        )
        comparisons.append(
            {
                "comparison_id": comparison_id,
                "axis": axis,
                "left_cell": left_cell,
                "right_cell": right_cell,
                "status": "observed",
                "diff": _summarize_diff(diff, left_cell, right_cell),
                "stable_delta": stable_delta,
                "repeat_pair_hashes": {
                    "left": [run.get("r_code_sha256") for run in cells[left_cell]],
                    "right": [run.get("r_code_sha256") for run in cells[right_cell]],
                },
            }
        )
    return {
        "format": "progress-r-opcode-count-path-matrix-result-v1",
        "result_class": "metadata",
        "claim": "Count-by-source-path byte differential evidence; no opcode interpretation claimed.",
        "openedge": {
            "executable": str(config.executable),
            "executable_sha256": sha256(config.executable.read_bytes()).hexdigest(),
            "dlc": str(config.dlc),
            "wrkdir": str(config.wrkdir),
            "timeout_seconds": config.timeout_seconds,
            "compile_mode": compile_mode,
            "flags": CONTROLLED_COMPILER_FLAGS,
        },
        "manifest": manifest,
        "source_paths": source_paths,
        "cells": cells,
        "cases": case_reports,
        "repeatability": repeatability,
        "comparisons": comparisons,
        "execution": {
            "scheduled_slots": len(manifest["cells"]) * 2,
            "accepted_observations": accepted,
            "complete": accepted == len(manifest["cells"]) * 2,
        },
        "artifact_retention": {
            "status": "enabled",
            "root": artifact_root.name,
            "claim": "Retained R-code and segment evidence are audit artifacts; R-code is never executed.",
        },
    }


def run_opcode_count_path_matrix_holdout_experiments(
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    compile_mode: str = "normal",
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Compile disjoint count/path controls without fitting a byte rule."""
    return run_opcode_count_path_matrix_experiments(
        output_directory,
        config,
        compile_mode=compile_mode,
        corpus_directory=corpus_directory,
        cases=OPCODE_COUNT_PATH_MATRIX_HOLDOUT_CASES,
        phase="holdout",
    )


def validate_opcode_count_path_matrix(
    report_path: Path,
    *,
    artifact_root: Path | None = None,
) -> dict[str, object]:
    """Verify count/path identity before admitting matrix comparisons."""
    report_path = report_path.resolve()
    report_data = report_path.read_bytes()
    report = json.loads(report_data.decode("utf-8"))
    errors: list[dict[str, object]] = []

    def valid_sha256(value: object) -> bool:
        return (
            isinstance(value, str)
            and len(value) == 64
            and all(character in "0123456789abcdefABCDEF" for character in value)
        )

    def safe_relative(value: object) -> bool:
        if not isinstance(value, str):
            return False
        path = Path(value)
        return not path.is_absolute() and ".." not in path.parts

    if not isinstance(report, dict) or report.get("format") != "progress-r-opcode-count-path-matrix-result-v1":
        errors.append({"reason": "invalid-count-path-matrix-format"})
        report = {}
    manifest = report.get("manifest") if isinstance(report, dict) else None
    cells = manifest.get("cells") if isinstance(manifest, dict) else None
    runs_by_cell = report.get("cells") if isinstance(report, dict) else None
    if not isinstance(cells, list) or len(cells) != 4:
        errors.append({"reason": "matrix-cell-count", "expected": 4})
        cells = []
    if not isinstance(runs_by_cell, dict):
        errors.append({"reason": "matrix-runs-missing"})
        runs_by_cell = {}
    expected_cells: dict[str, dict[str, object]] = {}
    for item in cells:
        if not isinstance(item, dict):
            errors.append({"reason": "matrix-cell-invalid"})
            continue
        cell_id = item.get("cell_id")
        if not isinstance(cell_id, str) or not cell_id:
            errors.append({"reason": "matrix-cell-id-invalid"})
            continue
        if cell_id in expected_cells:
            errors.append({"reason": "matrix-cell-id-duplicate", "cell_id": cell_id})
            continue
        expected_cells[cell_id] = item
    if set(runs_by_cell) != set(expected_cells):
        errors.append({
            "reason": "matrix-cell-key-mismatch",
            "manifest_cells": sorted(expected_cells),
            "run_cells": sorted(str(key) for key in runs_by_cell),
        })

    path_labels = {item.get("path_label") for item in expected_cells.values()}
    count_labels = {item.get("count_label") for item in expected_cells.values()}
    if path_labels != {"path-a", "path-b"}:
        errors.append({"reason": "matrix-path-labels-invalid", "observed": sorted(str(item) for item in path_labels)})
    if len(count_labels) != 2 or None in count_labels:
        errors.append({"reason": "matrix-count-labels-invalid", "observed": sorted(str(item) for item in count_labels)})
    combinations = {
        (item.get("path_label"), item.get("count_label"))
        for item in expected_cells.values()
    }
    if len(combinations) != 4:
        errors.append({"reason": "matrix-axis-combinations-invalid"})

    openedge = report.get("openedge") if isinstance(report, dict) else None
    compile_mode = openedge.get("compile_mode") if isinstance(openedge, dict) else None
    if compile_mode not in {"normal", "min-size"}:
        errors.append({"reason": "matrix-compile-mode-invalid"})

    source_snapshots = manifest.get("source_snapshots") if isinstance(manifest, dict) else None
    if not isinstance(source_snapshots, list):
        errors.append({"reason": "source-snapshots-missing"})
        source_snapshots = []
    snapshot_by_cell: dict[tuple[object, object], dict[str, object]] = {}
    for snapshot in source_snapshots:
        if not isinstance(snapshot, dict):
            errors.append({"reason": "source-snapshot-invalid"})
            continue
        key = (snapshot.get("path_label"), snapshot.get("count_label"))
        if key in snapshot_by_cell:
            errors.append({"reason": "source-snapshot-duplicate", "key": [*key]})
            continue
        snapshot_by_cell[key] = snapshot

    for cell_id, cell in expected_cells.items():
        required_cell_fields = (
            "path_label",
            "count_label",
            "count",
            "compile_source",
            "source_snapshot",
            "source_sha256",
        )
        missing = [key for key in required_cell_fields if key not in cell]
        if missing:
            errors.append({"reason": "matrix-cell-fields-missing", "cell_id": cell_id, "fields": missing})
            continue
        if not isinstance(cell["count"], int) or isinstance(cell["count"], bool):
            errors.append({"reason": "matrix-count-invalid", "cell_id": cell_id})
        for key in ("compile_source", "source_snapshot"):
            if not safe_relative(cell[key]):
                errors.append({"reason": "matrix-relative-path-invalid", "cell_id": cell_id, "field": key})
        if not valid_sha256(cell["source_sha256"]):
            errors.append({"reason": "matrix-source-hash-invalid", "cell_id": cell_id})
        snapshot = snapshot_by_cell.get((cell.get("path_label"), cell.get("count_label")))
        if snapshot is None:
            errors.append({"reason": "source-snapshot-missing-from-manifest", "cell_id": cell_id})
        else:
            if snapshot.get("path") != cell.get("source_snapshot"):
                errors.append({"reason": "source-snapshot-path-mismatch", "cell_id": cell_id})
            if snapshot.get("sha256") != cell.get("source_sha256"):
                errors.append({"reason": "source-snapshot-hash-mismatch-in-manifest", "cell_id": cell_id})

    identities: list[dict[str, object]] = []
    for cell_id, cell in expected_cells.items():
        runs = runs_by_cell.get(cell_id)
        if not isinstance(runs, list) or len(runs) != 2:
            errors.append({"reason": "matrix-repeat-count", "cell_id": cell_id})
            continue
        observed_repeats = [
            run.get("repeat")
            for run in runs
            if isinstance(run, dict)
        ]
        valid_repeats = [
            repeat
            for repeat in observed_repeats
            if isinstance(repeat, int) and not isinstance(repeat, bool)
        ]
        if len(valid_repeats) != 2 or set(valid_repeats) != {1, 2}:
            errors.append({
                "reason": "matrix-repeat-identities-invalid",
                "cell_id": cell_id,
                "observed": observed_repeats,
            })
        for run in runs:
            if not isinstance(run, dict):
                errors.append({"reason": "matrix-run-invalid", "cell_id": cell_id})
                continue
            for field, expected in (
                ("cell_id", cell_id),
                ("path_label", cell.get("path_label")),
                ("count_label", cell.get("count_label")),
            ):
                if run.get(field) != expected:
                    errors.append({
                        "reason": "matrix-run-cell-metadata-mismatch",
                        "cell_id": cell_id,
                        "field": field,
                    })
            if run.get("accepted") is not True:
                errors.append({"reason": "matrix-run-not-accepted", "cell_id": cell_id})
            artifact_record = run.get("artifacts")
            if not isinstance(artifact_record, dict) or artifact_record.get("status") != "retained":
                errors.append({"reason": "retained-r-code-not-admitted", "cell_id": cell_id})
            identity = run.get("compile_identity") if isinstance(run, dict) else None
            if not isinstance(identity, dict):
                errors.append({"reason": "compile-identity-missing", "cell_id": cell_id})
                continue
            required = (
                "source_path",
                "source_sha256",
                "driver_path",
                "driver_sha256",
                "compiler_path",
                "compiler_sha256",
                "dlc_path",
                "wrkdir_path",
                "propath",
                "process_cwd",
                "compile_mode",
                "flags",
            )
            missing = [key for key in required if key not in identity]
            if missing:
                errors.append({"reason": "compile-identity-fields-missing", "cell_id": cell_id, "fields": missing})
                continue
            for key in (
                "source_path",
                "driver_path",
                "compiler_path",
                "dlc_path",
                "wrkdir_path",
                "propath",
                "process_cwd",
            ):
                if not isinstance(identity[key], str) or not Path(identity[key]).is_absolute():
                    errors.append({"reason": "compile-identity-path-invalid", "cell_id": cell_id, "field": key})
            for key in ("source_sha256", "driver_sha256", "compiler_sha256"):
                if not valid_sha256(identity[key]):
                    errors.append({"reason": "compile-identity-hash-invalid", "cell_id": cell_id, "field": key})
            if not isinstance(identity["flags"], list) or not all(
                isinstance(flag, str) for flag in identity["flags"]
            ):
                errors.append({"reason": "compile-identity-flags-invalid", "cell_id": cell_id})
            if identity["source_sha256"] != cell.get("source_sha256"):
                errors.append({"reason": "compile-source-hash-mismatch", "cell_id": cell_id})
            if identity["compile_mode"] != compile_mode:
                errors.append({"reason": "matrix-compile-mode-mismatch", "cell_id": cell_id})
            if identity["propath"] != str(Path(str(identity["source_path"])).parent):
                errors.append({"reason": "propath-source-parent-mismatch", "cell_id": cell_id})
            source_paths = report.get("source_paths") if isinstance(report, dict) else None
            if isinstance(source_paths, dict) and source_paths.get(cell_id) != identity["source_path"]:
                errors.append({"reason": "source-path-record-mismatch", "cell_id": cell_id})
            identities.append({"cell_id": cell_id, **identity})

        cell_identities = [
            item for item in identities if item.get("cell_id") == cell_id
        ]
        process_cwds = [item.get("process_cwd") for item in cell_identities]
        if len(process_cwds) == 2 and process_cwds[0] == process_cwds[1]:
            errors.append({"reason": "matrix-repeat-process-cwd-reused", "cell_id": cell_id})

    if identities:
        reference = identities[0]
        for identity in identities[1:]:
            for key in (
                "driver_path",
                "driver_sha256",
                "compiler_path",
                "compiler_sha256",
                "dlc_path",
                "wrkdir_path",
                "flags",
                "compile_mode",
            ):
                if identity[key] != reference[key]:
                    errors.append({"reason": "compile-environment-mismatch", "field": key})
        by_cell = {
            cell_id: next(item for item in identities if item["cell_id"] == cell_id)
            for cell_id in expected_cells
            if any(item["cell_id"] == cell_id for item in identities)
        }
        for path_label in ("path-a", "path-b"):
            path_cells = [item for item in expected_cells.values() if item.get("path_label") == path_label]
            path_ids = [str(item["cell_id"]) for item in path_cells]
            if len(path_ids) == 2 and all(cell_id in by_cell for cell_id in path_ids):
                if by_cell[path_ids[0]]["source_path"] != by_cell[path_ids[1]]["source_path"]:
                    errors.append({"reason": "count-axis-source-path-changed", "path_label": path_label})
        for count_label in count_labels:
            count_cells = [item for item in expected_cells.values() if item.get("count_label") == count_label]
            count_ids = [str(item["cell_id"]) for item in count_cells]
            if len(count_ids) == 2 and all(cell_id in by_cell for cell_id in count_ids):
                if by_cell[count_ids[0]]["source_path"] == by_cell[count_ids[1]]["source_path"]:
                    errors.append({"reason": "path-axis-source-path-reused", "count_label": count_label})
                if by_cell[count_ids[0]]["source_sha256"] != by_cell[count_ids[1]]["source_sha256"]:
                    errors.append({"reason": "path-axis-source-bytes-differ", "count_label": count_label})

    expected_slots = len(expected_cells) * 2
    execution = report.get("execution") if isinstance(report, dict) else None
    if not isinstance(execution, dict) or execution.get("scheduled_slots") != expected_slots:
        errors.append({"reason": "matrix-scheduled-slot-count", "expected": expected_slots})
    if not isinstance(execution, dict) or execution.get("accepted_observations") != expected_slots:
        errors.append({"reason": "matrix-accepted-observation-count", "expected": expected_slots})

    output_root: Path | None = None
    if artifact_root is not None:
        candidate_root = artifact_root.resolve()
        output_root = candidate_root.parent if candidate_root.name == "raw-artifacts" else candidate_root
        raw_root = candidate_root if candidate_root.name == "raw-artifacts" else candidate_root / "raw-artifacts"
        for cell_id, runs in runs_by_cell.items():
            if not isinstance(runs, list):
                continue
            for run in runs:
                artifact = run.get("artifacts", {}).get("r_code") if isinstance(run, dict) else None
                if not isinstance(artifact, dict) or not isinstance(artifact.get("path"), str):
                    errors.append({"reason": "retained-r-code-missing", "cell_id": cell_id})
                    continue
                if not safe_relative(artifact["path"]):
                    errors.append({"reason": "retained-r-code-path-invalid", "cell_id": cell_id})
                    continue
                relative = Path(artifact["path"])
                if relative.parts and relative.parts[0] == raw_root.name:
                    relative = Path(*relative.parts[1:])
                retained = (raw_root / relative).resolve()
                if not retained.is_relative_to(raw_root):
                    errors.append({"reason": "retained-r-code-path-escape", "cell_id": cell_id})
                    continue
                expected_path = raw_root / cell_id / f"repeat-{run.get('repeat')}" / "program.r"
                if retained != expected_path.resolve():
                    errors.append({"reason": "retained-r-code-path-mismatch", "cell_id": cell_id})
                    continue
                if not retained.is_file():
                    errors.append({"reason": "retained-r-code-not-found", "cell_id": cell_id})
                else:
                    data = retained.read_bytes()
                    if (
                        not isinstance(artifact.get("size"), int)
                        or not valid_sha256(artifact.get("sha256"))
                        or len(data) != artifact.get("size")
                        or sha256(data).hexdigest() != artifact.get("sha256")
                    ):
                        errors.append({"reason": "retained-r-code-hash-mismatch", "cell_id": cell_id})
        if isinstance(manifest, dict):
            for snapshot in manifest.get("source_snapshots", []):
                if not isinstance(snapshot, dict):
                    continue
                if not safe_relative(snapshot.get("path")):
                    errors.append({"reason": "source-snapshot-path-invalid", "path": str(snapshot.get("path"))})
                    continue
                snapshot_path = (output_root / str(snapshot.get("path"))).resolve()
                if not snapshot_path.is_relative_to(output_root):
                    errors.append({"reason": "source-snapshot-path-escape", "path": str(snapshot_path)})
                    continue
                if not snapshot_path.is_file():
                    errors.append({"reason": "source-snapshot-not-found", "path": str(snapshot_path)})
                else:
                    data = snapshot_path.read_bytes()
                    if not valid_sha256(snapshot.get("sha256")) or sha256(data).hexdigest() != snapshot.get("sha256"):
                        errors.append({"reason": "source-snapshot-hash-mismatch", "path": str(snapshot_path)})

    return {
        "format": "progress-r-opcode-count-path-matrix-validation-v1",
        "result_class": "metadata",
        "status": "pass" if not errors else "inconclusive",
        "claim": "Compilation identity and count/path control checks only; no opcode interpretation claimed.",
        "report": {"path": str(report_path), "sha256": sha256(report_data).hexdigest()},
        "artifact_check": "performed" if artifact_root is not None else "not-requested",
        "errors": errors,
    }


def validate_assign_instruction_path_matrix(
    report_path: Path,
    *,
    artifact_root: Path | None = None,
) -> dict[str, object]:
    """Verify same-source-path controls before admitting ASSIGN comparisons."""
    report_path = report_path.resolve()
    report_data = report_path.read_bytes()
    report_digest = sha256(report_data).hexdigest()
    try:
        report = json.loads(report_data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        return {
            "format": "progress-r-assign-instruction-path-matrix-validation-v1",
            "result_class": "metadata",
            "status": "inconclusive",
            "claim": "Same-source-path compilation identity checks only; no opcode interpretation claimed.",
            "report": {"path": str(report_path), "sha256": report_digest},
            "artifact_check": "required" if artifact_root is None else "performed",
            "errors": [{"reason": "report-json-invalid", "detail": str(error)}],
        }
    if not isinstance(report, dict):
        return {
            "format": "progress-r-assign-instruction-path-matrix-validation-v1",
            "result_class": "metadata",
            "status": "inconclusive",
            "claim": "Same-source-path compilation identity checks only; no opcode interpretation claimed.",
            "report": {"path": str(report_path), "sha256": report_digest},
            "artifact_check": "required" if artifact_root is None else "performed",
            "errors": [{"reason": "report-json-root-invalid"}],
        }
    errors: list[dict[str, object]] = []

    def valid_sha256(value: object) -> bool:
        return isinstance(value, str) and len(value) == 64 and all(
            character in "0123456789abcdef" for character in value.lower()
        )

    def safe_relative(value: object) -> bool:
        if not isinstance(value, str) or not value:
            return False
        path = Path(value)
        return not path.is_absolute() and ".." not in path.parts

    expected_format = "progress-r-assign-instruction-path-matrix-result-v1"
    if report.get("format") != expected_format:
        errors.append({"reason": "unexpected-report-format"})
    phase = report.get("phase")
    if not isinstance(phase, str) or phase not in {"derivation", "holdout"}:
        errors.append({"reason": "matrix-phase-invalid"})
        phase = "unknown"
    manifest = report.get("manifest")
    if not isinstance(manifest, dict):
        manifest = {}
        errors.append({"reason": "manifest-missing"})
    else:
        if manifest.get("format") != "controlled-abl-assign-instruction-path-matrix-v1":
            errors.append({"reason": "unexpected-manifest-format"})
        if manifest.get("source_encoding") != "cp850":
            errors.append({"reason": "matrix-source-encoding-invalid"})
        if manifest.get("source_stem") != "program":
            errors.append({"reason": "matrix-source-stem-invalid"})
        if manifest.get("compile_modes") != ["normal", "min-size"]:
            errors.append({"reason": "manifest-compile-modes-invalid"})
        if manifest.get("repeats_per_batch") != 5:
            errors.append({"reason": "manifest-repeat-count-invalid"})
        if manifest.get("batches") != 2:
            errors.append({"reason": "manifest-batch-count-invalid"})
        if manifest.get("phase") != phase:
            errors.append({"reason": "manifest-phase-mismatch"})
    cases = manifest.get("cases")
    comparisons = manifest.get("comparisons")
    modes = report.get("modes")
    expected_modes = ["normal", "min-size"]
    if not isinstance(cases, list) or not cases:
        errors.append({"reason": "matrix-cases-missing"})
        cases = []
    if not isinstance(comparisons, list) or not comparisons:
        errors.append({"reason": "matrix-comparisons-missing"})
        comparisons = []
    if modes != expected_modes:
        errors.append({"reason": "matrix-modes-invalid"})
        modes = expected_modes
    if report.get("repeats_per_batch") != 5:
        errors.append({"reason": "matrix-repeat-count-invalid"})
    if report.get("batches") != 2:
        errors.append({"reason": "matrix-batch-count-invalid"})
    artifact_retention = report.get("artifact_retention")
    if not isinstance(artifact_retention, dict) or artifact_retention.get("status") != "enabled":
        errors.append({"reason": "artifact-retention-not-enabled"})
    case_by_id: dict[str, dict[str, object]] = {}
    source_files: dict[str, str] = {}
    for case in cases:
        if not isinstance(case, dict) or not isinstance(case.get("case_id"), str):
            errors.append({"reason": "matrix-case-invalid"})
            continue
        case_id = str(case["case_id"])
        if not case_id:
            errors.append({"reason": "matrix-case-id-empty"})
            continue
        if case_id in case_by_id:
            errors.append({"reason": "matrix-case-duplicate", "case_id": case_id})
        case_by_id[case_id] = case
        if not valid_sha256(case.get("source_sha256")):
            errors.append({"reason": "matrix-case-source-hash-invalid", "case_id": case_id})
        if not safe_relative(case.get("source_file")):
            errors.append({"reason": "matrix-case-source-path-invalid", "case_id": case_id})
        else:
            source_file = str(case["source_file"])
            if source_file in source_files:
                errors.append({"reason": "matrix-case-source-path-duplicate", "case_id": case_id})
            source_files[source_file] = case_id

    comparison_by_id: dict[str, dict[str, object]] = {}
    for comparison in comparisons:
        if not isinstance(comparison, dict) or not isinstance(comparison.get("comparison_id"), str):
            errors.append({"reason": "matrix-comparison-invalid"})
            continue
        comparison_id = str(comparison["comparison_id"])
        if not comparison_id:
            errors.append({"reason": "matrix-comparison-id-empty"})
            continue
        if comparison_id in comparison_by_id:
            errors.append({"reason": "matrix-comparison-duplicate", "comparison_id": comparison_id})
        comparison_by_id[comparison_id] = comparison
        if not isinstance(comparison.get("axis"), str) or not comparison.get("axis"):
            errors.append({"reason": "matrix-comparison-axis-invalid", "comparison_id": comparison_id})
        if not isinstance(comparison.get("role"), str) or not comparison.get("role"):
            errors.append({"reason": "matrix-comparison-role-invalid", "comparison_id": comparison_id})
        for field in ("left_case", "right_case"):
            case_reference = comparison.get(field)
            if not isinstance(case_reference, str) or case_reference not in case_by_id:
                errors.append({
                    "reason": "matrix-comparison-case-missing",
                    "comparison_id": comparison_id,
                    "field": field,
                })
        if comparison.get("left_case") == comparison.get("right_case"):
            errors.append({"reason": "matrix-comparison-self-pair", "comparison_id": comparison_id})

    profiles = report.get("profiles")
    profiles_by_mode: dict[str, dict[str, object]] = {}
    if not isinstance(profiles, dict):
        errors.append({"reason": "matrix-profiles-missing"})
    else:
        if set(profiles) != set(modes):
            errors.append({"reason": "matrix-profile-mode-set-invalid"})
        expected_manifest_hash = sha256(
            json.dumps(manifest, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        for mode in modes:
            profile = profiles.get(mode)
            if not isinstance(profile, dict):
                errors.append({"reason": "matrix-profile-invalid", "mode": mode})
                continue
            profiles_by_mode[mode] = profile
            if profile.get("compile_mode") != mode:
                errors.append({"reason": "profile-compile-mode-mismatch", "mode": mode})
            for field in ("executable_sha256", "driver_sha256", "manifest_sha256", "profile_fingerprint_sha256"):
                if not valid_sha256(profile.get(field)):
                    errors.append({"reason": "profile-hash-invalid", "mode": mode, "field": field})
            if profile.get("manifest_sha256") != expected_manifest_hash:
                errors.append({"reason": "profile-manifest-hash-mismatch", "mode": mode})
            flags = profile.get("flags")
            if not isinstance(flags, list) or not all(isinstance(flag, str) for flag in flags):
                errors.append({"reason": "profile-flags-invalid", "mode": mode})
            else:
                try:
                    fingerprint = profile_fingerprint(profile)
                except (KeyError, TypeError, ValueError):
                    fingerprint = None
                if fingerprint != profile.get("profile_fingerprint_sha256"):
                    errors.append({"reason": "profile-fingerprint-mismatch", "mode": mode})
            toolchain = profile.get("toolchain")
            if not isinstance(toolchain, dict):
                errors.append({"reason": "profile-toolchain-missing", "mode": mode})
            else:
                for field in ("executable_path", "dlc_path", "wrkdir_path"):
                    if not isinstance(toolchain.get(field), str) or not Path(toolchain[field]).is_absolute():
                        errors.append({"reason": "profile-toolchain-path-invalid", "mode": mode, "field": field})
                for field in ("dlc_tree_metadata_sha256", "dlc_bin_content_sha256", "wrkdir_content_sha256"):
                    if toolchain.get(field) != "missing" and not valid_sha256(toolchain.get(field)):
                        errors.append({"reason": "profile-toolchain-hash-invalid", "mode": mode, "field": field})

    runs = report.get("runs")
    if not isinstance(runs, list):
        runs = []
        errors.append({"reason": "matrix-runs-missing"})
    runs_by_group: dict[tuple[str, str, int, int], dict[str, dict[str, object]]] = {}
    slot_ids: set[str] = set()
    for run in runs:
        if not isinstance(run, dict):
            errors.append({"reason": "matrix-run-invalid"})
            continue
        mode = run.get("mode")
        comparison_id = run.get("comparison_id")
        side = run.get("side")
        batch = run.get("batch")
        repeat = run.get("repeat")
        if (
            not isinstance(mode, str)
            or not isinstance(comparison_id, str)
            or not isinstance(side, str)
            or mode not in modes
            or comparison_id not in comparison_by_id
            or side not in {"left", "right"}
        ):
            errors.append({"reason": "matrix-run-identity-invalid", "slot_id": run.get("slot_id")})
            continue
        if not isinstance(batch, int) or isinstance(batch, bool) or not isinstance(repeat, int) or isinstance(repeat, bool):
            errors.append({"reason": "matrix-run-index-invalid", "slot_id": run.get("slot_id")})
            continue
        if batch not in {1, 2} or repeat not in {1, 2, 3, 4, 5}:
            errors.append({"reason": "matrix-run-index-out-of-range", "slot_id": run.get("slot_id")})
            continue
        expected_slot_id = f"{mode}/batch-{batch}/repeat-{repeat}/{comparison_id}/{side}"
        if run.get("slot_id") != expected_slot_id:
            errors.append({"reason": "matrix-slot-id-mismatch", "slot_id": run.get("slot_id")})
        elif expected_slot_id in slot_ids:
            errors.append({"reason": "matrix-slot-duplicate", "slot_id": expected_slot_id})
        else:
            slot_ids.add(expected_slot_id)
        group = (str(mode), str(comparison_id), batch, repeat)
        sides = runs_by_group.setdefault(group, {})
        if side in sides:
            errors.append({"reason": "matrix-run-side-duplicate", "slot_id": run.get("slot_id")})
        sides[str(side)] = run
        comparison = comparison_by_id[str(comparison_id)]
        expected_case = comparison["left_case"] if side == "left" else comparison["right_case"]
        if run.get("case_id") != expected_case:
            errors.append({"reason": "matrix-run-case-mismatch", "slot_id": run.get("slot_id")})
        case = case_by_id.get(str(expected_case), {})
        if run.get("source_sha256") != case.get("source_sha256"):
            errors.append({"reason": "matrix-run-source-hash-mismatch", "slot_id": run.get("slot_id")})
        if run.get("accepted_observation") is not True:
            errors.append({"reason": "matrix-run-not-accepted", "slot_id": run.get("slot_id")})
        if not isinstance(run.get("r_code_size"), int) or isinstance(run.get("r_code_size"), bool) or run.get("r_code_size", 0) <= 0:
            errors.append({"reason": "r-code-size-invalid", "slot_id": run.get("slot_id")})
        if not valid_sha256(run.get("r_code_sha256")):
            errors.append({"reason": "r-code-hash-invalid", "slot_id": run.get("slot_id")})
        identity = run.get("compile_identity")
        if not isinstance(identity, dict):
            errors.append({"reason": "compile-identity-missing", "slot_id": run.get("slot_id")})
            continue
        required_identity = (
            "source_path",
            "source_sha256",
            "driver_path",
            "driver_sha256",
            "compiler_path",
            "compiler_sha256",
            "dlc_path",
            "wrkdir_path",
            "propath",
            "process_cwd",
            "compile_mode",
            "flags",
        )
        missing = [field for field in required_identity if field not in identity]
        if missing:
            errors.append({"reason": "compile-identity-fields-missing", "slot_id": run.get("slot_id"), "fields": missing})
            continue
        for field in (
            "source_path",
            "driver_path",
            "compiler_path",
            "dlc_path",
            "wrkdir_path",
            "propath",
            "process_cwd",
        ):
            if not isinstance(identity[field], str) or not Path(identity[field]).is_absolute():
                errors.append({"reason": "compile-identity-path-invalid", "slot_id": run.get("slot_id"), "field": field})
        if not isinstance(identity.get("flags"), list) or not all(isinstance(flag, str) for flag in identity["flags"]):
            errors.append({"reason": "compile-identity-flags-invalid", "slot_id": run.get("slot_id")})
        for field in ("source_sha256", "driver_sha256", "compiler_sha256"):
            if not valid_sha256(identity[field]):
                errors.append({"reason": "compile-identity-hash-invalid", "slot_id": run.get("slot_id"), "field": field})
        if identity.get("source_sha256") != case.get("source_sha256"):
            errors.append({"reason": "compile-source-hash-mismatch", "slot_id": run.get("slot_id")})
        if identity.get("compile_mode") != mode:
            errors.append({"reason": "matrix-compile-mode-mismatch", "slot_id": run.get("slot_id")})
        profile = profiles_by_mode.get(str(mode))
        if profile is not None:
            if identity.get("compiler_sha256") != profile.get("executable_sha256"):
                errors.append({"reason": "compile-profile-executable-mismatch", "slot_id": run.get("slot_id")})
            if identity.get("driver_sha256") != profile.get("driver_sha256"):
                errors.append({"reason": "compile-profile-driver-mismatch", "slot_id": run.get("slot_id")})
            if identity.get("flags") != profile.get("flags"):
                errors.append({"reason": "compile-profile-flags-mismatch", "slot_id": run.get("slot_id")})
            toolchain = profile.get("toolchain")
            if isinstance(toolchain, dict):
                for identity_field, profile_field in (
                    ("compiler_path", "executable_path"),
                    ("dlc_path", "dlc_path"),
                    ("wrkdir_path", "wrkdir_path"),
                ):
                    if identity.get(identity_field) != toolchain.get(profile_field):
                        errors.append({
                            "reason": "compile-profile-toolchain-mismatch",
                            "slot_id": run.get("slot_id"),
                            "field": identity_field,
                        })
        if isinstance(identity.get("source_path"), str):
            source_path = Path(identity["source_path"])
            if source_path.name != "program.p":
                errors.append({"reason": "matrix-source-stem-invalid", "slot_id": run.get("slot_id")})
            if identity.get("propath") != str(source_path.parent):
                errors.append({"reason": "matrix-propath-source-parent-mismatch", "slot_id": run.get("slot_id")})
        artifact_record = run.get("artifacts")
        if not isinstance(artifact_record, dict) or artifact_record.get("status") != "retained":
            errors.append({"reason": "retained-r-code-not-admitted", "slot_id": run.get("slot_id")})
        segment_evidence = run.get("segment_evidence")
        if not isinstance(segment_evidence, dict) or segment_evidence.get("status") != "observed":
            errors.append({"reason": "segment-evidence-not-observed", "slot_id": run.get("slot_id")})
        if isinstance(artifact_record, dict):
            artifact_segment_evidence = artifact_record.get("segment_evidence")
            if not isinstance(artifact_segment_evidence, dict) or artifact_segment_evidence.get("status") != "observed":
                errors.append({"reason": "artifact-segment-evidence-not-observed", "slot_id": run.get("slot_id")})
            elif artifact_segment_evidence != segment_evidence:
                errors.append({"reason": "artifact-segment-evidence-mismatch", "slot_id": run.get("slot_id")})

    invariant_identity_fields = (
        "driver_path",
        "driver_sha256",
        "compiler_path",
        "compiler_sha256",
        "dlc_path",
        "wrkdir_path",
        "compile_mode",
        "flags",
    )
    identity_by_mode: dict[str, dict[str, object]] = {}
    for run in runs:
        if not isinstance(run, dict):
            continue
        mode = run.get("mode")
        identity = run.get("compile_identity")
        if not isinstance(mode, str) or not isinstance(identity, dict):
            continue
        current_identity = {field: identity.get(field) for field in invariant_identity_fields}
        baseline_identity = identity_by_mode.get(mode)
        if baseline_identity is None:
            identity_by_mode[mode] = current_identity
            continue
        drift_fields = [
            field
            for field in invariant_identity_fields
            if baseline_identity.get(field) != current_identity.get(field)
        ]
        if drift_fields:
            errors.append(
                {
                    "reason": "profile-identity-drift",
                    "mode": mode,
                    "slot_id": run.get("slot_id"),
                    "fields": drift_fields,
                }
            )

    expected_groups = {
        (mode, comparison_id, batch, repeat)
        for mode in modes
        for comparison_id in comparison_by_id
        for batch in (1, 2)
        for repeat in range(1, 6)
    }
    expected_slot_ids = {
        f"{mode}/batch-{batch}/repeat-{repeat}/{comparison_id}/{side}"
        for mode in modes
        for comparison_id in comparison_by_id
        for batch in (1, 2)
        for repeat in range(1, 6)
        for side in ("left", "right")
    }
    if len(runs) != len(expected_slot_ids):
        errors.append({"reason": "matrix-run-count", "expected": len(expected_slot_ids), "observed": len(runs)})
    if slot_ids != expected_slot_ids:
        errors.append(
            {
                "reason": "matrix-slot-set-mismatch",
                "missing": sorted(expected_slot_ids - slot_ids),
                "unexpected": sorted(slot_ids - expected_slot_ids),
            }
        )
    for group in sorted(expected_groups):
        sides = runs_by_group.get(group)
        if not isinstance(sides, dict) or set(sides) != {"left", "right"}:
            errors.append({"reason": "matrix-pair-missing", "group": list(group)})
            continue
        left_identity = sides["left"].get("compile_identity", {})
        right_identity = sides["right"].get("compile_identity", {})
        if not isinstance(left_identity, dict) or not isinstance(right_identity, dict):
            errors.append({"reason": "pair-compile-identity-missing", "group": list(group)})
            continue
        if left_identity.get("source_path") != right_identity.get("source_path"):
            errors.append({"reason": "same-source-path-control-failed", "group": list(group)})
        if left_identity.get("propath") != right_identity.get("propath"):
            errors.append({"reason": "same-propath-control-failed", "group": list(group)})
        for field in (
            "driver_path",
            "driver_sha256",
            "compiler_path",
            "compiler_sha256",
            "dlc_path",
            "wrkdir_path",
            "compile_mode",
            "flags",
        ):
            if left_identity.get(field) != right_identity.get(field):
                errors.append({"reason": "pair-compile-identity-mismatch", "group": list(group), "field": field})
        if left_identity.get("process_cwd") == right_identity.get("process_cwd"):
            errors.append({"reason": "pair-process-cwd-not-distinct", "group": list(group)})
        if left_identity.get("source_sha256") == right_identity.get("source_sha256"):
            errors.append({"reason": "path-pair-source-bytes-not-distinct", "group": list(group)})

    execution = report.get("execution")
    expected_slots = len(expected_groups) * 2
    if not isinstance(execution, dict) or execution.get("scheduled_slots") != expected_slots:
        errors.append({"reason": "matrix-scheduled-slot-count", "expected": expected_slots})
    if not isinstance(execution, dict) or execution.get("accepted_observations") != expected_slots:
        errors.append({"reason": "matrix-accepted-observation-count", "expected": expected_slots})

    output_root: Path | None = None
    raw_root: Path | None = None
    if artifact_root is None:
        errors.append({"reason": "retained-artifacts-root-required"})
    else:
        candidate_root = artifact_root.resolve()
        output_root = candidate_root.parent if candidate_root.name == "raw-artifacts" else candidate_root
        raw_root = (candidate_root if candidate_root.name == "raw-artifacts" else candidate_root / "raw-artifacts").resolve()
        for group, sides in runs_by_group.items():
            mode, comparison_id, batch, repeat = group
            for side, run in sides.items():
                artifact_record = run.get("artifacts")
                artifact = artifact_record.get("r_code") if isinstance(artifact_record, dict) else None
                if not isinstance(artifact, dict) or not isinstance(artifact.get("path"), str):
                    errors.append({"reason": "retained-r-code-missing", "group": list(group), "side": side})
                    continue
                if not safe_relative(artifact["path"]):
                    errors.append({"reason": "retained-r-code-path-invalid", "group": list(group), "side": side})
                    continue
                relative = Path(artifact["path"])
                if relative.parts and relative.parts[0] == raw_root.name:
                    relative = Path(*relative.parts[1:])
                retained = (raw_root / relative).resolve()
                if not retained.is_relative_to(raw_root):
                    errors.append({"reason": "retained-r-code-path-escape", "group": list(group), "side": side})
                    continue
                expected = raw_root / mode / f"batch-{batch}" / f"repeat-{repeat}" / comparison_id / side / "program.r"
                if retained != expected.resolve():
                    errors.append({"reason": "retained-r-code-path-mismatch", "group": list(group), "side": side})
                    continue
                if not retained.is_file():
                    errors.append({"reason": "retained-r-code-not-found", "group": list(group), "side": side})
                else:
                    data = retained.read_bytes()
                    if (
                        artifact.get("size") != len(data)
                        or not valid_sha256(artifact.get("sha256"))
                        or artifact.get("sha256") != sha256(data).hexdigest()
                    ):
                        errors.append({"reason": "retained-r-code-hash-mismatch", "group": list(group), "side": side})
                    if run.get("r_code_size") != len(data) or run.get("r_code_sha256") != sha256(data).hexdigest():
                        errors.append({"reason": "run-r-code-hash-mismatch", "group": list(group), "side": side})
                    try:
                        recalculated_segment_evidence = json.loads(
                            json.dumps(segment_byte_evidence(data), ensure_ascii=False)
                        )
                    except (ValueError, OSError) as error:
                        recalculated_segment_evidence = {
                            "status": "unavailable",
                            "reason": str(error),
                        }
                    if run.get("segment_evidence") != recalculated_segment_evidence:
                        errors.append({"reason": "segment-evidence-mismatch", "group": list(group), "side": side})
                sidecars = artifact_record.get("sidecars") if isinstance(artifact_record, dict) else None
                expected_sidecars = {
                    "rcode_info": "rcode-info.txt",
                    "listing": "program.listing",
                    "xref": "program.xref",
                    "debug_list": "program.debug-list",
                }
                if not isinstance(sidecars, dict):
                    errors.append({"reason": "sidecar-record-missing", "group": list(group), "side": side})
                    continue
                for sidecar_name in sorted(set(sidecars) - set(expected_sidecars)):
                    errors.append(
                        {
                            "reason": "unexpected-sidecar",
                            "group": list(group),
                            "side": side,
                            "sidecar": sidecar_name,
                        }
                    )
                for sidecar_name, filename in expected_sidecars.items():
                    sidecar = sidecars.get(sidecar_name)
                    if not isinstance(sidecar, dict) or sidecar.get("status") == "unavailable":
                        errors.append(
                            {
                                "reason": "sidecar-unavailable",
                                "group": list(group),
                                "side": side,
                                "sidecar": sidecar_name,
                            }
                        )
                        continue
                    sidecar_path_value = sidecar.get("path")
                    if not safe_relative(sidecar_path_value):
                        errors.append(
                            {
                                "reason": "sidecar-path-invalid",
                                "group": list(group),
                                "side": side,
                                "sidecar": sidecar_name,
                            }
                        )
                        continue
                    sidecar_relative = Path(str(sidecar_path_value))
                    if sidecar_relative.parts and sidecar_relative.parts[0] == raw_root.name:
                        sidecar_relative = Path(*sidecar_relative.parts[1:])
                    retained_sidecar = (raw_root / sidecar_relative).resolve()
                    if not retained_sidecar.is_relative_to(raw_root):
                        errors.append(
                            {
                                "reason": "sidecar-path-escape",
                                "group": list(group),
                                "side": side,
                                "sidecar": sidecar_name,
                            }
                        )
                        continue
                    expected_sidecar = expected.parent / "oracles" / filename
                    if retained_sidecar != expected_sidecar.resolve():
                        errors.append(
                            {
                                "reason": "sidecar-path-mismatch",
                                "group": list(group),
                                "side": side,
                                "sidecar": sidecar_name,
                            }
                        )
                        continue
                    if not retained_sidecar.is_file():
                        errors.append(
                            {
                                "reason": "sidecar-not-found",
                                "group": list(group),
                                "side": side,
                                "sidecar": sidecar_name,
                            }
                        )
                        continue
                    sidecar_data = retained_sidecar.read_bytes()
                    if (
                        sidecar.get("size") != len(sidecar_data)
                        or not valid_sha256(sidecar.get("sha256"))
                        or sidecar.get("sha256") != sha256(sidecar_data).hexdigest()
                    ):
                        errors.append(
                            {
                                "reason": "sidecar-hash-mismatch",
                                "group": list(group),
                                "side": side,
                                "sidecar": sidecar_name,
                            }
                        )
        for case in cases:
            if not isinstance(case, dict) or output_root is None:
                continue
            source_file = case.get("source_file")
            if not safe_relative(source_file):
                errors.append({"reason": "source-snapshot-path-invalid", "case_id": case.get("case_id")})
                continue
            source_path = (output_root / str(source_file)).resolve()
            if not source_path.is_relative_to(output_root):
                errors.append({"reason": "source-snapshot-path-escape", "case_id": case.get("case_id")})
                continue
            if not source_path.is_file():
                errors.append({"reason": "source-snapshot-not-found", "case_id": case.get("case_id")})
            else:
                data = source_path.read_bytes()
                if not valid_sha256(case.get("source_sha256")) or sha256(data).hexdigest() != case.get("source_sha256"):
                    errors.append({"reason": "source-snapshot-hash-mismatch", "case_id": case.get("case_id")})

    return {
        "format": "progress-r-assign-instruction-path-matrix-validation-v1",
        "result_class": "metadata",
        "status": "pass" if not errors else "inconclusive",
        "claim": "Same-source-path compilation identity checks only; no opcode interpretation claimed.",
        "report": {"path": str(report_path), "sha256": report_digest},
        "artifact_check": "performed" if artifact_root is not None else "required",
        "errors": errors,
    }


def _retain_instruction_artifacts(
    result: dict[str, object],
    root: Path,
    *,
    mode: str,
    batch: int,
    repeat: int,
    case_id: str,
) -> dict[str, object]:
    """Persist accepted R-code and audit sidecars before temporary cleanup."""
    r_code = result.get("r_code")
    if not isinstance(r_code, Path) or not r_code.is_file():
        return {"status": "unavailable", "reason": "accepted-r-code-missing"}
    slot_root = root / mode / f"batch-{batch}" / f"repeat-{repeat}" / case_id
    retained_r_code = _retain_file(r_code, slot_root / "program.r", root)
    workdir = r_code.parent.parent
    sidecars: dict[str, object] = {}
    for kind, metadata in sorted((result.get("oracle_files") or {}).items()):
        if not isinstance(metadata, dict):
            sidecars[kind] = {"status": "unavailable", "reason": "invalid-oracle-record"}
            continue
        filename = metadata.get("file")
        if not isinstance(filename, str) or Path(filename).name != filename:
            sidecars[kind] = {"status": "unavailable", "reason": "invalid-oracle-name"}
            continue
        source = workdir / "oracles" / filename
        if not source.is_file():
            sidecars[kind] = {
                "status": "unavailable",
                "reason": "sidecar-missing",
                "file": filename,
            }
            continue
        sidecars[kind] = _retain_file(source, slot_root / "oracles" / filename, root)
    data = r_code.read_bytes()
    _slices, segment_evidence = _segment_slices(data)
    return {
        "status": "retained",
        "r_code": retained_r_code,
        "sidecars": sidecars,
        "segment_evidence": segment_evidence,
    }


def run_assign_instruction_experiments(
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    repeats: int = 5,
    batches: int = 2,
    modes: tuple[str, ...] = ("normal", "min-size"),
    retain_artifacts: bool = True,
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Run fixed-inventory ASSIGN frame derivation in both compiler modes."""
    if repeats != 5 or batches != 2:
        raise ValueError("ASSIGN instruction derivation requires exactly 5 repeats and 2 batches")
    if tuple(modes) != ("normal", "min-size"):
        raise ValueError("ASSIGN instruction derivation requires normal and min-size modes")
    validate_openedge_config(config)
    manifest = write_assign_instruction_experiments(output_directory, corpus_directory=corpus_directory)
    drivers: dict[str, Path] = {}
    profiles: dict[str, dict[str, object]] = {}
    observations: dict[str, dict[str, list[bytes]]] = {
        mode: {item["case_id"]: [] for item in manifest["cases"]}
        for mode in modes
    }
    segment_observations: dict[str, dict[str, list[dict[str, bytes]]]] = {
        mode: {item["case_id"]: [] for item in manifest["cases"]}
        for mode in modes
    }
    run_records: list[dict[str, object]] = []
    artifact_root = output_directory / "raw-artifacts"
    if retain_artifacts:
        artifact_root.mkdir(parents=True, exist_ok=True)
    driver_temporary = tempfile.TemporaryDirectory(prefix="progress-r-assign-instruction-driver-")
    driver_root = Path(driver_temporary.name)
    try:
        for mode in modes:
            driver = driver_root / f"assign_instruction_{mode}_driver.p"
            driver.write_bytes(assign_instruction_driver_source(mode).encode("cp850"))
            drivers[mode] = driver
            profiles[mode] = _profile(
                config,
                driver,
                manifest,
                flags=ASSIGN_COMPILER_FLAGS,
                compile_mode=mode,
            )
        with tempfile.TemporaryDirectory(prefix="progress-r-assign-instruction-frame-") as temporary_directory:
            outer = Path(temporary_directory)
            for batch in range(1, batches + 1):
                for repeat in range(1, repeats + 1):
                    for mode in modes:
                        for item in manifest["cases"]:
                            source = output_directory / item["source_file"]
                            source_data = source.read_bytes()
                            if sha256(source_data).hexdigest() != item["source_sha256"]:
                                raise ValueError(f"source SHA-256 changed during run: {item['case_id']}")
                            workdir = outer / mode / f"batch-{batch}" / item["case_id"] / f"repeat-{repeat}"
                            workdir.mkdir(parents=True, exist_ok=True)
                            (workdir / "temp").mkdir(parents=True, exist_ok=True)
                            canonical_source = workdir / "program.p"
                            canonical_source.write_bytes(source_data)
                            result = _compile_with_retries(
                                canonical_source,
                                drivers[mode],
                                config,
                                workdir,
                            )
                            record = {
                                "batch": batch,
                                "repeat": repeat,
                                "mode": mode,
                                "case_id": item["case_id"],
                                "slot_id": _slot_id(mode, batch, repeat, item["case_id"]),
                                "source_sha256": item["source_sha256"],
                                "accepted_observation": bool(result.get("accepted")),
                                **{key: value for key, value in result.items() if key != "r_code"},
                            }
                            record["compile_identity"] = _compile_identity(
                                canonical_source,
                                drivers[mode],
                                config,
                                _effective_compile_cwd(result, workdir),
                                compile_mode=mode,
                                flags=ASSIGN_COMPILER_FLAGS,
                            )
                            if "r_code" in result:
                                data = result["r_code"].read_bytes()
                                observations[mode][item["case_id"]].append(data)
                                slices, segment_evidence = _segment_slices(data)
                                segment_observations[mode][item["case_id"]].append(slices)
                                record.update(
                                    {
                                        "r_code_size": len(data),
                                        "r_code_sha256": sha256(data).hexdigest(),
                                        "segment_evidence": segment_evidence,
                                    }
                                )
                                if retain_artifacts:
                                    record["artifacts"] = _retain_instruction_artifacts(
                                        result,
                                        artifact_root,
                                        mode=mode,
                                        batch=batch,
                                        repeat=repeat,
                                        case_id=item["case_id"],
                                    )
                            elif retain_artifacts:
                                record["artifacts"] = {
                                    "status": "unavailable",
                                    "reason": "r-code-not-produced",
                                }
                            run_records.append(record)
    finally:
        driver_temporary.cleanup()

    mode_reports: dict[str, dict[str, object]] = {}
    for mode in modes:
        cases, deltas = _instruction_case_report(manifest, observations[mode])
        mode_reports[mode] = {
            "profile": profiles[mode],
            "cases": cases,
            "case_deltas": deltas,
            "segment_case_deltas": _segment_case_report(
                manifest,
                segment_observations[mode],
            ),
        }
    execution = _instruction_execution_summary(run_records, manifest, modes, batches, repeats)
    report: dict[str, object] = {
        "format": "progress-r-assign-instruction-frame-experiment-result-v4",
        "result_class": "metadata",
        "claim": "Controlled ASSIGN frame differentials only; no opcode or source reconstruction claimed.",
        "oracle_policy": manifest["oracle_policy"],
        "profiles": profiles,
        "modes": list(modes),
        "repeats_per_batch": repeats,
        "batches": batches,
        "manifest": manifest,
        "runs": run_records,
        "mode_reports": mode_reports,
        "execution": execution,
        "scheduled_slots": execution["scheduled_slots"],
        "accepted_observations": execution["accepted_observations"],
        "failed_attempts": execution["failed_attempts"],
        "complete": execution["complete"],
        "artifact_retention": {
            "status": "enabled" if retain_artifacts else "disabled",
            "root": artifact_root.name if retain_artifacts else None,
            "claim": "Accepted R-code and audit sidecars are retained with hashes; no source or sidecar enters parser input.",
        },
    }
    report["instruction_evidence"] = analyze_assign_instruction_report(report)
    return report


def run_assign_instruction_path_matrix_experiments(
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    phase: str = "derivation",
    repeats: int = 5,
    batches: int = 2,
    modes: tuple[str, ...] = ("normal", "min-size"),
    retain_artifacts: bool = True,
    corpus_directory: Path = Path("referencias"),
    cases: tuple[object, ...] | None = None,
    comparisons: tuple[dict[str, object], ...] | None = None,
) -> dict[str, object]:
    """Compare ASSIGN pairs while keeping both inputs at one source path."""
    if phase not in {"derivation", "holdout"}:
        raise ValueError("phase must be derivation or holdout")
    if repeats != 5 or batches != 2:
        raise ValueError("ASSIGN path matrix requires exactly 5 repeats and 2 batches")
    if tuple(modes) != ("normal", "min-size"):
        raise ValueError("ASSIGN path matrix requires normal and min-size modes")
    validate_openedge_config(config)
    selected_cases = (
        ASSIGN_INSTRUCTION_PATH_DERIVATION_CASES
        if phase == "derivation"
        else ASSIGN_INSTRUCTION_PATH_HOLDOUT_CASES
    ) if cases is None else cases
    selected_comparisons = (
        ASSIGN_INSTRUCTION_PATH_DERIVATION_COMPARISONS
        if phase == "derivation"
        else ASSIGN_INSTRUCTION_PATH_HOLDOUT_COMPARISONS
    ) if comparisons is None else comparisons
    manifest = write_assign_instruction_path_matrix(
        output_directory,
        cases=selected_cases,
        comparisons=selected_comparisons,
        phase=phase,
        corpus_directory=corpus_directory,
    )
    drivers: dict[str, Path] = {}
    profiles: dict[str, dict[str, object]] = {}
    observations: dict[str, dict[str, dict[str, list[bytes]]]] = {
        mode: {
            str(comparison["comparison_id"]): {"left": [], "right": []}
            for comparison in manifest["comparisons"]
        }
        for mode in modes
    }
    segment_observations: dict[str, dict[str, dict[str, list[dict[str, bytes]]]]] = {
        mode: {
            str(comparison["comparison_id"]): {"left": [], "right": []}
            for comparison in manifest["comparisons"]
        }
        for mode in modes
    }
    retained_paths: dict[str, dict[str, dict[str, list[Path]]]] = {
        mode: {
            str(comparison["comparison_id"]): {"left": [], "right": []}
            for comparison in manifest["comparisons"]
        }
        for mode in modes
    }
    run_records: list[dict[str, object]] = []
    artifact_root = output_directory / "raw-artifacts"
    if retain_artifacts:
        artifact_root.mkdir(parents=True, exist_ok=True)
    case_by_id = {str(item["case_id"]): item for item in manifest["cases"]}
    driver_temporary = tempfile.TemporaryDirectory(prefix="progress-r-assign-instruction-path-driver-")
    driver_root = Path(driver_temporary.name)
    try:
        for mode in modes:
            driver = driver_root / f"assign_instruction_path_{mode}_driver.p"
            driver.write_bytes(assign_instruction_driver_source(mode).encode("cp850"))
            drivers[mode] = driver
            profiles[mode] = _profile(
                config,
                driver,
                manifest,
                flags=ASSIGN_COMPILER_FLAGS,
                compile_mode=mode,
            )
        with tempfile.TemporaryDirectory(prefix="progress-r-assign-instruction-path-") as temporary_directory:
            outer = Path(temporary_directory)
            for batch in range(1, batches + 1):
                for repeat in range(1, repeats + 1):
                    for comparison in manifest["comparisons"]:
                        comparison_id = str(comparison["comparison_id"])
                        pair_source_path = (
                            outer
                            / "source-paths"
                            / comparison_id
                            / f"batch-{batch}"
                            / f"repeat-{repeat}"
                            / "program.p"
                        )
                        pair_source_path.parent.mkdir(parents=True, exist_ok=True)
                        for mode in modes:
                            for side, case_key in (
                                ("left", str(comparison["left_case"])),
                                ("right", str(comparison["right_case"])),
                            ):
                                case = case_by_id[case_key]
                                source = output_directory / str(case["source_file"])
                                source_data = source.read_bytes()
                                if sha256(source_data).hexdigest() != case["source_sha256"]:
                                    raise ValueError(f"source SHA-256 changed during run: {case_key}")
                                pair_source_path.write_bytes(source_data)
                                workdir = (
                                    outer
                                    / mode
                                    / f"batch-{batch}"
                                    / f"repeat-{repeat}"
                                    / comparison_id
                                    / side
                                )
                                workdir.mkdir(parents=True, exist_ok=True)
                                (workdir / "temp").mkdir(parents=True, exist_ok=True)
                                result = _compile_with_retries(
                                    pair_source_path,
                                    drivers[mode],
                                    config,
                                    workdir,
                                )
                                record = {
                                    "batch": batch,
                                    "repeat": repeat,
                                    "mode": mode,
                                    "comparison_id": comparison_id,
                                    "side": side,
                                    "case_id": case_key,
                                    "slot_id": (
                                        f"{mode}/batch-{batch}/repeat-{repeat}/"
                                        f"{comparison_id}/{side}"
                                    ),
                                    "source_sha256": case["source_sha256"],
                                    "accepted_observation": bool(result.get("accepted")),
                                    **{key: value for key, value in result.items() if key != "r_code"},
                                }
                                # Build identity before the pair source is overwritten by the other side.
                                record["compile_identity"] = _compile_identity(
                                    pair_source_path,
                                    drivers[mode],
                                    config,
                                    _effective_compile_cwd(result, workdir),
                                    compile_mode=mode,
                                    flags=ASSIGN_COMPILER_FLAGS,
                                )
                                if "r_code" in result:
                                    data = result["r_code"].read_bytes()
                                    observations[mode][comparison_id][side].append(data)
                                    slices, segment_evidence = _segment_slices(data)
                                    segment_observations[mode][comparison_id][side].append(slices)
                                    record.update(
                                        {
                                            "r_code_size": len(data),
                                            "r_code_sha256": sha256(data).hexdigest(),
                                            "segment_evidence": segment_evidence,
                                        }
                                    )
                                    if retain_artifacts:
                                        record["artifacts"] = _retain_instruction_artifacts(
                                            result,
                                            artifact_root,
                                            mode=mode,
                                            batch=batch,
                                            repeat=repeat,
                                            case_id=f"{comparison_id}/{side}",
                                        )
                                        retained = record["artifacts"].get("r_code")
                                        if isinstance(retained, dict) and isinstance(retained.get("path"), str):
                                            retained_paths[mode][comparison_id][side].append(
                                                artifact_root / Path(retained["path"]).relative_to(artifact_root.name)
                                            )
                                elif retain_artifacts:
                                    record["artifacts"] = {
                                        "status": "unavailable",
                                        "reason": "r-code-not-produced",
                                    }
                                run_records.append(record)
    finally:
        driver_temporary.cleanup()

    mode_reports: dict[str, dict[str, object]] = {}
    for mode in modes:
        comparison_reports: list[dict[str, object]] = []
        case_reports: dict[str, dict[str, object]] = {}
        for comparison in manifest["comparisons"]:
            comparison_id = str(comparison["comparison_id"])
            left_case = str(comparison["left_case"])
            right_case = str(comparison["right_case"])
            left_values = observations[mode][comparison_id]["left"]
            right_values = observations[mode][comparison_id]["right"]
            left_key = f"{comparison_id}/left"
            right_key = f"{comparison_id}/right"
            case_reports[left_key] = {
                **analyze_case(left_key, left_values),
                "source_case_id": left_case,
                "role": comparison["role"],
            } if left_values else {
                "case_id": left_key,
                "source_case_id": left_case,
                "observation_count": 0,
                "status": "no-observations",
            }
            case_reports[right_key] = {
                **analyze_case(right_key, right_values),
                "source_case_id": right_case,
                "role": comparison["role"],
            } if right_values else {
                "case_id": right_key,
                "source_case_id": right_case,
                "observation_count": 0,
                "status": "no-observations",
            }
            left_volatile = observed_volatile_spans(left_values)[1] if left_values else []
            right_volatile = observed_volatile_spans(right_values)[1] if right_values else []
            left_paths = retained_paths[mode][comparison_id]["left"]
            right_paths = retained_paths[mode][comparison_id]["right"]
            pair_records = [
                item
                for item in run_records
                if item.get("mode") == mode and item.get("comparison_id") == comparison_id
            ]
            pairs_by_slot: dict[tuple[object, object], dict[str, dict[str, object]]] = {}
            for item in pair_records:
                slot = (item.get("batch"), item.get("repeat"))
                pairs_by_slot.setdefault(slot, {})[str(item["side"])] = item
            path_pairs = [
                {
                    "left": pair.get("left", {}).get("compile_identity", {}).get("source_path"),
                    "right": pair.get("right", {}).get("compile_identity", {}).get("source_path"),
                    "left_propath": pair.get("left", {}).get("compile_identity", {}).get("propath"),
                    "right_propath": pair.get("right", {}).get("compile_identity", {}).get("propath"),
                }
                for pair in pairs_by_slot.values()
            ]
            path_control = {
                "same_source_path": bool(path_pairs) and all(item["left"] == item["right"] for item in path_pairs),
                "same_propath": bool(path_pairs) and all(item["left_propath"] == item["right_propath"] for item in path_pairs),
                "distinct_process_cwd": bool(path_pairs) and all(
                    pair.get("left", {}).get("compile_identity", {}).get("process_cwd")
                    != pair.get("right", {}).get("compile_identity", {}).get("process_cwd")
                    for pair in pairs_by_slot.values()
                ),
                "source_hashes_differ": case_by_id[left_case]["source_sha256"]
                != case_by_id[right_case]["source_sha256"],
                "slot_count": len(path_pairs),
            }
            segment_manifest = {"comparisons": [comparison]}
            segment_comparison = _segment_case_report(
                segment_manifest,
                {
                    left_case: segment_observations[mode][comparison_id]["left"],
                    right_case: segment_observations[mode][comparison_id]["right"],
                },
            )[0]
            comparison_report: dict[str, object] = {
                "comparison_id": comparison_id,
                "left_case": left_case,
                "right_case": right_case,
                "axis": comparison["axis"],
                "role": comparison["role"],
                "status": "inconclusive",
                "path_control": path_control,
                "segment_comparison": segment_comparison,
            }
            if len(left_paths) == batches * repeats and len(right_paths) == batches * repeats:
                stable_delta = derive_stable_case_deltas(
                    left_case,
                    left_values,
                    right_case,
                    right_values,
                    left_volatile,
                    right_volatile,
                    changed_axis=str(comparison["axis"]),
                    comparison_id=comparison_id,
                )
                comparison_report.update(
                    {
                        "status": "observed",
                        "diff": _summarize_diff(
                            diff_r_code(left_paths[0], right_paths[0]),
                            left_case,
                            right_case,
                        ),
                        "stable_delta": stable_delta,
                        "repeat_pair_hashes": {
                            "left": [item.get("r_code_sha256") for item in pair_records if item.get("side") == "left"],
                            "right": [item.get("r_code_sha256") for item in pair_records if item.get("side") == "right"],
                        },
                    }
                )
            comparison_reports.append(comparison_report)
        mode_reports[mode] = {
            "profile": profiles[mode],
            "cases": case_reports,
            "comparisons": comparison_reports,
        }

    scheduled_slots = len(manifest["comparisons"]) * len(modes) * batches * repeats * 2
    accepted_observations = sum(bool(item.get("accepted_observation")) for item in run_records)
    report: dict[str, object] = {
        "format": "progress-r-assign-instruction-path-matrix-result-v1",
        "result_class": "metadata",
        "claim": "Same-source-path ASSIGN byte differentials only; no opcode or source reconstruction claimed.",
        "oracle_policy": manifest["oracle_policy"],
        "phase": phase,
        "profiles": profiles,
        "modes": list(modes),
        "repeats_per_batch": repeats,
        "batches": batches,
        "manifest": manifest,
        "runs": run_records,
        "mode_reports": mode_reports,
        "execution": {
            "scheduled_slots": scheduled_slots,
            "accepted_observations": accepted_observations,
            "complete": len(run_records) == scheduled_slots and accepted_observations == scheduled_slots,
        },
        "artifact_retention": {
            "status": "enabled" if retain_artifacts else "disabled",
            "root": artifact_root.name if retain_artifacts else None,
            "claim": "Accepted R-code and audit sidecars are retained with hashes; no source or sidecar enters parser input.",
        },
    }
    return report


def run_assign_instruction_path_matrix_holdout_experiments(
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    repeats: int = 5,
    batches: int = 2,
    modes: tuple[str, ...] = ("normal", "min-size"),
    retain_artifacts: bool = True,
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Run disjoint same-source-path ASSIGN comparisons without fitting a rule."""
    return run_assign_instruction_path_matrix_experiments(
        output_directory,
        config,
        phase="holdout",
        repeats=repeats,
        batches=batches,
        modes=modes,
        retain_artifacts=retain_artifacts,
        corpus_directory=corpus_directory,
    )


def _observe_instruction_frames(
    data: bytes,
    candidate_fields: list[dict[str, object]],
) -> dict[str, object]:
    locator_counts: list[int] = []
    frame_observations: list[dict[str, object]] = []
    for index, field in enumerate(candidate_fields):
        matches = locate_frame(data, field)
        locator_counts.append(len(matches))
        frame_observations.append(
            {
                "field_index": index,
                "match_count": len(matches),
                "matches": [
                    {"offset": offset, "hex": payload.hex()}
                    for offset, payload in matches
                ],
            }
        )
    return {
        "locator_counts": locator_counts,
        "frame_observations": frame_observations,
        "outcome": (
            "inconclusive_semantics_not_declared"
            if locator_counts and all(count == 1 for count in locator_counts)
            else "inconclusive_locator"
        ),
    }


def run_assign_instruction_holdouts(
    rule_path: Path,
    rule_sha256: str,
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    repeats: int = 5,
    batches: int = 2,
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Blindly validate frozen frame locators in both compiler modes."""
    if repeats != 5 or batches != 2:
        raise ValueError("ASSIGN instruction holdout requires exactly 5 repeats and 2 batches")
    validate_openedge_config(config)
    rule = read_frozen_instruction_rule(rule_path, rule_sha256)
    manifest = write_assign_instruction_holdouts(output_directory, corpus_directory=corpus_directory)
    rule_holdouts = {item["case_id"]: item for item in rule["preregistered_holdouts"]}
    for item in manifest["cases"]:
        frozen = rule_holdouts.get(item["case_id"])
        if frozen is None or frozen["source_sha256"] != item["source_sha256"]:
            raise ValueError(f"holdout source SHA-256 mismatch: {item['case_id']}")

    drivers: dict[str, Path] = {}
    profile_matches: dict[str, bool] = {}
    runs: list[dict[str, object]] = []
    driver_temporary = tempfile.TemporaryDirectory(prefix="progress-r-assign-instruction-holdout-driver-")
    driver_root = Path(driver_temporary.name)
    try:
        for mode in COMPILE_MODES:
            driver = driver_root / f"assign_instruction_{mode}_driver.p"
            driver.write_bytes(assign_instruction_driver_source(mode).encode("cp850"))
            drivers[mode] = driver
            current_profile = _profile(
                config,
                driver,
                manifest,
                flags=ASSIGN_COMPILER_FLAGS,
                compile_mode=mode,
            )
            expected_profile = rule["profiles"][mode]
            profile_matches[mode] = (
                current_profile["profile_fingerprint_sha256"]
                == expected_profile["profile_fingerprint_sha256"]
            )
            if not profile_matches[mode]:
                raise ValueError(f"compiler profile fingerprint mismatch: {mode}")
        with tempfile.TemporaryDirectory(prefix="progress-r-assign-instruction-holdout-") as temporary_directory:
            outer = Path(temporary_directory)
            for batch in range(1, batches + 1):
                for repeat in range(1, repeats + 1):
                    for mode in COMPILE_MODES:
                        for item in manifest["cases"]:
                            workdir = outer / mode / f"batch-{batch}" / item["case_id"] / f"repeat-{repeat}"
                            workdir.mkdir(parents=True, exist_ok=True)
                            (workdir / "temp").mkdir(parents=True, exist_ok=True)
                            source = output_directory / item["source_file"]
                            source_data = source.read_bytes()
                            if sha256(source_data).hexdigest() != item["source_sha256"]:
                                raise ValueError(f"source SHA-256 changed during holdout: {item['case_id']}")
                            canonical_source = workdir / "program.p"
                            canonical_source.write_bytes(source_data)
                            result = _compile_with_retries(
                                canonical_source,
                                drivers[mode],
                                config,
                                workdir,
                            )
                            record: dict[str, object] = {
                                "batch": batch,
                                "repeat": repeat,
                                "mode": mode,
                                "case_id": item["case_id"],
                                "source_sha256": item["source_sha256"],
                                "compile_status": result.get("status"),
                                "return_code": result.get("return_code"),
                                "oracle_files": result.get("oracle_files", {}),
                                **_compile_audit_fields(result),
                            }
                            record["compile_identity"] = _compile_identity(
                                canonical_source,
                                drivers[mode],
                                config,
                                _effective_compile_cwd(result, workdir),
                                compile_mode=mode,
                                flags=ASSIGN_COMPILER_FLAGS,
                            )
                            if "r_code" not in result:
                                record["outcome"] = "inconclusive_compilation"
                            else:
                                data = result["r_code"].read_bytes()
                                observation = _observe_instruction_frames(
                                    data,
                                    rule["candidate_fields"],
                                )
                                record.update(observation)
                                for index, count in enumerate(observation["locator_counts"]):
                                    record[f"frame[{index}]_locator_match_count"] = count
                            runs.append(record)
    finally:
        driver_temporary.cleanup()

    outcomes = {item.get("outcome") for item in runs}
    matched = sum(item.get("outcome") == "matched" for item in runs)
    if len(runs) == 40 and matched == 40:
        status = "holdout_frame_supported"
    elif "inconclusive_compilation" in outcomes:
        status = "inconclusive_compilation"
    elif "inconclusive_semantics_not_declared" in outcomes:
        status = "inconclusive_semantics_not_declared"
    elif "inconclusive_locator" in outcomes:
        status = "inconclusive_locator"
    else:
        status = "mixed_holdout_results"
    return {
        "format": "progress-r-assign-instruction-frame-holdout-result-v4",
        "result_class": "metadata",
        "claim": "Blind test of frozen frame locators only; no opcode or source reconstruction.",
        "oracle_policy": rule["oracle_policy"],
        "frozen_rule": {"rule_id": rule["rule_id"], "sha256": rule_sha256},
        "profile_matches": profile_matches,
        "runs": runs,
        "summary": {
            "required_observations": 40,
            "successful_observations": sum(item.get("compile_status") == "compiled" for item in runs),
            "unique_locator_observations": sum(
                item.get("outcome") == "inconclusive_semantics_not_declared" for item in runs
            ),
            "matched_observations": matched,
            "status": status,
        },
        "not_claimed": [
            "opcode decoding",
            "instruction semantic decoding",
            "procedure-body recovery",
            "functional decompilation",
        ],
        "rule_sha256_after_run": instruction_file_sha256(rule_path),
    }


def run_literal_holdout(
    rule_path: Path,
    rule_sha256: str,
    output_directory: Path,
    config: OpenEdgeConfig,
    *,
    repeats: int = 5,
    batches: int = 2,
    corpus_directory: Path = Path("referencias"),
) -> dict[str, object]:
    """Blindly validate a frozen rule; never fit or modify it."""
    if repeats != 5 or batches != 2:
        raise ValueError("holdout requires exactly 5 repeats and 2 batches")
    validate_openedge_config(config)
    rule = read_frozen_rule(rule_path, rule_sha256)
    holdout = write_stability_holdout(output_directory, corpus_directory=corpus_directory)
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
                    result = _compile_with_retries(
                        canonical_source,
                        driver_source,
                        config,
                        workdir,
                        compiler=_compile_one,
                    )
                    record: dict[str, object] = {
                        "batch": batch,
                        "repeat": repeat,
                        "compile_status": result.get("status"),
                        "return_code": result.get("return_code"),
                        **_compile_audit_fields(result),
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
