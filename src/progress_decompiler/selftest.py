"""Headless self-test proving a build inspects one synthetic R-code file.

Used by packaged-build homologation: it reads the input as untrusted bytes (never
executes it), runs the normal inspection service, then verifies the emitted files.
The windowed executable has no console, so the result is also written to
``self-test.json`` inside the output directory; the process exit code is the verdict.
"""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import TextIO

from .encoding import write_bytes_atomically
from .inspection_service import InspectionService
from .models import InspectionRequest
from .reconstruction import DEFAULT_LINE_ENDING

SELF_TEST_FLAG = "--self-test"
RESULT_FILENAME = "self-test.json"
SCHEMA = "progress_r_inspector_self_test_v1"

EXIT_PASS = 0
EXIT_FAILED = 2
EXIT_USAGE = 64


def _fail(
    output_directory: Path | None,
    input_path: Path | None,
    message: str,
    stderr: TextIO | None,
) -> int:
    if stderr is not None:
        print(f"self-test failed: {message}", file=stderr)
    if output_directory is not None:
        payload = {
            "schema": SCHEMA,
            "status": "fail",
            "input": str(input_path) if input_path is not None else None,
            "error": message,
        }
        _write_result(output_directory, payload)
    return EXIT_FAILED


def _write_result(output_directory: Path, payload: dict[str, object]) -> None:
    """Best effort: a result file that cannot be written must not mask the verdict."""
    target = output_directory / RESULT_FILENAME
    try:
        if target.exists():
            return
        data = (json.dumps(payload, ensure_ascii=True, indent=2, sort_keys=True) + "\n").encode("ascii")
        write_bytes_atomically(target, data)
    except (OSError, ValueError):
        return


def run_self_test(
    input_path: Path,
    output_directory: Path,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    line_ending: str = DEFAULT_LINE_ENDING,
) -> int:
    """Inspect ``input_path`` into ``output_directory`` and verify the artifacts."""
    input_path = Path(input_path).expanduser()
    output_directory = Path(output_directory).expanduser().resolve()

    if (output_directory / RESULT_FILENAME).exists():
        return _fail(None, input_path, f"{RESULT_FILENAME} already exists in {output_directory}", stderr)

    result = InspectionService().inspect_one(
        InspectionRequest(
            input_path=input_path,
            output_directory=output_directory,
            write_report=True,
            write_source=True,
            conflict_policy="fail",
            line_ending=line_ending,
        )
    )
    if result.status != "completed":
        return _fail(output_directory, input_path, result.error or result.status, stderr)
    if result.report_path is None or result.source_path is None:
        return _fail(output_directory, input_path, "report or source output was not produced", stderr)

    try:
        report = json.loads(result.report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return _fail(output_directory, input_path, f"report is not readable JSON: {error}", stderr)
    if not isinstance(report, dict) or report.get("result_class") != result.result_class:
        return _fail(output_directory, input_path, "report result_class does not match the inspection", stderr)

    try:
        raw = result.source_path.read_bytes()
        text = raw.decode("cp850", errors="strict")
        if text.encode("cp850", errors="strict") != raw:
            raise ValueError("CP850 round trip changed the bytes")
    except (OSError, ValueError) as error:
        return _fail(output_directory, input_path, f"source is not valid CP850: {error}", stderr)
    if "DOCUMENTARY RECONSTRUCTION" not in text:
        return _fail(output_directory, input_path, "source lacks the documentary marker", stderr)

    if result.text_path is None:
        return _fail(output_directory, input_path, "text candidates file was not produced", stderr)
    reconstruction = report.get("reconstruction")
    reconstruction = reconstruction if isinstance(reconstruction, dict) else {}
    try:
        text_raw = result.text_path.read_bytes()
        text_body = text_raw.decode("cp850", errors="strict")
        if text_body.encode("cp850", errors="strict") != text_raw:
            raise ValueError("CP850 round trip changed the bytes")
    except (OSError, ValueError) as error:
        return _fail(output_directory, input_path, f"text candidates file is not valid CP850: {error}", stderr)
    if "TEXTOS EXTRAIDOS" not in text_body:
        return _fail(output_directory, input_path, "text candidates file lacks its header", stderr)
    if reconstruction.get("text_candidates_path") != result.text_path.name:
        return _fail(output_directory, input_path, "report does not point at the text candidates file", stderr)
    if reconstruction.get("text_candidates_sha256") != sha256(text_raw).hexdigest():
        return _fail(output_directory, input_path, "report text_candidates_sha256 does not match the file", stderr)

    payload: dict[str, object] = {
        "schema": SCHEMA,
        "status": "pass",
        "input": str(result.input_path),
        "report": str(result.report_path),
        "source": str(result.source_path),
        "result_class": result.result_class,
        "source_encoding": "cp850",
        "source_sha256": sha256(raw).hexdigest(),
        "text_candidates": {
            "path": str(result.text_path),
            "sha256": sha256(text_raw).hexdigest(),
            "count": reconstruction.get("text_candidates_count"),
            "encoding": "cp850",
        },
        "claim": "structural inspection with documentary source; functional reconstruction only for the proven subset, refused otherwise",
    }
    _write_result(output_directory, payload)
    if stdout is not None:
        print(json.dumps(payload, ensure_ascii=True, sort_keys=True), file=stdout)
    return EXIT_PASS


def self_test_main(
    args: list[str],
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    line_ending: str = DEFAULT_LINE_ENDING,
) -> int:
    """Entry for ``--self-test INPUT.r OUTPUT_DIR`` (arguments after the flag)."""
    if len(args) != 2:
        if stderr is not None:
            print("usage: --self-test INPUT.r OUTPUT_DIRECTORY", file=stderr)
        return EXIT_USAGE
    return run_self_test(Path(args[0]), Path(args[1]), stdout=stdout, stderr=stderr, line_ending=line_ending)
