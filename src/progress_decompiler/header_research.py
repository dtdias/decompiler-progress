"""Experimental, non-admitting decoder for a candidate R-code header table.

This module is research evidence, not a segment parser or a function decoder.
No result from it establishes executable code or function-body boundaries.
"""

from __future__ import annotations

from dataclasses import dataclass

from .segments import RCODE_MAGIC


@dataclass(frozen=True)
class HeaderTableResearch:
    table_offset: int
    table_anchor_field_offset: int
    tail_pointer: int
    words: tuple[int, ...]
    # An exhaustive disjoint partition induced by candidate boundaries, not a
    # semantic classification of the intervening bytes.
    partition: tuple[tuple[int, int], ...]
    rule: str = "experimental_header_anchor_0x38_plus_88_v1"
    confidence: str = "hypothesis"


def decode_header_table(data: bytes) -> HeaderTableResearch:
    """Decode a bounded candidate table; reject incoherent candidates.

    Words 0..2 are possible offsets, 3 repeats word 0, 4..6 are possible
    sizes, and 7 is an unverified count. The pointer at 0x50 is retained as
    an observation only. No output is admitted as a verified segment.
    """
    if len(data) < 96 or data[:4] != RCODE_MAGIC:
        raise ValueError("invalid or truncated R-code header")

    def u32(offset: int) -> int:
        return int.from_bytes(data[offset:offset + 4], "little")

    table = u32(0x38) + 88
    if table < 96 or table + 32 > len(data):
        raise ValueError("candidate header table outside file")
    words = tuple(u32(table + 4 * i) for i in range(8))
    a, b, c, repeat, size_a, size_b, size_c, _count = words
    tail = u32(0x50)
    if not (table + 32 <= a <= b <= len(data)):
        raise ValueError("invalid candidate range ordering")
    if a != repeat or not size_a or a + size_a != b:
        raise ValueError("invalid candidate first range")
    if not size_b or size_b > len(data) - b:
        raise ValueError("invalid candidate second range")
    b_end = b + size_b
    if (c == 0) != (size_c == 0):
        raise ValueError("incomplete candidate third range")
    if c and (c < b_end or c > len(data) or size_c > len(data) - c):
        raise ValueError("overlapping or invalid candidate third range")
    if not b_end <= tail <= len(data) or (c and tail < c + size_c):
        raise ValueError("invalid candidate tail pointer")
    boundaries = {0, a, b, b_end, tail, len(data)}
    if c:
        boundaries.update((c, c + size_c))
    ordered = sorted(boundaries)
    return HeaderTableResearch(table, 0x38, tail, words,
                               tuple((x, y) for x, y in zip(ordered, ordered[1:]) if x < y))
