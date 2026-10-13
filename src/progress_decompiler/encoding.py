"""CP850-only output boundary for reconstructed ABL source."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Cp850EncodingError(ValueError):
    character: str
    position: int

    def __str__(self) -> str:
        return f"Character {self.character!r} at position {self.position} is not representable in CP850"


def assert_safe_output_file(path: Path) -> None:
    """Reject symlink and multiply-linked destinations before writing."""
    if path.is_symlink():
        raise ValueError(f"output file must not be a symlink: {path}")
    if path.exists() and path.is_file() and path.stat().st_nlink > 1:
        raise ValueError(f"output file must not be hard-linked: {path}")


def encode_cp850(text: str) -> bytes:
    try:
        return text.encode("cp850", errors="strict")
    except UnicodeEncodeError as error:
        raise Cp850EncodingError(text[error.start], error.start) from error


def write_reconstructed_source(path: Path, text: str) -> None:
    """Write only verified CP850 bytes; never substitute unrepresentable text."""
    encoded = encode_cp850(text)
    if encoded.decode("cp850") != text:
        raise ValueError("CP850 round-trip validation failed")
    assert_safe_output_file(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encoded)
