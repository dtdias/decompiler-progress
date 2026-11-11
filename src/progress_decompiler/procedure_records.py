"""Strict structural parsing for NUL-delimited R-code PROC records."""

from __future__ import annotations

from binascii import hexlify
from dataclasses import asdict, dataclass
from pathlib import Path
import re


PROC_RECORD = re.compile(
    rb"(?:^|\x00)PROC\s+([A-Za-z][A-Za-z0-9_-]*)\s+([^,\x00]+),,([^\x00]*)(?=\x00)"
)
PARAMETER_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")


@dataclass(frozen=True)
class ProcedureParameterRecord:
    direction_code: str
    name: str
    type_code: str
    trailing_code: str
    raw: str
    offset: int


@dataclass(frozen=True)
class ProcedureRecord:
    name: str
    offset: int
    procedure_code: str
    raw: str
    parameters: tuple[ProcedureParameterRecord, ...]
    malformed_fields: tuple[str, ...]
    record_start: int | None = None
    record_end: int | None = None
    raw_hex: str | None = None
    rule: str = "proc_signature_record_v1"
    confidence: str = "structural"


def _parse_parameters(raw: bytes, base_offset: int) -> tuple[tuple[ProcedureParameterRecord, ...], tuple[str, ...]]:
    parameters: list[ProcedureParameterRecord] = []
    malformed: list[str] = []
    if not raw.strip():
        return tuple(parameters), tuple(malformed)
    cursor = 0
    for field in raw.split(b","):
        field_text = field.decode("ascii", errors="replace").strip()
        field_offset = base_offset + cursor
        cursor += len(field) + 1
        bits = field_text.split()
        if len(bits) != 4 or not PARAMETER_NAME.fullmatch(bits[1]):
            malformed.append(field_text)
            continue
        parameters.append(
            ProcedureParameterRecord(
                direction_code=bits[0],
                name=bits[1],
                type_code=bits[2],
                trailing_code=bits[3],
                raw=field_text,
                offset=field_offset,
            )
        )
    return tuple(parameters), tuple(malformed)


def parse_proc_records(data: bytes) -> list[ProcedureRecord]:
    """Parse observed PROC signature records without assigning code meanings."""
    records: list[ProcedureRecord] = []
    for match in PROC_RECORD.finditer(data):
        record_start = match.start()
        if data[record_start : record_start + 1] == b"\x00":
            record_start += 1
        record_end = match.end()
        name = match.group(1).decode("ascii")
        procedure_code = match.group(2).decode("ascii", errors="replace").strip()
        raw_tail = match.group(3)
        parameters, malformed = _parse_parameters(raw_tail, match.start(3))
        records.append(
            ProcedureRecord(
                name=name,
                offset=match.start(1),
                procedure_code=procedure_code,
                raw=data[record_start:record_end].decode("ascii", errors="replace"),
                parameters=parameters,
                malformed_fields=malformed,
                record_start=record_start,
                record_end=record_end,
                raw_hex=hexlify(data[record_start:record_end]).decode("ascii"),
            )
        )
    return records


def extract_proc_records(path: Path) -> list[ProcedureRecord]:
    return parse_proc_records(path.read_bytes())


def source_procedure_parameters(source: Path) -> dict[str, list[dict[str, str]]]:
    """Extract declarations only for source-oracle signature comparison."""
    text = source.read_bytes().decode("cp850", errors="replace")
    blocks = re.finditer(
        r"(?is)\bPROCEDURE\s+([A-Za-z][A-Za-z0-9_-]*)\s*:(.*?)\bEND\s+PROCEDURE\s*\.",
        text,
    )
    signatures: dict[str, list[dict[str, str]]] = {}
    declaration = re.compile(
        r"(?im)^\s*DEFINE\s+(INPUT-OUTPUT|INPUT|OUTPUT)\s+PARAMETER\s+"
        r"([^\s]+)\s+(?:AS|LIKE)\s+([^\s.]+)"
    )
    for block in blocks:
        name = block.group(1)
        signatures[name.casefold()] = [
            {"direction": item.group(1).upper(), "name": item.group(2), "type": item.group(3).upper()}
            for item in declaration.finditer(block.group(2))
        ]
    return signatures


def records_as_dict(records: list[ProcedureRecord]) -> list[dict[str, object]]:
    output: list[dict[str, object]] = []
    for record in records:
        item = asdict(record)
        item["parameters"] = [asdict(parameter) for parameter in record.parameters]
        output.append(item)
    return output
