"""Explicit, isolated validation of controlled ABL samples."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from .corpus import extract_procedures


class CompilerConfigurationError(ValueError):
    """Raised before a configured compiler process is started."""


@dataclass(frozen=True)
class CompilerConfig:
    executable: Path
    arguments: tuple[str, ...]
    timeout_seconds: int


def load_compiler_config(path: Path) -> CompilerConfig:
    """Load an explicit compiler command without assuming OpenEdge CLI syntax."""
    data = json.loads(path.read_text(encoding="utf-8"))
    executable = data.get("executable")
    arguments = data.get("arguments")
    timeout_seconds = data.get("timeout_seconds", 60)
    if not isinstance(executable, str) or not executable:
        raise CompilerConfigurationError("Compiler config requires a non-empty executable")
    if not isinstance(arguments, list) or not all(isinstance(argument, str) for argument in arguments):
        raise CompilerConfigurationError("Compiler config requires an arguments string list")
    if not isinstance(timeout_seconds, int) or not 1 <= timeout_seconds <= 3600:
        raise CompilerConfigurationError("timeout_seconds must be an integer from 1 to 3600")
    invalid_template = any(
        "{" in argument.replace("{source}", "").replace("{output}", "")
        or "}" in argument.replace("{source}", "").replace("{output}", "")
        for argument in arguments
    )
    if invalid_template:
        raise CompilerConfigurationError("Only {source} and {output} placeholders are allowed")
    return CompilerConfig(Path(executable), tuple(arguments), timeout_seconds)


def _render_arguments(config: CompilerConfig, source: Path, output: Path) -> list[str]:
    return [argument.replace("{source}", str(source)).replace("{output}", str(output)) for argument in config.arguments]


def validate_compiled_sample(source: Path, procedure_name: str, config: CompilerConfig) -> dict[str, object]:
    """Compile a source copy in a temporary directory and inspect output as data only."""
    if not config.executable.is_file():
        raise CompilerConfigurationError(f"Configured compiler does not exist: {config.executable}")
    with tempfile.TemporaryDirectory(prefix="progress-r-validation-") as temporary_directory:
        workdir = Path(temporary_directory)
        isolated_source = workdir / source.name
        expected_r_code = workdir / f"{source.stem}.r"
        shutil.copy2(source, isolated_source)
        command = [str(config.executable), *_render_arguments(config, isolated_source, expected_r_code)]
        try:
            completed = subprocess.run(
                command,
                cwd=workdir,
                capture_output=True,
                text=True,
                timeout=config.timeout_seconds,
                shell=False,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return {"status": "compiler_timeout", "timeout_seconds": config.timeout_seconds}
        result: dict[str, object] = {
            "status": "compile_failed" if completed.returncode else "compiled",
            "return_code": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
        if completed.returncode or not expected_r_code.is_file():
            if not completed.returncode:
                result["status"] = "r_code_missing"
            return result
        matching = next(
            (
                procedure
                for procedure in extract_procedures(expected_r_code)
                if procedure.name.casefold() == procedure_name.casefold()
            ),
            None,
        )
        if matching is None:
            result["status"] = "marker_not_found"
        else:
            result["status"] = "structural_marker_verified"
            result["evidence"] = asdict(matching)
        return result


def validate_controlled_samples(source_directory: Path, config_path: Path) -> list[dict[str, object]]:
    """Validate manifest-declared samples after checking their CP850 input hashes."""
    config = load_compiler_config(config_path)
    manifest = json.loads((source_directory / "manifest.json").read_text(encoding="utf-8"))
    results: list[dict[str, object]] = []
    for sample in manifest["samples"]:
        source = source_directory / Path(sample["source_file"]).name
        result: dict[str, object] = {"identifier": sample["identifier"], "construct": sample["construct"]}
        if not source.is_file() or sha256(source.read_bytes()).hexdigest() != sample["source_sha256"]:
            result["status"] = "source_hash_mismatch"
        else:
            result.update(validate_compiled_sample(source, sample["procedure_name"], config))
        results.append(result)
    return results
