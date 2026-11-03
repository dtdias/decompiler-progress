"""Bounded, read-only binary differential evidence for R-code samples."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
from hashlib import sha256
from pathlib import Path

from .procedure_records import ProcedureRecord, extract_proc_records


DEFAULT_MAX_BYTES = 4 * 1024 * 1024
DEFAULT_MAX_HUNKS = 200
DEFAULT_CONTEXT_BYTES = 16
LARGE_DIFF_THRESHOLD = 64 * 1024
LARGE_DIFF_BLOCK_BYTES = 32


@dataclass(frozen=True)
class BinaryHunk:
    operation: str
    left_offset: int
    right_offset: int
    removed_size: int
    added_size: int
    removed_hex: str
    added_hex: str
    left_context_hex: str
    right_context_hex: str
    left_proc_names: tuple[str, ...]
    right_proc_names: tuple[str, ...]


def _validate_limits(max_bytes: int, max_hunks: int, context_bytes: int) -> None:
    if max_bytes < 1:
        raise ValueError("max_bytes must be positive")
    if max_hunks < 1:
        raise ValueError("max_hunks must be positive")
    if context_bytes < 0:
        raise ValueError("context_bytes cannot be negative")


def _read_bounded(path: Path, max_bytes: int) -> bytes:
    size = path.stat().st_size
    if size > max_bytes:
        raise ValueError(f"{path} exceeds max_bytes ({size} > {max_bytes})")
    return path.read_bytes()


def _record_span(record: ProcedureRecord) -> tuple[int, int] | None:
    if record.record_start is None or record.record_end is None:
        return None
    if record.record_start < 0 or record.record_start >= record.record_end:
        return None
    return record.record_start, record.record_end


def _overlapping_names(records: list[ProcedureRecord], start: int, end: int) -> tuple[str, ...]:
    return tuple(
        record.name
        for record in records
        if (
            (span := _record_span(record)) is not None
            and start < span[1]
            and end > span[0]
        )
    )


def _context(data: bytes, offset: int, context_bytes: int) -> str:
    return data[max(0, offset - context_bytes) : offset + context_bytes].hex()


def _comparison_units(data: bytes, block_size: int) -> list[bytes]:
    return [data[index : index + block_size] for index in range(0, len(data), block_size)]


def diff_r_code(
    left: Path,
    right: Path,
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
    max_hunks: int = DEFAULT_MAX_HUNKS,
    context_bytes: int = DEFAULT_CONTEXT_BYTES,
) -> dict[str, object]:
    """Compare bytes only; output never claims that a hunk is an opcode."""
    _validate_limits(max_bytes, max_hunks, context_bytes)
    left_data = _read_bounded(left, max_bytes)
    right_data = _read_bounded(right, max_bytes)
    left_records = extract_proc_records(left)
    right_records = extract_proc_records(right)
    block_size = 1 if max(len(left_data), len(right_data)) <= LARGE_DIFF_THRESHOLD else LARGE_DIFF_BLOCK_BYTES
    left_units = _comparison_units(left_data, block_size)
    right_units = _comparison_units(right_data, block_size)
    left_block_size = right_block_size = block_size
    matcher = SequenceMatcher(None, left_units, right_units, autojunk=False)
    hunks: list[BinaryHunk] = []
    truncated = False
    for tag, left_start, left_end, right_start, right_end in matcher.get_opcodes():
        if tag == "equal":
            continue
        if len(hunks) >= max_hunks:
            truncated = True
            break
        hunks.append(
            BinaryHunk(
                operation=tag,
                left_offset=left_start * left_block_size,
                right_offset=right_start * right_block_size,
                removed_size=sum(len(unit) for unit in left_units[left_start:left_end]),
                added_size=sum(len(unit) for unit in right_units[right_start:right_end]),
                removed_hex=b"".join(left_units[left_start:left_end]).hex(),
                added_hex=b"".join(right_units[right_start:right_end]).hex(),
                left_context_hex=_context(left_data, left_start * left_block_size, context_bytes),
                right_context_hex=_context(right_data, right_start * right_block_size, context_bytes),
                left_proc_names=_overlapping_names(
                    left_records,
                    left_start * left_block_size,
                    left_end * left_block_size,
                ),
                right_proc_names=_overlapping_names(
                    right_records,
                    right_start * right_block_size,
                    right_end * right_block_size,
                ),
            )
        )
    return {
        "result_class": "metadata",
        "claim": "Byte differential evidence only; hunks are not opcode interpretations.",
        "left": {
            "path": str(left.resolve()),
            "size": len(left_data),
            "sha256": sha256(left_data).hexdigest(),
            "procedure_count": len(left_records),
        },
        "right": {
            "path": str(right.resolve()),
            "size": len(right_data),
            "sha256": sha256(right_data).hexdigest(),
            "procedure_count": len(right_records),
        },
        "limits": {
            "max_bytes": max_bytes,
            "max_hunks": max_hunks,
            "context_bytes": context_bytes,
            "comparison_block_bytes": block_size,
        },
        "hunks": [asdict(hunk) for hunk in hunks],
        "hunks_truncated": truncated,
    }
