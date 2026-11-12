"""Auditable JSON reports for structural inspection."""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path

from .assign_decoder import decode_assign_literals
from .assign_generator import generate_source
from .binary_reader import BoundedBinary
from .corpus import extract_procedures_from_bytes, inspect_corpus
from .compiler_profile import classify_compiler_header
from .detector import detect_r_code_bytes
from . import function_decoder
from .procedure_links import (
    link_procedure_records_to_code_ranges,
    procedure_code_links_as_dict,
)
from .procedure_records import parse_proc_records, records_as_dict
from .reconstruction import DEFAULT_LINE_ENDING, build_documentary_reconstruction
from .r_code import inspect_r_code_bytes
from .segments import parse_segments_from_bytes, verified_segment_ranges
from .encoding import write_bytes_atomically
from .samples import assert_safe_output_directory


def build_inspection_report(
    r_code: Path,
    *,
    corpus_root: Path | None = None,
    corpus_snapshot: dict[str, object] | None = None,
    line_ending: str = DEFAULT_LINE_ENDING,
) -> dict[str, object]:
    binary = BoundedBinary.read(r_code)
    data = binary.data
    procedures = [asdict(item) for item in extract_procedures_from_bytes(data)]
    records = parse_proc_records(data)
    procedure_records = records_as_dict(records)
    segments_data: dict[str, object] | None = None
    procedure_code_links: dict[str, object] = {
        "status": "unavailable",
        "result_class": "metadata",
        "claim": (
            "Procedure-to-code links are structural candidates only; procedure bodies, "
            "instruction boundaries, opcodes, operands, and execution order are not recovered."
        ),
        "links": [],
        "reason": "bounded R-code or verified segment ranges unavailable",
    }
    try:
        segment_map = parse_segments_from_bytes(data)
        segments_data = segment_map.as_dict()
        if segment_map.fixed_table is not None:
            ranges = verified_segment_ranges(segment_map)
            procedure_code_links = {
                "status": "observed",
                "result_class": "metadata",
                "claim": (
                    "Structural range associations only; name anchors are candidates, "
                    "not procedure-body or instruction recovery."
                ),
                "parser": "progress_decompiler.procedure_links.link_procedure_records_to_code_ranges",
                "links": procedure_code_links_as_dict(
                    link_procedure_records_to_code_ranges(records, binary.data, ranges)
                ),
            }
        else:
            procedure_code_links["reason"] = "verified fixed segment table is absent"
    except (ValueError, OSError) as error:
        segments_data = None
        procedure_code_links["reason"] = str(error)
    functions = {
        "rule_id": function_decoder.RULE_ID,
        "rule_sha256": function_decoder.RULE_SHA256,
        "items": [],
    }
    try:
        functions["items"] = function_decoder.decode_functions(data)
    except Exception as error:
        # R-code is untrusted; decoder failure must not prevent structural inspection.
        functions.update(status="refused", reason=str(error))
    procedure_reconstruction = {
        "rule_id": function_decoder.RULE_ID,
        "rule_sha256": function_decoder.RULE_SHA256,
        "items": [],
    }
    try:
        procedure_reconstruction["items"] = function_decoder.decode_procedures(data)
    except Exception as error:
        procedure_reconstruction.update(status="refused", reason=str(error))
    report = {
        "result_class": "metadata",
        "claim": "Functional reconstruction only for the proven subset; all other content remains documentary or refused.",
        "corpus": (
            corpus_snapshot
            if corpus_snapshot is not None
            else inspect_corpus(corpus_root)
            if corpus_root is not None
            else None
        ),
        "r_code": str(r_code.resolve()),
        "r_code_metadata": inspect_r_code_bytes(data, binary.path),
        "r_code_detection": detect_r_code_bytes(data).as_dict(),
        "compiler_header_profile": classify_compiler_header(data),
        "procedures": procedures,
        "procedure_records": procedure_records,
        "procedure_code_links": procedure_code_links,
        "segments": segments_data,
        "functions": functions,
        "procedure_reconstruction": procedure_reconstruction,
    }
    decode_result = decode_assign_literals(data)
    if decode_result.program is not None:
        program = decode_result.program
        report["assign_family_decode"] = {
            "status": "decoded",
            "profile": program.profile,
            "statement_count": program.count,
            "assumptions": list(program.assumptions),
            "rule_hashes": dict(program.rule_hashes),
            "generated_source": generate_source(program),
            "variable_provenance": asdict(program.variable_provenance),
            "procedures": [
                {
                    "name": procedure.name,
                    "name_source": procedure.name_source,
                    "provenance": asdict(procedure.provenance),
                }
                for procedure in program.procedures
            ],
            "statements": [
                {
                    "variable": statement.variable,
                    "variable_number": statement.variable_number,
                    "literal": statement.literal,
                    "literal_provenance": asdict(statement.literal_provenance),
                    "target_provenance": asdict(statement.target_provenance),
                }
                for statement in program.statements
            ],
        }
    else:
        report["assign_family_decode"] = {
            "status": "unknown",
            "reason": decode_result.reason,
            "checks": {
                key: sorted(value) if isinstance(value, set) else value
                for key, value in decode_result.checks.items()
            },
        }
    reconstruction = build_documentary_reconstruction(report, line_ending=line_ending)
    report["reconstructed_abl"] = reconstruction.source
    report["reconstruction"] = reconstruction.metadata
    return report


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
