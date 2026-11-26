"""CP850-only output boundary for reconstructed ABL source."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import secrets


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
    temporary_path: Path | None = None
    descriptor: int | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(8):
            temporary_path = path.parent / f".{path.name}.{secrets.token_hex(8)}.tmp"
            try:
                descriptor = os.open(temporary_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600)
                break
            except FileExistsError:
                temporary_path = None
        else:
            raise FileExistsError(f"não foi possível reservar arquivo temporário em {path.parent}")
        with os.fdopen(descriptor, "wb") as temporary:
            descriptor = None
            temporary.write(data)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temporary_path, path)
        temporary_path = None
    except PermissionError as error:
        raise PermissionError(f"Sem permissão para gravar em {path.parent} — escolha outra pasta de saída") from error
    except OSError as error:
        raise OSError(f"Falha de I/O ao gravar {path} (temporário em {path.parent}): {error}") from error
    finally:
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError:
                pass
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass


def write_reconstructed_source(path: Path, text: str) -> None:
    """Write only verified CP850 bytes; never substitute unrepresentable text."""
    encoded = encode_cp850(text)
    if encoded.decode("cp850") != text:
        raise ValueError("CP850 round-trip validation failed")
    write_bytes_atomically(path, encoded)
