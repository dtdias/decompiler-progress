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

from .binary_diff import diff_r_code
from .corpus import extract_procedures
from .samples import write_controlled_experiments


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
    output_directory.mkdir()
    status_path = workdir / "compiler.status"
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
        result["status"] = "status_missing"
    else:
        result["compiler_status"] = status_path.read_text(encoding="cp850", errors="replace")[-4000:]
    r_code = output_directory / f"{source.stem}.r"
    if process.returncode == 0 and r_code.is_file():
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
