"""Documentary source output built only from observed R-code evidence."""

from __future__ import annotations

from dataclasses import dataclass
import re
from pathlib import Path

from .encoding import write_reconstructed_source


RECONSTRUCTION_SCHEMA = "progress-r-documentary-reconstruction-v1"
SAFE_PROCEDURE_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")


@dataclass(frozen=True)
class DocumentaryReconstruction:
    source: str
    metadata: dict[str, object]


def _comment_text(value: object) -> str:
    text = str(value)
    return text.replace("*/", "* /")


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


def build_documentary_reconstruction(report: dict[str, object]) -> DocumentaryReconstruction:
    """Create a readable `.p` document without inventing executable ABL logic."""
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
        lines.append(f"// {display}")
        lines.append("")
    if not text_evidence:
        lines.append("/* No displayable text candidate was identified. */")

    if warnings:
        lines.extend(["", "/* WARNINGS"])
        lines.extend(f" * {_cp850_metadata(warning)}" for warning in warnings)
        lines.append(" */")

    result = DocumentaryReconstruction(
        source="\n".join(lines) + "\n",
        metadata={
            "schema": RECONSTRUCTION_SCHEMA,
            "result_class": "partial-non-compilable",
            "source_encoding": "cp850",
            "claim": "Observed text and structural procedure metadata only; executable source logic is unknown.",
            "procedure_count": len(procedures),
            "text_evidence_count": len(text_evidence),
            "warnings": warnings,
        },
    )
    return result


def write_documentary_reconstruction(path: Path, report: dict[str, object]) -> DocumentaryReconstruction:
    """Write one documentary reconstruction using strict CP850 encoding."""
    reconstruction = build_documentary_reconstruction(report)
    write_reconstructed_source(path, reconstruction.source)
    return reconstruction
