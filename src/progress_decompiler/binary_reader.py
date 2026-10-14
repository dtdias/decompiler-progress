"""Bounded read-only access to untrusted binary inputs."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


DEFAULT_MAX_BINARY_BYTES = 64 * 1024 * 1024


class BinaryBoundsError(ValueError):
    """Raised when an untrusted binary read falls outside admitted bounds."""


@dataclass(frozen=True)
class BoundedBinary:
    """One fully admitted binary with checked offset and length access."""

    path: Path
    data: bytes

    @property
    def size(self) -> int:
        return len(self.data)

    @classmethod
    def read(cls, path: Path, *, max_bytes: int = DEFAULT_MAX_BINARY_BYTES) -> "BoundedBinary":
        if max_bytes < 1:
            raise ValueError("max_bytes must be positive")
        resolved = path.expanduser().resolve()
        if not resolved.is_file():
            raise ValueError(f"binary input is not a regular file: {resolved}")
        size = resolved.stat().st_size
        if size > max_bytes:
            raise BinaryBoundsError(
                f"binary input exceeds limit: {size} bytes > {max_bytes} bytes"
            )
        return cls(path=resolved, data=resolved.read_bytes())

    def read_at(self, offset: int, length: int) -> bytes:
        if offset < 0 or length < 0:
            raise BinaryBoundsError("binary offset and length must be non-negative")
        end = offset + length
        if end > self.size:
            raise BinaryBoundsError(
                f"binary range outside input: [{offset}, {end}) exceeds {self.size}"
            )
        return self.data[offset:end]

    def prefix(self, length: int) -> bytes:
        if length < 0:
            raise BinaryBoundsError("binary prefix length must be non-negative")
        return self.data[:length]
