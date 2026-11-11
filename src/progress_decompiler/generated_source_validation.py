"""Compile an isolated copy of an already generated `.p`; promote the result class only with real compiler evidence."""

from __future__ import annotations

import copy
from hashlib import sha256
from pathlib import Path
import tempfile
from typing import Callable

from . import openedge


def validate_generated_source(
    p_path: Path,
    config: openedge.OpenEdgeConfig | None,
    *,
    compiler: Callable[[Path, Path, openedge.OpenEdgeConfig, Path], dict[str, object]] | None = None,
) -> dict[str, object]:
    """Compile a copy of `p_path` in its own temp dir; never touch the original or a `.r`."""
    if config is None:
        return {"status": "skipped", "reason": "no OpenEdge configuration provided"}
    try:
        openedge.validate_openedge_config(config)
    except openedge.OpenEdgeConfigurationError as error:
        return {"status": "configuration_error", "reason": str(error)}

    runner = compiler or openedge._compile_one
    source_bytes = p_path.read_bytes()

    with tempfile.TemporaryDirectory(prefix="progress-r-validation-") as temporary_directory:
        workdir = Path(temporary_directory)
        (workdir / "temp").mkdir(parents=True, exist_ok=True)
        source_copy = workdir / p_path.name
        source_copy.write_bytes(source_bytes)
        driver = workdir / "_compile_driver.p"
        driver.write_bytes(openedge.controlled_driver_source("normal").encode("cp850"))

        result = dict(runner(source_copy, driver, config, workdir))
        result.pop("r_code", None)
        identity = openedge._compile_identity(
            source_copy,
            driver,
            config,
            openedge._effective_compile_cwd(result, workdir),
            compile_mode="normal",
            flags=openedge.CONTROLLED_COMPILER_FLAGS,
        )
        result["compile_identity"] = identity
        result["source_sha256"] = identity["source_sha256"]
        return result


def promote_result_class(report: dict[str, object], validation: dict[str, object]) -> dict[str, object]:
    """Return a new report; promote `reconstruction.result_class` to `compilation-validated` only with full compiler evidence tied to this report's `.p`."""
    new_report = copy.deepcopy(report)
    reconstruction = new_report.get("reconstruction")
    if not isinstance(reconstruction, dict):
        return new_report

    functional_reconstruction = reconstruction.get("functional_reconstruction")
    functional_status = (
        functional_reconstruction.get("status") if isinstance(functional_reconstruction, dict) else None
    )

    reason: str | None = None
    if reconstruction.get("functions_decoded", 0) and reconstruction.get("result_class") == "partial-non-compilable":
        reason = "remaining program logic is not recovered; compilation cannot promote a partial reconstruction"
    elif functional_status == "refused":
        reason = "functional reconstruction was refused; compiler evidence cannot promote a refused family"
    elif validation.get("status") != "compiled":
        reason = f"validation status is {validation.get('status')!r}, not 'compiled'"
    elif validation.get("return_code") != 0:
        reason = f"validation return_code is {validation.get('return_code')!r}, not 0"
    else:
        compile_identity = validation.get("compile_identity")
        compiler_path = compile_identity.get("compiler_path") if isinstance(compile_identity, dict) else None
        compiler_sha256 = compile_identity.get("compiler_sha256") if isinstance(compile_identity, dict) else None
        validation_source_sha256 = validation.get("source_sha256")
        if not isinstance(compile_identity, dict) or not compiler_path or not compiler_sha256:
            reason = "validation is missing compile_identity with compiler_path and compiler_sha256"
        elif not validation_source_sha256:
            reason = "validation is missing source_sha256"
        else:
            generated_source = new_report.get("reconstructed_abl")
            output_encoding = reconstruction.get("output_encoding")
            if not isinstance(generated_source, str) or not isinstance(output_encoding, str):
                reason = "report is missing the generated .p source or its output encoding"
            else:
                try:
                    report_source_sha256 = sha256(generated_source.encode(output_encoding)).hexdigest()
                except (LookupError, UnicodeEncodeError) as error:
                    reason = f"unable to encode the report's .p source as {output_encoding!r}: {error}"
                else:
                    if report_source_sha256 != validation_source_sha256:
                        reason = "validation source_sha256 does not match this report's generated .p"

    compilation_evidence = copy.deepcopy(validation)
    if reason is None:
        reconstruction["result_class"] = "compilation-validated"
    else:
        compilation_evidence["reason"] = reason
    reconstruction["compilation"] = compilation_evidence
    return new_report
