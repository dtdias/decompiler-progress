"""CP850-only output boundary for reconstructed ABL source."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import tempfile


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


def write_bytes_atomically(path: Path, data: bytes) -> None:
    """Write destination by replacement; avoid following raced links."""
    assert_safe_output_file(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(data)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temporary_path, path)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def write_reconstructed_source(path: Path, text: str) -> None:
    """Write only verified CP850 bytes; never substitute unrepresentable text."""
    encoded = encode_cp850(text)
    if encoded.decode("cp850") != text:
        raise ValueError("CP850 round-trip validation failed")
    write_bytes_atomically(path, encoded)
