"""Documentary source output built only from observed R-code evidence."""

from __future__ import annotations

from dataclasses import dataclass
import re
from pathlib import Path

from .config import DEFAULT_OUTPUT_ENCODING
from .encoding import write_reconstructed_source


RECONSTRUCTION_SCHEMA = "progress-r-documentary-reconstruction-v1"
SAFE_PROCEDURE_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
LINE_ENDINGS = {"crlf": "\r\n", "lf": "\n"}
DEFAULT_LINE_ENDING = "crlf"

SOURCE_HINT_UNKNOWN = "unknown"
SOURCE_HINT_W_REFERENCED = "w-referenced"
W_FILE_REFERENCE_RULE = "text_evidence_w_extension_token_v1"
W_FILE_TOKEN = re.compile(r"(?<![\w.])[\w./\\-]*[A-Za-z0-9_-]\.[wW](?![\w])")


@dataclass(frozen=True)
class DocumentaryReconstruction:
    source: str
    metadata: dict[str, object]


def _comment_text(value: object) -> str:
    text = str(value)
    return text.replace("/*", "/ *").replace("*/", "* /")


def _cp850_metadata(value: object) -> str:
    text = _comment_text(value)
    try:
        text.encode("cp850", errors="strict")
        return text
    except UnicodeEncodeError:
        return text.encode("unicode_escape").decode("ascii")


def _cp850_display(value: str, raw_hex: str, warnings: list[str], offset: int) -> str:
    try:
        value.encode("cp850", errors="strict")
        return value
    except UnicodeEncodeError:
        escaped = value.encode("unicode_escape").decode("ascii")
        warnings.append(
            f"text at offset {offset} uses characters outside CP850; display escaped; raw_hex preserved: {raw_hex}"
        )
        return escaped


def _detect_source_hint(
    text_evidence: list[dict[str, object]],
) -> tuple[str, list[dict[str, object]]]:
    """Flag a `.w` filename token found inside the R-code's own text evidence.

    The on-disk `.r` filename never decides this; only bytes from `data` do.
    """
    evidence: list[dict[str, object]] = []
    for item in text_evidence:
        if not isinstance(item, dict):
            continue
        value = item.get("value")
        offset = item.get("offset")
        end_offset = item.get("end_offset")
        if not isinstance(value, str) or not isinstance(offset, int) or not isinstance(end_offset, int):
            continue
        if not value:
            continue
        bytes_per_character = (end_offset - offset) / len(value)
        for match in W_FILE_TOKEN.finditer(value):
            evidence.append(
                {
                    "offset": offset + int(match.start() * bytes_per_character),
                    "value": match.group(),
                    "rule": W_FILE_REFERENCE_RULE,
                    "confidence": "inferred",
                }
            )
    hint = SOURCE_HINT_W_REFERENCED if evidence else SOURCE_HINT_UNKNOWN
    return hint, evidence


