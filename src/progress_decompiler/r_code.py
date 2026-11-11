"""Read-only binary evidence extraction for Progress/OpenEdge R-code."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
import re

from .binary_reader import DEFAULT_MAX_BINARY_BYTES, BoundedBinary

PRINTABLE_ASCII = re.compile(rb"[\x20-\x7e]{4,}")
DEFAULT_HEXDUMP_BYTES = 256
DEFAULT_TEXT_MINIMUM_LENGTH = 4


@dataclass(frozen=True)
class StringEvidence:
    value: str
    offset: int


@dataclass(frozen=True)
class TextEvidence:
    """One lossless text candidate with its original byte coordinates."""

    value: str
    offset: int
    end_offset: int
    encoding: str
    raw_hex: str
    confidence: str


def extract_ascii_strings(
    data: bytes,
    minimum_length: int = 4,
    limit: int | None = 200,
) -> tuple[list[StringEvidence], bool]:
    """Extract byte-exact printable ASCII sequences without assigning a codepage."""
    if minimum_length < 1:
        raise ValueError("minimum_length must be positive")
    if limit is not None and limit < 1:
        raise ValueError("limit must be positive")
    expression = PRINTABLE_ASCII if minimum_length == 4 else re.compile(rb"[\x20-\x7e]{" + str(minimum_length).encode() + rb",}")
    matches = list(expression.finditer(data))
    evidence = [
        StringEvidence(value=match.group().decode("ascii"), offset=match.start())
        for match in (matches if limit is None else matches[:limit])
    ]
    return evidence, limit is not None and len(matches) > limit


def _is_single_byte_text(byte: int) -> bool:
    return 0x20 <= byte <= 0x7E or 0x80 <= byte <= 0xFF


def _is_displayable_text(value: str) -> bool:
    return all(character == "\t" or character.isprintable() for character in value)


def _single_byte_text_evidence(data: bytes, minimum_length: int) -> list[TextEvidence]:
    evidence: list[TextEvidence] = []
    start = 0
    while start < len(data):
        while start < len(data) and not _is_single_byte_text(data[start]):
            start += 1
        end = start
        while end < len(data) and _is_single_byte_text(data[end]):
            end += 1
        raw = data[start:end]
        if len(raw) >= minimum_length:
            encoding = "cp850"
            value: str
            if all(byte < 0x80 for byte in raw):
                encoding = "ascii"
                value = raw.decode("ascii")
            else:
                try:
                    utf8_value = raw.decode("utf-8")
                except UnicodeDecodeError:
                    utf8_value = ""
                if utf8_value and _is_displayable_text(utf8_value):
                    encoding = "utf-8"
                    value = utf8_value
                else:
                    value = raw.decode("cp850")
            evidence.append(
                TextEvidence(
                    value=value,
                    offset=start,
                    end_offset=end,
                    encoding=encoding,
                    raw_hex=raw.hex(),
                    confidence=(
                        "observed"
                        if any(character.isalpha() or character.isdigit() for character in value)
                        else "possible"
                    ),
                )
            )
        start = max(end, start + 1)
    return evidence


def _utf16_text_evidence(data: bytes, minimum_length: int, *, byteorder: str) -> list[TextEvidence]:
    evidence: list[TextEvidence] = []
    index = 0
    while index + 1 < len(data):
        start = index
        characters: list[str] = []
        while index + 1 < len(data):
            unit_bytes = data[index : index + 2]
            unit = int.from_bytes(unit_bytes, byteorder=byteorder)
            if not (unit == 0x20 or 0x21 <= unit <= 0x7E):
                break
            characters.append(chr(unit))
            index += 2
        if len(characters) >= minimum_length:
            raw = data[start:index]
            evidence.append(
                TextEvidence(
                    value="".join(characters),
                    offset=start,
                    end_offset=index,
                    encoding=f"utf-16-{'le' if byteorder == 'little' else 'be'}",
                    raw_hex=raw.hex(),
                    confidence="observed",
                )
            )
        index = max(index + 2, start + 2)
    return evidence


def extract_text_evidence(
    data: bytes,
    minimum_length: int = DEFAULT_TEXT_MINIMUM_LENGTH,
    limit: int | None = None,
) -> tuple[list[TextEvidence], bool]:
    """Extract displayable text candidates without discarding source bytes."""
    if minimum_length < 1:
        raise ValueError("minimum_length must be positive")
    if limit is not None and limit < 1:
        raise ValueError("limit must be positive")
    candidates = _single_byte_text_evidence(data, minimum_length)
    candidates.extend(_utf16_text_evidence(data, minimum_length, byteorder="little"))
    candidates.extend(_utf16_text_evidence(data, minimum_length, byteorder="big"))
    candidates.sort(key=lambda item: (item.offset, item.end_offset, item.encoding))
    deduplicated: list[TextEvidence] = []
    seen: set[tuple[int, int, str, str]] = set()
    for item in candidates:
        key = (item.offset, item.end_offset, item.encoding, item.value)
        if key not in seen:
            seen.add(key)
            deduplicated.append(item)
    truncated = limit is not None and len(deduplicated) > limit
    return (deduplicated if limit is None else deduplicated[:limit]), truncated


def format_hex_dump(data: bytes, *, limit: int = DEFAULT_HEXDUMP_BYTES, bytes_per_line: int = 16) -> str:
    """Render bounded byte evidence without assigning binary semantics."""
    if limit < 1:
        raise ValueError("limit must be positive")
    if bytes_per_line < 1:
        raise ValueError("bytes_per_line must be positive")
    preview = data[:limit]
    width = bytes_per_line * 3 - 1
    lines = []
    for offset in range(0, len(preview), bytes_per_line):
        chunk = preview[offset : offset + bytes_per_line]
        hexadecimal = " ".join(f"{byte:02x}" for byte in chunk)
        ascii_text = "".join(chr(byte) if 0x20 <= byte <= 0x7E else "." for byte in chunk)
        lines.append(f"{offset:08x}  {hexadecimal:<{width}}  |{ascii_text}|")
    return "\n".join(lines)


def inspect_r_code(
    path: Path,
    header_bytes: int = 64,
    string_limit: int | None = None,
    *,
    max_file_bytes: int = DEFAULT_MAX_BINARY_BYTES,
) -> dict[str, object]:
    """Produce bounded static evidence from untrusted R-code; never execute it."""
    binary = BoundedBinary.read(path, max_bytes=max_file_bytes)
    return inspect_r_code_bytes(
        binary.data,
        binary.path,
        header_bytes=header_bytes,
        string_limit=string_limit,
        max_file_bytes=max_file_bytes,
    )


def inspect_r_code_bytes(
    data: bytes,
    path: Path,
    header_bytes: int = 64,
    string_limit: int | None = None,
    *,
    max_file_bytes: int = DEFAULT_MAX_BINARY_BYTES,
) -> dict[str, object]:
    """Produce the same report from one already-admitted byte snapshot."""
    if header_bytes < 1:
        raise ValueError("header_bytes must be positive")
    strings, truncated = extract_ascii_strings(data, limit=string_limit)
    text_evidence, text_truncated = extract_text_evidence(data, limit=string_limit)
    preview_size = min(len(data), DEFAULT_HEXDUMP_BYTES)
    return {
        "path": str(path.resolve()),
        "size": len(data),
        "sha256": sha256(data).hexdigest(),
        "header_hex": data[:header_bytes].hex(),
        "hex_preview": {
            "offset": 0,
            "byte_count": preview_size,
            "truncated": len(data) > preview_size,
            "text": format_hex_dump(data),
        },
        "ascii_strings": [asdict(item) for item in strings],
        "ascii_strings_truncated": truncated,
        "text_evidence": [asdict(item) for item in text_evidence],
        "text_evidence_truncated": text_truncated,
        "text_extraction": {
            "rule": "displayable_text_runs_v1",
            "minimum_length": DEFAULT_TEXT_MINIMUM_LENGTH,
            "limit": string_limit,
            "claim": "Text candidates only; binary meaning and source order are unknown.",
        },
        "text_encoding": "not_assumed",
        "reader": {
            "rule": "bounded_binary_reader_v1",
            "max_file_bytes": max_file_bytes,
        },
    }
