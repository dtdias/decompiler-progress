"""Companion `<name>.textos.txt` for R-code text candidates (human reading aid, CP850).

Every candidate stays in `r_code_metadata.text_evidence` of the JSON report with its
offset, end_offset, encoding, confidence and raw_hex. This file is a heuristic view:
groups are assigned by the rules below and are not proof of source role or order.
Names glued together in the R-code are never split, because splitting would guess.
"""

from __future__ import annotations

import copy
from hashlib import sha256
import re
from pathlib import Path

from .encoding import encode_cp850, write_reconstructed_source

TEXT_FILE_SUFFIX = ".textos.txt"
TEXT_FILE_SCHEMA = "progress-r-text-candidates-v1"
SHORT_MAX_LENGTH = 5

_PATH_FILE = re.compile(r"[\w.-]+\.(?:w|p|r|i|cls|df|ini|txt|log|dll|exe|bmp|ico|xml|csv|pdf)", re.IGNORECASE)
_DRIVE_PATH = re.compile(r"[A-Za-z]:[\\/]")
_UNC_PATH = re.compile(r"^\\\\[\w.-]+\\")
_PATH_SEGMENT = re.compile(r"[\\/][\w.-]+\.\w+")
_NAME_LIST = re.compile(r"[A-Za-z0-9_-]+")

GROUPS: tuple[tuple[str, str], ...] = (
    ("spaced", "Textos com espaços (rótulos, mensagens)"),
    ("names", "Listas de nomes (campos/tabelas, colados no R-code)"),
    ("path", "Caminhos e nomes de arquivo"),
    ("short", "Fragmentos curtos (até 5 caracteres)"),
    ("other", "Outros (sequências não classificadas)"),
)


