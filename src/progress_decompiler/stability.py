"""Conservative repeat-stability analysis for compiled byte observations."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256


@dataclass(frozen=True)
class ByteSpan:
    start: int
    end: int


def _coalesce(offsets: list[int]) -> list[ByteSpan]:
    if not offsets:
        return []
    offsets = sorted(set(offsets))
    spans: list[ByteSpan] = []
    start = previous = offsets[0]
    for offset in offsets[1:]:
        if offset != previous + 1:
            spans.append(ByteSpan(start, previous + 1))
            start = offset
        previous = offset
    spans.append(ByteSpan(start, previous + 1))
    return spans


def _touches(span: ByteSpan, start: int, end: int) -> bool:
    return span.start < end and start < span.end


def _stable_region(spans: list[ByteSpan], start: int, end: int) -> bool:
    return not any(_touches(span, start, end) for span in spans)


def _anchor_info(
    left: bytes,
    right: bytes,
    start: int,
    end: int,
    left_volatile: list[ByteSpan],
    right_volatile: list[ByteSpan],
    min_anchor_bytes: int,
) -> dict[str, object]:
    for length in (64, 32, 16, 8, 4):
        if length < min_anchor_bytes:
            continue
        before_start = start - length
        after_end = end + length
        if before_start < 0 or after_end > len(left):
            continue
        before = left[before_start:start]
        after = left[end:after_end]
        if before != right[before_start:start] or after != right[end:after_end]:
            continue
        if not _stable_region(left_volatile, before_start, start) or not _stable_region(left_volatile, end, after_end):
            continue
        if not _stable_region(right_volatile, before_start, start) or not _stable_region(right_volatile, end, after_end):
            continue
        if left.count(before) == 1 and left.count(after) == 1 and right.count(before) == 1 and right.count(after) == 1:
            return {
                "status": "unique",
                "match_mode": "independent",
                "length": length,
                "before_hex": before.hex(),
                "after_hex": after.hex(),
            }
        left_pair_count = sum(
            1
            for position in range(0, len(left) - len(before) - (end - start) - len(after) + 1)
            if left[position : position + len(before)] == before
            and left[position + len(before) + (end - start) : position + len(before) + (end - start) + len(after)] == after
        )
        right_pair_count = sum(
            1
            for position in range(0, len(right) - len(before) - (end - start) - len(after) + 1)
            if right[position : position + len(before)] == before
            and right[position + len(before) + (end - start) : position + len(before) + (end - start) + len(after)] == after
        )
        if left_pair_count == 1 and right_pair_count == 1:
            return {
                "status": "unique_pair",
                "match_mode": "paired",
                "length": length,
                "before_hex": before.hex(),
                "after_hex": after.hex(),
            }
    return {
        "status": "unanchored",
        "reason": f"no-unique-stable-anchor-at-or-above-{min_anchor_bytes}-bytes",
    }


def _digest_stable(data: bytes, volatile: list[ByteSpan]) -> str:
    digest = sha256()
    cursor = 0
    for span in volatile:
        digest.update(data[cursor : span.start])
        digest.update(span.start.to_bytes(8, "big"))
        digest.update(span.end.to_bytes(8, "big"))
        cursor = span.end
    digest.update(data[cursor:])
    return digest.hexdigest()


def observed_volatile_spans(observations: list[bytes]) -> tuple[str, list[ByteSpan]]:
    """Return exact-offset volatility; variable-size output is inconclusive."""
    if not observations:
        raise ValueError("at least one observation is required")
    sizes = {len(item) for item in observations}
    if len(sizes) != 1:
        return "inconclusive", []
    size = len(observations[0])
    offsets = [
        offset
        for offset in range(size)
        if len({item[offset] for item in observations}) > 1
    ]
    return "exact-offset", _coalesce(offsets)


def analyze_case(case_id: str, observations: list[bytes]) -> dict[str, object]:
    coordinate_model, volatile = observed_volatile_spans(observations)
    stable_count = 0
    digest = None
    if coordinate_model == "exact-offset":
        stable_count = len(observations[0]) - sum(span.end - span.start for span in volatile)
        digest = _digest_stable(observations[0], volatile)
    return {
        "case_id": case_id,
        "observation_count": len(observations),
        "observed_sizes": sorted({len(item) for item in observations}),
        "coordinate_model": coordinate_model,
        "observed_volatile_spans": [asdict(span) for span in volatile],
        "observed_stable_byte_count": stable_count,
        "stable_span_digest": digest,
        "status": "observed" if coordinate_model == "exact-offset" else "inconclusive",
    }


def _diff_signature(
    left: bytes,
    right: bytes,
    left_volatile: list[ByteSpan],
    right_volatile: list[ByteSpan],
) -> list[tuple[int, int, bytes, bytes]] | None:
    if len(left) != len(right):
        return None
    changed = [
        offset
        for offset in range(len(left))
        if left[offset] != right[offset]
        and not any(_touches(span, offset, offset + 1) for span in left_volatile + right_volatile)
    ]
    return [
        (span.start, span.end, left[span.start : span.end], right[span.start : span.end])
        for span in _coalesce(changed)
    ]


def derive_stable_case_deltas(
    left_case: str,
    left_observations: list[bytes],
    right_case: str,
    right_observations: list[bytes],
    left_volatile: list[ByteSpan],
    right_volatile: list[ByteSpan],
    *,
    changed_axis: str,
    min_anchor_bytes: int = 4,
    comparison_id: str | None = None,
) -> dict[str, object]:
    """Keep identical direct-offset deltas supported by every cross-pair."""
    if min_anchor_bytes < 1:
        raise ValueError("min_anchor_bytes must be positive")
    candidates: list[dict[str, object]] = []
    all_signatures: list[list[tuple[int, int, bytes, bytes]]] = []
    for left in left_observations:
        for right in right_observations:
            signature = _diff_signature(left, right, left_volatile, right_volatile)
            if signature is None:
                return {
                    "classification": "inconclusive",
                    "reason": "variable-size-output",
                    "left_case": left_case,
                    "right_case": right_case,
                    "comparison_id": comparison_id,
                    "changed_axis": changed_axis,
                    "required_cross_pair_support": len(left_observations) * len(right_observations),
                    "cross_pair_support": 0,
                    "candidates": [],
                    "interpretation": "unknown",
                }
            all_signatures.append(signature)
    if not all_signatures or any(signature != all_signatures[0] for signature in all_signatures[1:]):
        return {
            "classification": "inconclusive",
            "reason": "cross-pair-delta-not-identical",
            "left_case": left_case,
            "right_case": right_case,
            "comparison_id": comparison_id,
            "changed_axis": changed_axis,
            "required_cross_pair_support": len(left_observations) * len(right_observations),
            "cross_pair_support": len(all_signatures),
            "candidates": [],
            "interpretation": "unknown",
        }
    left = left_observations[0]
    right = right_observations[0]
    stable_delta_spans: list[dict[str, object]] = []
    for left_start, left_end, removed, added in all_signatures[0]:
        right_start, right_end = left_start, left_end
        anchor = _anchor_info(
            left,
            right,
            left_start,
            left_end,
            left_volatile,
            right_volatile,
            min_anchor_bytes,
        )
        span = {
            "operation": "replace",
            "left_span": {"start": left_start, "end": left_end},
            "right_span": {"start": right_start, "end": right_end},
            "removed_hex": removed.hex()[:256],
            "added_hex": added.hex()[:256],
            "cross_pair_support": len(all_signatures),
            "required_cross_pair_support": len(all_signatures),
            "classification": "anchored_candidate" if anchor["status"] == "unique" else "stable_delta_span",
            "anchor": anchor,
            "interpretation": "unknown",
        }
        stable_delta_spans.append(span)
        if anchor["status"] == "unique":
            candidates.append(span)
    return {
        "classification": "observed" if candidates else "no-surviving-candidate",
        "left_case": left_case,
        "right_case": right_case,
        "comparison_id": comparison_id,
        "changed_axis": changed_axis,
        "required_cross_pair_support": len(left_observations) * len(right_observations),
        "cross_pair_support": len(all_signatures),
        "candidates": candidates,
        "stable_delta_spans": stable_delta_spans,
        "interpretation": "unknown",
    }
