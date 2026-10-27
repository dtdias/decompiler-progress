"""Auditable JSON reports for structural inspection."""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path

from .corpus import extract_procedures, inspect_corpus
from .detector import detect_r_code
from .procedure_records import records_as_dict, extract_proc_records
from .r_code import inspect_r_code
from .segments import extract_segments
from .encoding import write_bytes_atomically
from .samples import assert_safe_output_directory


def build_inspection_report(
    r_code: Path,
    *,
    corpus_root: Path | None = None,
    corpus_snapshot: dict[str, object] | None = None,
) -> dict[str, object]:
    procedures = [asdict(item) for item in extract_procedures(r_code)]
    try:
        segments_data = extract_segments(r_code).as_dict()
    except (ValueError, OSError):
        segments_data = None
    return {
        "result_class": "metadata",
        "claim": "Structural procedure-name extraction only; procedure bodies are not recovered.",
        "corpus": (
            corpus_snapshot
            if corpus_snapshot is not None
            else inspect_corpus(corpus_root)
            if corpus_root is not None
            else None
        ),
        "r_code": str(r_code.resolve()),
        "r_code_metadata": inspect_r_code(r_code),
        "r_code_detection": detect_r_code(r_code).as_dict(),
        "procedures": procedures,
        "procedure_records": records_as_dict(extract_proc_records(r_code)),
        "segments": segments_data,
    }


def write_json_report(
    path: Path,
    report: dict[str, object],
    *,
    corpus_directory: Path | None = None,
) -> None:
    if corpus_directory is not None:
        assert_safe_output_directory(path.parent, corpus_directory)
    write_bytes_atomically(
        path,
        (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
    )
