"""Read-only binary evidence extraction for Progress/OpenEdge R-code."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
import re

from .binary_reader import DEFAULT_MAX_BINARY_BYTES, BoundedBinary

PRINTABLE_ASCII = re.compile(rb"[\x20-\x7e]{4,}")
DEFAULT_HEXDUMP_BYTES = 256


@dataclass(frozen=True)
class StringEvidence:
    value: str
    offset: int


def extract_ascii_strings(data: bytes, minimum_length: int = 4, limit: int = 200) -> tuple[list[StringEvidence], bool]:
    """Extract byte-exact printable ASCII sequences without assigning a codepage."""
    if minimum_length < 1:
        raise ValueError("minimum_length must be positive")
    if limit < 1:
        raise ValueError("limit must be positive")
    expression = PRINTABLE_ASCII if minimum_length == 4 else re.compile(rb"[\x20-\x7e]{" + str(minimum_length).encode() + rb",}")
    matches = list(expression.finditer(data))
    evidence = [
        StringEvidence(value=match.group().decode("ascii"), offset=match.start())
        for match in matches[:limit]
    ]
    return evidence, len(matches) > limit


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
    string_limit: int = 200,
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
    string_limit: int = 200,
    *,
    max_file_bytes: int = DEFAULT_MAX_BINARY_BYTES,
) -> dict[str, object]:
    """Produce the same report from one already-admitted byte snapshot."""
    if header_bytes < 1:
        raise ValueError("header_bytes must be positive")
    strings, truncated = extract_ascii_strings(data, limit=string_limit)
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
        "text_encoding": "not_assumed",
        "reader": {
            "rule": "bounded_binary_reader_v1",
            "max_file_bytes": max_file_bytes,
        },
    }
