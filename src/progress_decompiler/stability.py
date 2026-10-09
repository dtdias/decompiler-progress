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
    for left_start, left_end, removed, added in all_signatures[0]:
        right_start, right_end = left_start, left_end
        before = left[max(0, left_start - min_anchor_bytes) : left_start]
        after = left[left_end : left_end + min_anchor_bytes]
        if len(before) < min_anchor_bytes or len(after) < min_anchor_bytes:
            continue
        if left.count(before) != 1 or left.count(after) != 1 or right.count(before) != 1 or right.count(after) != 1:
            continue
        candidates.append(
            {
                "operation": "replace",
                "left_span": {"start": left_start, "end": left_end},
                "right_span": {"start": right_start, "end": right_end},
                "removed_hex": removed.hex()[:256],
                "added_hex": added.hex()[:256],
                "anchor_before_hex": before.hex(),
                "anchor_after_hex": after.hex(),
                "cross_pair_support": len(all_signatures),
                "required_cross_pair_support": len(all_signatures),
                "classification": "repeat_stable_case_delta",
                "interpretation": "unknown",
            }
        )
    return {
        "classification": "observed" if candidates else "no-surviving-candidate",
        "left_case": left_case,
        "right_case": right_case,
        "comparison_id": comparison_id,
        "changed_axis": changed_axis,
        "required_cross_pair_support": len(left_observations) * len(right_observations),
        "cross_pair_support": len(all_signatures),
        "candidates": candidates,
        "interpretation": "unknown",
    }