def _build_family_validated_reconstruction(
    report: dict[str, object],
    decode: dict[str, object],
    *,
    separator: str,
    normalized_line_ending: str,
) -> DocumentaryReconstruction:
    """Render the decoded ASSIGN-literal family program; no documentary scaffolding."""
    metadata = report.get("r_code_metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    path = report.get("r_code", "unknown")
    sha256 = metadata.get("sha256", "unknown")
    size = metadata.get("size", "unknown")
    profile = decode.get("profile", "unknown")
    statement_count = decode.get("statement_count", 0)
    assumptions_raw = decode.get("assumptions")
    assumptions = [str(item) for item in assumptions_raw] if isinstance(assumptions_raw, list) else []
    rule_hashes = decode.get("rule_hashes")
    rule_hashes = rule_hashes if isinstance(rule_hashes, dict) else {}
    generated_source = str(decode.get("generated_source", ""))

    lines = [
        "/* =====================================================================",
        " * PROGRESS R-CODE FAMILY-VALIDATED RECONSTRUCTION",
        f" * Input: {_cp850_metadata(path)}",
        f" * SHA-256: {_cp850_metadata(sha256)}",
        f" * Size: {_cp850_metadata(size)} bytes",
        " * Output encoding: CP850",
        " * Result: FAMILY-VALIDATED",
        f" * Family: ASSIGN variable = non-negative integer literal (profile={_cp850_metadata(profile)})",
        f" * Statement count: {_cp850_metadata(statement_count)}",
        " *",
        " * Decoder and generator recompiled byte-identical on a fresh holdout of this",
        " * sample family only. For this file, see reconstruction.compilation in the",
        " * JSON report when compilation validation was requested.",
        " * Assumptions (template, not read from these bytes):",
    ]
    lines.extend(f" * - {_cp850_metadata(assumption)}" for assumption in assumptions)
    lines.extend(
        [
            " * ===================================================================== */",
            "",
        ]
    )
    body_lines = generated_source.replace("\r\n", "\n").split("\n")
    if body_lines and body_lines[-1] == "":
        body_lines.pop()
    lines.extend(body_lines)

    return DocumentaryReconstruction(
        source=separator.join(lines) + separator,
        metadata={
            "schema": RECONSTRUCTION_SCHEMA,
            "result_class": "family-validated",
            "source_encoding": "cp850",
            "output_encoding": DEFAULT_OUTPUT_ENCODING,
            "line_ending": normalized_line_ending,
            "claim": (
                "ASSIGN variable = literal family only: decoder and generator recompiled "
                "byte-identical on a fresh holdout of this sample family. For this file, "
                "see reconstruction.compilation in the JSON report when compilation "
                "validation was requested. Not a general decompiler."
            ),
            "profile": profile,
            "statement_count": statement_count,
            "functions_decoded": 0,
            "assumptions": assumptions,
            "rule_hashes": rule_hashes,
            "functional_reconstruction": {"status": "accepted"},
            "provenance": {
                "variable_provenance": decode.get("variable_provenance"),
                "procedures": decode.get("procedures"),
                "statements": decode.get("statements"),
            },
        },
    )


BEHAVIOUR_EVIDENCE_NONE = "none-for-rule"
BEHAVIOUR_EVIDENCE_NOTE = ("validacao apenas de compilacao; comportamento desta construcao nao foi comparado com o original")


def _type_provenance_comments(item: dict) -> list[str]:
    """ASCII comments emitted in the .p next to a procedure that uses type-provenance codes (v11)."""
    provenance = item.get("type_provenance")
    if not isinstance(provenance, list) or not provenance:
        return []
    out: list[str] = []
    for entry in provenance:
        if isinstance(entry, dict) and entry.get("status") == "equivalent":
            alternatives = ", ".join(str(alt) for alt in entry.get("alternatives", []))
            out.append(f"/* TYPE provenance: {entry.get('rendered')} equivalente a {alternatives} "
                       f"(indistinguiveis no R-code); palavra-chave original nao recuperavel. */")
    out.append(f"/* BEHAVIOUR: {BEHAVIOUR_EVIDENCE_NOTE}. */")
    return out


def _procedure_type_provenance_report(decoded_procedures: list[dict]) -> list[dict]:
    """Report entries for decoded procedures whose rule uses type-provenance codes; others are absent."""
    out = []
    for item in decoded_procedures:
        provenance = item.get("type_provenance")
        if not isinstance(provenance, list) or not provenance:
            continue
        out.append({
            "name": item.get("name"),
            "block_offset": item.get("block_offset"),
            "type_provenance": provenance,
            "behaviour_evidence": BEHAVIOUR_EVIDENCE_NONE,
            "note": BEHAVIOUR_EVIDENCE_NOTE,
        })
    return out


def build_documentary_reconstruction(
    report: dict[str, object], *, line_ending: str = DEFAULT_LINE_ENDING
) -> DocumentaryReconstruction:
    """Create a `.p` document from observed metadata and decoded functions."""
    normalized_line_ending = line_ending.casefold()
    separator = LINE_ENDINGS.get(normalized_line_ending)
    if separator is None:
        raise ValueError("line_ending must be crlf or lf")
    assign_decode = report.get("assign_family_decode")
    assign_decode = assign_decode if isinstance(assign_decode, dict) else None
    if assign_decode is not None and assign_decode.get("status") == "decoded":
        return _build_family_validated_reconstruction(
            report, assign_decode, separator=separator, normalized_line_ending=normalized_line_ending
        )
    refusal_reason = (
        str(assign_decode.get("reason", ""))
        if assign_decode is not None and assign_decode.get("status") == "unknown"
        else None
    )
    metadata = report.get("r_code_metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    warnings: list[str] = []
    path = report.get("r_code", "unknown")
    sha256 = metadata.get("sha256", "unknown")
    size = metadata.get("size", "unknown")
    procedures = report.get("procedures")
    procedures = procedures if isinstance(procedures, list) else []
    text_evidence = metadata.get("text_evidence")
    text_evidence = text_evidence if isinstance(text_evidence, list) else []
    functions = report.get("functions")
    functions = functions if isinstance(functions, dict) else {}
    function_items = functions.get("items")
    function_items = function_items if isinstance(function_items, list) else []
    decoded_functions = [item for item in function_items if isinstance(item, dict) and item.get("status") == "decoded"]
    decoded_functions.sort(key=lambda item: item["block_offset"])
    proc_decode = report.get("procedure_reconstruction")
    proc_decode = proc_decode if isinstance(proc_decode, dict) else {}
    proc_items = proc_decode.get("items")
    proc_items = proc_items if isinstance(proc_items, list) else []
    decoded_procedures = [item for item in proc_items if isinstance(item, dict) and item.get("status") == "decoded"]
    decoded_procedures.sort(key=lambda item: item["block_offset"])
    missing_run_dependencies = {
        item["name"]: sorted(set(item.get("missing_dependencies", [])), key=str.casefold)
        for item in decoded_procedures
        if isinstance(item.get("missing_dependencies"), list) and item["missing_dependencies"]
    }
    for item in function_items:
        if isinstance(item, dict) and item.get("status") == "refused":
            warnings.append(f"Function {item.get('name', '?')} refused: {item.get('reason', 'unknown')}")
    for item in proc_items:
        if isinstance(item, dict) and item.get("status") == "refused":
            warnings.append(f"Procedure {item.get('name', '?')} refused: {item.get('reason', 'unknown')}")
    for name, dependencies in sorted(missing_run_dependencies.items(), key=lambda pair: pair[0].casefold()):
        warnings.append(f"Procedure {name} has missing RUN dependencies: {', '.join(dependencies)}")

    lines = [
        "/* =====================================================================",
        " * PROGRESS R-CODE DOCUMENTARY RECONSTRUCTION",
        f" * Input: {_cp850_metadata(path)}",
        f" * SHA-256: {_cp850_metadata(sha256)}",
        f" * Size: {_cp850_metadata(size)} bytes",
        " * Output encoding: CP850",
        " * Result: PARTIAL NON-COMPILABLE",
        " *",
        " * This document contains observed procedure metadata and text candidates.",
        " * It is a reading aid, not verified source-code or functional decompilation.",
        " * Unknown instruction bodies are never fabricated.",
        " * ===================================================================== */",
        "",
    ]

    if decoded_functions or decoded_procedures:
        lines[9] = " * Reconstructed functions/procedures below are partial, unvalidated ABL; other content is documentary."
        lines[10] = " * Unknown instruction bodies are never fabricated."
        lines.extend([
            f"/* {'FUNCTIONS' if decoded_functions else 'PROCEDURES'} RECONSTRUCTED BY "
            f"{_cp850_metadata(functions.get('rule_id') if decoded_functions else proc_decode.get('rule_id', '?'))} "
            f"(rule sha256 {_cp850_metadata(functions.get('rule_sha256') if decoded_functions else proc_decode.get('rule_sha256', '?'))}). "
            "Reconstructed code below was decoded only from the .r; the rest of this file is documentary. */"
        ])
        # OpenEdge resolves forward calls through declarations. Emit only the
        # decoded signatures, before any bodies; do not infer prototypes for
        # refused functions or other symbols.
        for item in decoded_functions:
            abl = item["abl"]
            header = abl.splitlines()[0] if isinstance(abl, str) and abl.splitlines() else ""
            if header.startswith("FUNCTION ") and header.endswith(":"):
                lines.append(header[:-1] + " FORWARD.")
        lines.append("")
        for item in decoded_functions:
            abl = item["abl"]
            abl.encode("cp850", errors="strict")
            lines.extend(abl.replace("\r\n", "\n").split("\n"))
        lines.append("")

    if decoded_procedures:
        lines.append(
            f"/* PROCEDURES RECONSTRUCTED BY {_cp850_metadata(proc_decode.get('rule_id', '?'))} "
            f"(rule sha256 {_cp850_metadata(proc_decode.get('rule_sha256', '?'))}); source offsets are absolute procedure code bases. */"
        )
        for item in decoded_procedures:
            abl = item["abl"]
            abl.encode("cp850", errors="strict")
            lines.append(f"/* PROCEDURE provenance: offset={item['block_offset']} rule={_cp850_metadata(proc_decode.get('rule_id', '?'))} sha256={_cp850_metadata(proc_decode.get('rule_sha256', '?'))}. */")
            lines.extend(_type_provenance_comments(item))
            lines.extend(abl.replace("\r\n", "\n").split("\n"))
            lines.append("")

    if procedures:
        lines.extend(
            [
                "/* OBSERVED PROCEDURE MARKERS",
                " * Names and offsets come from structural NUL+PROC records.",
                " * Bodies remain unknown.",
                " */",
                "",
            ]
        )
        for procedure in procedures:
            if not isinstance(procedure, dict):
                continue
            name = procedure.get("name")
            safe_name = str(name) if isinstance(name, str) and SAFE_PROCEDURE_NAME.fullmatch(name) else "UNKNOWN_PROCEDURE"
            if decoded_functions or decoded_procedures:
                if any(item.get("name") == safe_name for item in decoded_procedures):
                    continue
                lines.append(
                    f"/* PROCEDURE {safe_name}: offset={_cp850_metadata(procedure.get('offset', '?'))} "
                    f"rule={_cp850_metadata(procedure.get('rule', '?'))} "
                    f"confidence={_cp850_metadata(procedure.get('confidence', '?'))}; BODY NOT RECOVERED. */"
                )
                continue
            lines.extend(
                [
                    f"PROCEDURE {safe_name}:",
                    (
                        f"    /* offset={procedure.get('offset', '?')} "
                        f"rule={_cp850_metadata(procedure.get('rule', '?'))} "
                        f"confidence={_cp850_metadata(procedure.get('confidence', '?'))} */"
                    ),
                    "    /* BODY NOT RECOVERED: instruction mapping is unavailable. */",
                    "END PROCEDURE.",
                    "",
                ]
            )
    else:
        lines.extend(
            [
                "/* No structural procedure marker was identified. */",
                "",
            ]
        )

    lines.extend(
        [
            "/* OBSERVED TEXT CANDIDATES",
            " * Each entry preserves source offset, byte interval, encoding and raw bytes.",
            " * The displayed value is not proof of execution order or source role.",
            " */",
            "",
        ]
    )
    for item in text_evidence:
        if not isinstance(item, dict):
            continue
        value = item.get("value")
        raw_hex = item.get("raw_hex")
        offset = item.get("offset")
        if not isinstance(value, str) or not isinstance(raw_hex, str) or not isinstance(offset, int):
            continue
        display = _cp850_display(value, raw_hex, warnings, offset)
        lines.append(
            (
                f"/* offset={offset} end_offset={item.get('end_offset', '?')} "
                f"encoding={_cp850_metadata(item.get('encoding', 'unknown'))} "
                f"confidence={_cp850_metadata(item.get('confidence', 'unknown'))} "
                f"raw_hex={raw_hex} */"
            )
        )
        if decoded_functions or decoded_procedures:
            lines.append(f"/* {_comment_text(display)} */")
        else:
            lines.append(f"// {display}")
        lines.append("")
    if not text_evidence:
        lines.append("/* No displayable text candidate was identified. */")

    source_hint, source_hint_evidence = _detect_source_hint(text_evidence)
    if source_hint == SOURCE_HINT_W_REFERENCED:
        warnings.append(
            "source_hint w-referenced: a .w filename token was observed inside the "
            "R-code's own text evidence; this is a reference to .w, not proof of "
            "source origin; visual artifacts and interface metadata are not "
            "recovered by this document and may require separate reconstruction."
        )

    if refusal_reason is not None:
        warnings.append(f"ASSIGN-literal family reconstruction refused: {refusal_reason}")

    if warnings:
        lines.extend(["", "/* WARNINGS"])
        lines.extend(f" * {_cp850_metadata(warning)}" for warning in warnings)
        lines.append(" */")

    functional_reconstruction = (
        {"status": "refused", "reason": refusal_reason}
        if refusal_reason is not None
        else {"status": "not-attempted"}
    )
    result = DocumentaryReconstruction(
        source=separator.join(lines) + separator,
        metadata={
            "schema": RECONSTRUCTION_SCHEMA,
            "result_class": "partial-non-compilable",
            "source_encoding": "cp850",
            "output_encoding": DEFAULT_OUTPUT_ENCODING,
            "line_ending": normalized_line_ending,
            "claim": (
                "Functional reconstruction only for the proven subset; remaining program logic is not recovered."
                if decoded_functions or decoded_procedures else
                "Observed text and structural procedure metadata only; executable source logic is unknown."
            ),
            "functions_decoded": len(decoded_functions),
            "procedures_decoded": len(decoded_procedures),
            "procedure_dependencies_missing": missing_run_dependencies,
            "procedure_type_provenance": _procedure_type_provenance_report(decoded_procedures),
            "procedure_count": len(procedures),
            "text_evidence_count": len(text_evidence),
            "source_hint": source_hint,
            "source_hint_evidence": source_hint_evidence,
            "warnings": warnings,
            "functional_reconstruction": functional_reconstruction,
        },
    )
    return result


def write_documentary_reconstruction(
    path: Path, report: dict[str, object], *, line_ending: str = DEFAULT_LINE_ENDING
) -> DocumentaryReconstruction:
    """Write one documentary reconstruction using strict CP850 encoding."""
    reconstruction = build_documentary_reconstruction(report, line_ending=line_ending)
    write_reconstructed_source(path, reconstruction.source)
    return reconstruction
