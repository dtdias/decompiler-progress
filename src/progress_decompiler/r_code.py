"""Read-only binary evidence extraction for Progress/OpenEdge R-code."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
import re

from .binary_reader import DEFAULT_MAX_BINARY_BYTES, BoundedBinary

PRINTABLE_ASCII = re.compile(rb"[\x20-\x7e]{4,}")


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


def inspect_r_code(
    path: Path,
    header_bytes: int = 64,
    string_limit: int = 200,
    *,
    max_file_bytes: int = DEFAULT_MAX_BINARY_BYTES,
) -> dict[str, object]:
    """Produce bounded static evidence from untrusted R-code; never execute it."""
    if header_bytes < 1:
        raise ValueError("header_bytes must be positive")
    binary = BoundedBinary.read(path, max_bytes=max_file_bytes)
    data = binary.data
    strings, truncated = extract_ascii_strings(data, limit=string_limit)
    return {
        "path": str(binary.path),
        "size": len(data),
        "sha256": sha256(data).hexdigest(),
        "header_hex": data[:header_bytes].hex(),
        "ascii_strings": [asdict(item) for item in strings],
        "ascii_strings_truncated": truncated,
        "text_encoding": "not_assumed",
        "reader": {
            "rule": "bounded_binary_reader_v1",
            "max_file_bytes": max_file_bytes,
        },
    }