def valid_text_candidates(report: dict[str, object]) -> list[dict[str, object]]:
    """Candidates with the fields needed to display them; same filter as the `.p` pointer count."""
    metadata = report.get("r_code_metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    evidence = metadata.get("text_evidence")
    evidence = evidence if isinstance(evidence, list) else []
    valid: list[dict[str, object]] = []
    for item in evidence:
        if not isinstance(item, dict):
            continue
        if isinstance(item.get("value"), str) and isinstance(item.get("raw_hex"), str) and isinstance(item.get("offset"), int):
            valid.append(item)
    return valid


def classify(value: str) -> str:
    """Heuristic group. Order: path, short fragment, text with spaces, name list, other."""
    if _DRIVE_PATH.search(value) or _UNC_PATH.search(value) or _PATH_SEGMENT.search(value) or _PATH_FILE.fullmatch(value):
        return "path"
    if len(value) <= SHORT_MAX_LENGTH:
        return "short"
    if " " in value:
        return "spaced"
    if _NAME_LIST.fullmatch(value):
        return "names"
    return "other"


def cp850_display(value: str, raw_hex: str, offset: int, warnings: list[str]) -> tuple[str, bool]:
    """Return (display, escaped). Characters outside CP850 are escaped and reported, never replaced silently."""
    try:
        value.encode("cp850", errors="strict")
        return value, False
    except UnicodeEncodeError:
        warnings.append(
            f"text at offset {offset} uses characters outside CP850; display escaped; raw_hex preserved: {raw_hex}"
        )
        return value.encode("unicode_escape").decode("ascii"), True


def _safe_header(value: object) -> str:
    text = str(value).replace("\r", " ").replace("\n", " ")
    try:
        text.encode("cp850", errors="strict")
        return text
    except UnicodeEncodeError:
        return text.encode("unicode_escape").decode("ascii")


def build_text_candidates_document(report: dict[str, object], *, line_ending: str) -> tuple[str, dict[str, object]]:
    """Return (CP850 text, summary). Raises ValueError for an unknown line ending."""
    separator = {"crlf": "\r\n", "lf": "\n"}.get(line_ending.casefold())
    if separator is None:
        raise ValueError("line_ending must be crlf or lf")
    metadata = report.get("r_code_metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    valid = valid_text_candidates(report)
    warnings: list[str] = []
    grouped: dict[str, list[dict[str, object]]] = {key: [] for key, _ in GROUPS}
    for item in valid:
        grouped[classify(str(item["value"]))].append(item)

    width = max((len(str(item["offset"])) for item in valid), default=1)
    lines = [
        "PROGRESS R-CODE - TEXTOS EXTRAIDOS (CP850)",
        f"Origem: {_safe_header(report.get('r_code', 'unknown'))}",
        f"SHA-256 do .r: {_safe_header(metadata.get('sha256', 'unknown'))}",
        f"Total: {len(valid)} textos",
        "AVISO: textos extraidos dos bytes do R-code. NAO sao codigo ABL.",
        "A ordem (offset crescente dentro de cada grupo) nao indica fluxo de execucao nem papel no programa.",
        "Classificacao HEURISTICA, por regras fixas (ver modulo text_candidates); nomes colados no R-code nao sao separados.",
        "Proveniencia completa (end_offset, encoding, confidence, raw_hex): relatorio JSON, r_code_metadata.text_evidence.",
        "Formato: offset  texto. Escapes tipo \\uXXXX = caractere fora de CP850 (raw_hex indicado na linha).",
        "",
    ]
    escaped_count = 0
    for key, title in GROUPS:
        entries = grouped[key]
        lines.append(f"== {title} ({len(entries)})")
        if not entries:
            lines.append("(nenhum)")
        for item in entries:
            display, escaped = cp850_display(str(item["value"]), str(item["raw_hex"]), int(item["offset"]), warnings)
            suffix = f"  [raw_hex={item['raw_hex']}]" if escaped else ""
            escaped_count += 1 if escaped else 0
            lines.append(f"{int(item['offset']):>{width}}  {display}{suffix}")
        lines.append("")
    text = separator.join(lines) + separator
    summary = {
        "schema": TEXT_FILE_SCHEMA,
        "count": len(valid),
        "groups": {key: len(grouped[key]) for key, _ in GROUPS},
        "escaped_count": escaped_count,
        "classification": "heuristic",
        "encoding": "cp850",
        "warnings": warnings,
    }
    return text, summary


def write_text_candidates(path: Path, report: dict[str, object], *, line_ending: str) -> dict[str, object]:
    """Write the companion file with strict CP850 and return its provenance record."""
    text, summary = build_text_candidates_document(report, line_ending=line_ending)
    encoded = encode_cp850(text)
    write_reconstructed_source(path, text)
    return {
        "path": str(path),
        "sha256": sha256(encoded).hexdigest(),
        "count": summary["count"],
        "groups": summary["groups"],
        "escaped_count": summary["escaped_count"],
        "warnings": summary["warnings"],
        "encoding": "cp850",
        "classification": "heuristic",
    }


def record_text_candidates(report: dict[str, object], record: dict[str, object]) -> dict[str, object]:
    """Return a copy of `report` that points `reconstruction` at the companion file.

    The JSON stores the file name only (relative to the report's folder), so the same
    inspection written into another folder produces an identical report.
    """
    new_report = copy.deepcopy(report)
    reconstruction = new_report.get("reconstruction")
    if not isinstance(reconstruction, dict):
        raise ValueError("report has no reconstruction metadata")
    reconstruction["text_candidates_path"] = Path(str(record["path"])).name
    reconstruction["text_candidates_sha256"] = record["sha256"]
    reconstruction["text_candidates_count"] = record["count"]
    reconstruction["text_candidates_groups"] = record["groups"]
    reconstruction["text_candidates_escaped_count"] = record["escaped_count"]
    warnings = reconstruction.get("warnings")
    if isinstance(warnings, list):
        warnings.extend(str(item) for item in record["warnings"])
    return new_report
