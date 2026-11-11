"""Byte-level parser coverage comparison across repeated R-code samples."""

from __future__ import annotations

from collections import defaultdict
from typing import Sequence

from .segments import parse_segments_from_bytes, verified_segment_ranges


def build_coverage_map(repetitions: Sequence[bytes]) -> dict[str, object]:
    """Map each byte as header, verified range, or remainder; flag varying bytes.

    Repetitions must describe the same-sized artifact and have identical
    verified ranges. Volatility is independent of header/range classification.
    """
    if not repetitions:
        raise ValueError("at least one repetition is required")
    if any(not isinstance(data, bytes) for data in repetitions):
        raise TypeError("repetitions must contain bytes")
    length = len(repetitions[0])
    if any(len(data) != length for data in repetitions):
        raise ValueError("repetition lengths differ")

    parsed = [parse_segments_from_bytes(data) for data in repetitions]
    if any(item.total_file_size != length for item in parsed):
        raise ValueError("parser-reported file length differs from input length")

    range_sets = [verified_segment_ranges(result) for result in parsed]
    signatures = [tuple((r.range_id, r.offset, r.size) for r in ranges) for ranges in range_sets]
    if any(signature != signatures[0] for signature in signatures[1:]):
        raise ValueError("verified ranges differ between repetitions")
    ranges_by_id = {item.range_id: item.as_dict() for item in range_sets[0]}

    memberships: dict[int, list[str]] = defaultdict(list)
    for range_id, item in ranges_by_id.items():
        for pos in range(item["offset"], item["end_exclusive"]):
            memberships[pos].append(range_id)
    volatile = {i for i in range(length) if any(data[i] != repetitions[0][i] for data in repetitions[1:])}
    bytes_out = []
    for pos in range(length):
        ranges = sorted(memberships[pos])
        bytes_out.append({
            "offset": pos,
            "classification": "header" if pos < 8 or 12 <= pos < 16 else ("verified_range" if ranges else "remainder"),
            "range_ids": ranges,
            "volatile": pos in volatile,
        })
    uncovered = []
    for byte in bytes_out:
        if byte["classification"] != "remainder" or byte["volatile"]:
            continue
        pos = byte["offset"]
        if uncovered and uncovered[-1][1] == pos:
            uncovered[-1][1] += 1
        else:
            uncovered.append([pos, pos + 1])
    return {
        "total_file_size": length,
        "repetition_count": len(repetitions),
        "ranges": sorted(ranges_by_id.values(), key=lambda item: (item["offset"], item["range_id"])),
        "bytes": bytes_out,
        "uncovered": [{"offset": start, "size": end - start,
                       "hex_prefix": repetitions[0][start:min(end, start + 8)].hex()}
                      for start, end in uncovered],
    }
