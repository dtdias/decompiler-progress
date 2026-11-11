"""Conservative repeat-stability analysis for compiled byte observations."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
from hashlib import sha256


@dataclass(frozen=True)
class ByteSpan:
    start: int
    end: int


@dataclass(frozen=True)
class _ObservationAlignment:
    reference: bytes
    volatile: tuple[ByteSpan, ...]
    model: str
    anchor_length: int | None
    reason: str | None = None


ALIGNMENT_MIN_ANCHOR_BYTES = 4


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


def _occurrences(data: bytes, needle: bytes) -> int:
    if not needle:
        return 0
    return sum(
        data[position : position + len(needle)] == needle
        for position in range(0, len(data) - len(needle) + 1)
    )


def _merge_spans(spans: list[ByteSpan]) -> list[ByteSpan]:
    if not spans:
        return []
    ordered = sorted(
        (span.start, span.end)
        for span in spans
        if span.start < span.end
    )
    if not ordered:
        return []
    merged: list[ByteSpan] = []
    start, end = ordered[0]
    for next_start, next_end in ordered[1:]:
        if next_start <= end:
            end = max(end, next_end)
            continue
        merged.append(ByteSpan(start, end))
        start, end = next_start, next_end
    merged.append(ByteSpan(start, end))
    return merged


def _alignment_opcodes(left: bytes, right: bytes) -> list[tuple[str, int, int, int, int]]:
    return SequenceMatcher(None, left, right, autojunk=False).get_opcodes()


def _merge_short_equal_blocks(
    opcodes: list[tuple[str, int, int, int, int]],
    min_anchor_bytes: int = ALIGNMENT_MIN_ANCHOR_BYTES,
) -> list[tuple[str, int, int, int, int]]:
    """Do not let a short coincidental match split one changed field."""
    normalized = list(opcodes)
    changed = True
    while changed:
        changed = False
        for index, (tag, i1, i2, j1, j2) in enumerate(normalized):
            if tag != "equal" or max(i2 - i1, j2 - j1) >= min_anchor_bytes:
                continue
            previous = normalized[index - 1] if index else None
            following = normalized[index + 1] if index + 1 < len(normalized) else None
            if previous is not None and previous[0] != "equal":
                if following is not None and following[0] != "equal":
                    normalized[index - 1 : index + 2] = [
                        ("replace", previous[1], following[2], previous[3], following[4])
                    ]
                else:
                    normalized[index - 1 : index + 1] = [
                        (previous[0], previous[1], i2, previous[3], j2)
                    ]
                changed = True
                break
            if following is not None and following[0] != "equal":
                normalized[index : index + 2] = [
                    (following[0], i1, following[2], j1, following[4])
                ]
                changed = True
                break
    return normalized


def _unique_anchor_length(
    left: bytes,
    right: bytes,
    opcodes: list[tuple[str, int, int, int, int]],
) -> int | None:
    equal_blocks = sorted(
        [
            (i1, i2, j1, j2, i2 - i1)
            for tag, i1, i2, j1, j2 in opcodes
            if tag == "equal" and i2 - i1 >= ALIGNMENT_MIN_ANCHOR_BYTES
        ],
        key=lambda item: item[4],
        reverse=True,
    )
    for i1, i2, j1, j2, length in equal_blocks:
        anchor = left[i1:i2]
        if _occurrences(left, anchor) == 1 and _occurrences(right, anchor) == 1:
            return length
    return None


def _volatile_for_alignment(
    reference: bytes,
    opcodes: list[tuple[str, int, int, int, int]],
) -> list[ByteSpan]:
    spans: list[ByteSpan] = []
    for tag, i1, i2, _j1, _j2 in opcodes:
        if tag == "equal":
            continue
        if i1 < i2:
            spans.append(ByteSpan(i1, i2))
        # Insertions have no reference byte to mask. Their position is carried
        # by SequenceMatcher alignment; masking a neighboring byte would turn
        # a stable anchor into a false volatility signal.
    return _merge_spans(spans)


def _build_case_alignment(observations: list[bytes]) -> _ObservationAlignment:
    if not observations:
        raise ValueError("at least one observation is required")
    reference = observations[0]
    if len({len(item) for item in observations}) == 1:
        volatile = _coalesce(
            [
                offset
                for offset in range(len(reference))
                if any(item[offset] != reference[offset] for item in observations[1:])
            ]
        )
        return _ObservationAlignment(reference, tuple(volatile), "exact-offset", None)

    anchor_lengths: list[int] = []
    volatile_spans: list[ByteSpan] = []
    for observation in observations[1:]:
        opcodes = _alignment_opcodes(reference, observation)
        anchor_length = _unique_anchor_length(reference, observation, opcodes)
        if anchor_length is None:
            return _ObservationAlignment(
                reference,
                (),
                "inconclusive",
                None,
                "no-unique-stable-anchor",
            )
        anchor_lengths.append(anchor_length)
        volatile_spans.extend(_volatile_for_alignment(reference, opcodes))
    return _ObservationAlignment(
        reference,
        tuple(_merge_spans(volatile_spans)),
        "aligned",
        min(anchor_lengths) if anchor_lengths else None,
    )


def _region_touches(span: ByteSpan, start: int, end: int) -> bool:
    if start == end:
        return span.start <= start <= span.end
    return _touches(span, start, end)


def _touches(span: ByteSpan, start: int, end: int) -> bool:
    return span.start < end and start < span.end


def _stable_region(spans: list[ByteSpan], start: int, end: int) -> bool:
    return not any(_touches(span, start, end) for span in spans)


def _anchor_info(
    left: bytes,
    right: bytes,
    left_start: int,
    left_end: int,
    right_start: int,
    right_end: int,
    left_volatile: list[ByteSpan],
    right_volatile: list[ByteSpan],
    min_anchor_bytes: int,
) -> dict[str, object]:
    for length in (64, 32, 16, 8, 4):
        if length < min_anchor_bytes:
            continue
        left_before_start = left_start - length
        left_after_end = left_end + length
        right_before_start = right_start - length
        right_after_end = right_end + length
        if (
            left_before_start < 0
            or left_after_end > len(left)
            or right_before_start < 0
            or right_after_end > len(right)
        ):
            continue
        before = left[left_before_start:left_start]
        after = left[left_end:left_after_end]
        if before != right[right_before_start:right_start] or after != right[right_end:right_after_end]:
            continue
        if not _stable_region(left_volatile, left_before_start, left_start) or not _stable_region(
            left_volatile, left_end, left_after_end
        ):
            continue
        if not _stable_region(right_volatile, right_before_start, right_start) or not _stable_region(
            right_volatile, right_end, right_after_end
        ):
            continue
        left_before_count = _occurrences(left, before)
        left_after_count = _occurrences(left, after)
        right_before_count = _occurrences(right, before)
        right_after_count = _occurrences(right, after)
        if left_before_count == 1 and left_after_count == 1 and right_before_count == 1 and right_after_count == 1:
            return {
                "status": "unique",
                "match_mode": "independent",
                "length": length,
                "before_hex": before.hex(),
                "after_hex": after.hex(),
                "left_before_start": left_before_start,
                "right_before_start": right_before_start,
                "left_after_start": left_end,
                "right_after_start": right_end,
            }
        left_pair_count = _paired_anchor_count(left, before, after, left_end - left_start)
        right_pair_count = _paired_anchor_count(right, before, after, right_end - right_start)
        if left_pair_count == 1 and right_pair_count == 1:
            return {
                "status": "unique_pair",
                "match_mode": "paired",
                "length": length,
                "before_hex": before.hex(),
                "after_hex": after.hex(),
                "left_before_start": left_before_start,
                "right_before_start": right_before_start,
                "left_after_start": left_end,
                "right_after_start": right_end,
            }
    return {
        "status": "unanchored",
        "reason": f"no-unique-stable-anchor-at-or-above-{min_anchor_bytes}-bytes",
    }


def _paired_anchor_count(data: bytes, before: bytes, after: bytes, gap_length: int) -> int:
    if not before or not after or gap_length < 0:
        return 0
    last_start = len(data) - len(before) - gap_length - len(after)
    return sum(
        data[position : position + len(before)] == before
        and data[
            position + len(before) + gap_length :
            position + len(before) + gap_length + len(after)
        ]
        == after
        for position in range(last_start + 1)
        if last_start >= 0
    )


def _anchors_unique_across_observations(
    observations: list[bytes],
    anchor: dict[str, object],
) -> bool:
    before = bytes.fromhex(str(anchor.get("before_hex", "")))
    after = bytes.fromhex(str(anchor.get("after_hex", "")))
    return bool(before and after) and all(
        _occurrences(data, before) == 1 and _occurrences(data, after) == 1
        for data in observations
    )


def _locator_unique_across_observations(
    observations: list[bytes],
    anchor: dict[str, object],
    gap_length: int,
) -> bool:
    before = bytes.fromhex(str(anchor.get("before_hex", "")))
    after = bytes.fromhex(str(anchor.get("after_hex", "")))
    return bool(before and after) and all(
        _paired_anchor_count(data, before, after, gap_length) == 1
        for data in observations
    )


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
    """Return exact-offset or anchored variable-size volatility."""
    alignment = _build_case_alignment(observations)
    return alignment.model, list(alignment.volatile)


def analyze_case(case_id: str, observations: list[bytes]) -> dict[str, object]:
    alignment = _build_case_alignment(observations)
    coordinate_model = alignment.model
    volatile = list(alignment.volatile)
    stable_count = 0
    digest = None
    if coordinate_model in {"exact-offset", "aligned"}:
        stable_count = len(alignment.reference) - sum(span.end - span.start for span in volatile)
        digest = _digest_stable(alignment.reference, volatile)
    return {
        "case_id": case_id,
        "observation_count": len(observations),
        "observed_sizes": sorted({len(item) for item in observations}),
        "coordinate_model": coordinate_model,
        "alignment": {
            "reference_size": len(alignment.reference),
            "minimum_unique_anchor_bytes": alignment.anchor_length,
            "reason": alignment.reason,
        },
        "observed_volatile_spans": [asdict(span) for span in volatile],
        "observed_stable_byte_count": stable_count,
        "stable_span_digest": digest,
        "status": "observed" if coordinate_model in {"exact-offset", "aligned"} else "inconclusive",
    }


def _diff_signature(
    left: bytes,
    right: bytes,
    left_volatile: list[ByteSpan],
    right_volatile: list[ByteSpan],
) -> list[tuple[str, int, int, int, int, bytes, bytes]]:
    """Return aligned changed regions; left/right spans may have different widths."""
    signature: list[tuple[str, int, int, int, int, bytes, bytes]] = []
    opcodes = _merge_short_equal_blocks(_alignment_opcodes(left, right))
    for tag, left_start, left_end, right_start, right_end in opcodes:
        if tag == "equal":
            continue
        if any(_region_touches(span, left_start, left_end) for span in left_volatile):
            continue
        if any(_region_touches(span, right_start, right_end) for span in right_volatile):
            continue
        signature.append(
            (
                tag,
                left_start,
                left_end,
                right_start,
                right_end,
                left[left_start:left_end],
                right[right_start:right_end],
            )
        )
    return signature


def _direct_diff_signature(
    left: bytes,
    right: bytes,
    left_volatile: list[ByteSpan],
    right_volatile: list[ByteSpan],
) -> list[tuple[str, int, int, int, int, bytes, bytes]]:
    if len(left) != len(right):
        return []
    changed = [
        offset
        for offset in range(len(left))
        if left[offset] != right[offset]
        and not any(_touches(span, offset, offset + 1) for span in left_volatile + right_volatile)
    ]
    return [
        (
            "replace",
            span.start,
            span.end,
            span.start,
            span.end,
            left[span.start : span.end],
            right[span.start : span.end],
        )
        for span in _coalesce(changed)
    ]


def _mask_volatile(data: bytes, spans: list[ByteSpan]) -> bytes:
    masked = bytearray(data)
    for span in spans:
        start = max(0, span.start)
        end = min(len(masked), span.end)
        if start < end:
            masked[start:end] = b"\x00" * (end - start)
    return bytes(masked)


def _observations_match_reference(
    observations: list[bytes],
    reference: bytes,
    volatile: list[ByteSpan],
) -> bool:
    expected = _mask_volatile(reference, volatile)
    return all(_mask_volatile(observation, volatile) == expected for observation in observations)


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
    """Keep identical raw-pair deltas supported by every cross-pair."""
    if min_anchor_bytes < 1:
        raise ValueError("min_anchor_bytes must be positive")
    required_cross_pair_support = len(left_observations) * len(right_observations)
    if not left_observations or not right_observations:
        return {
            "classification": "inconclusive",
            "reason": "missing-observations",
            "left_case": left_case,
            "right_case": right_case,
            "comparison_id": comparison_id,
            "changed_axis": changed_axis,
            "required_cross_pair_support": required_cross_pair_support,
            "cross_pair_support": 0,
            "evaluated_cross_pairs": 0,
            "support_basis": "no-pairs",
            "candidates": [],
            "stable_delta_spans": [],
            "interpretation": "unknown",
        }
    left_alignment = _build_case_alignment(left_observations)
    right_alignment = _build_case_alignment(right_observations)
    if left_alignment.model == "inconclusive" or right_alignment.model == "inconclusive":
        side = "left" if left_alignment.model == "inconclusive" else "right"
        reason = left_alignment.reason if side == "left" else right_alignment.reason
        return {
            "classification": "inconclusive",
            "reason": f"{side}-repeat-alignment-inconclusive",
            "alignment_reason": reason,
            "left_case": left_case,
            "right_case": right_case,
            "comparison_id": comparison_id,
            "changed_axis": changed_axis,
            "required_cross_pair_support": required_cross_pair_support,
            "cross_pair_support": 0,
            "evaluated_cross_pairs": 0,
            "support_basis": "no-pairs-alignment-inconclusive",
            "candidates": [],
            "stable_delta_spans": [],
            "interpretation": "unknown",
        }
    if left_alignment.model == "aligned" or right_alignment.model == "aligned":
        return {
            "classification": "inconclusive",
            "reason": "aligned-repeat-coordinate-map-unverified",
            "left_case": left_case,
            "right_case": right_case,
            "comparison_id": comparison_id,
            "changed_axis": changed_axis,
            "required_cross_pair_support": required_cross_pair_support,
            "cross_pair_support": 0,
            "evaluated_cross_pairs": 0,
            "support_basis": "aligned-repeat-not-admitted",
            "candidates": [],
            "stable_delta_spans": [],
            "coordinate_model": "aligned",
            "interpretation": "unknown",
        }
    left = left_alignment.reference
    right = right_alignment.reference
    effective_left_volatile = list(left_volatile)
    effective_right_volatile = list(right_volatile)
    candidates: list[dict[str, object]] = []
    if len(left) != len(right):
        if not _observations_match_reference(left_observations, left, left_volatile):
            return {
                "classification": "inconclusive",
                "reason": "left-repeat-stable-bytes-disagree",
                "left_case": left_case,
                "right_case": right_case,
                "comparison_id": comparison_id,
                "changed_axis": changed_axis,
                "required_cross_pair_support": required_cross_pair_support,
                "cross_pair_support": 0,
                "evaluated_cross_pairs": 0,
                "support_basis": "variable-size-repeat-validation",
                "candidates": [],
                "stable_delta_spans": [],
                "interpretation": "unknown",
            }
        if not _observations_match_reference(right_observations, right, right_volatile):
            return {
                "classification": "inconclusive",
                "reason": "right-repeat-stable-bytes-disagree",
                "left_case": left_case,
                "right_case": right_case,
                "comparison_id": comparison_id,
                "changed_axis": changed_axis,
                "required_cross_pair_support": required_cross_pair_support,
                "cross_pair_support": 0,
                "evaluated_cross_pairs": 0,
                "support_basis": "variable-size-repeat-validation",
                "candidates": [],
                "stable_delta_spans": [],
                "interpretation": "unknown",
            }
        canonical_signature = _diff_signature(
            left,
            right,
            effective_left_volatile,
            effective_right_volatile,
        )
        all_signatures = [canonical_signature] * required_cross_pair_support
        evaluated_cross_pairs = required_cross_pair_support
        support_basis = "volatile-normalized-reference"
    else:
        all_signatures = [
            _direct_diff_signature(raw_left, raw_right, left_volatile, right_volatile)
            for raw_left in left_observations
            for raw_right in right_observations
        ]
        evaluated_cross_pairs = len(all_signatures)
        support_basis = "raw-pairwise-exact-offset"
    signature_counts: dict[tuple[tuple[object, ...], ...], int] = {}
    signature_values: dict[tuple[tuple[object, ...], ...], list[tuple[str, int, int, int, int, bytes, bytes]]] = {}
    for signature in all_signatures:
        key = tuple(signature)
        signature_counts[key] = signature_counts.get(key, 0) + 1
        signature_values.setdefault(key, signature)
    winning_key, winning_support = max(
        signature_counts.items(),
        key=lambda item: item[1],
        default=((), 0),
    )
    winning_signature = signature_values.get(winning_key, [])
    if (
        not all_signatures
        or winning_support != required_cross_pair_support
        or len(signature_counts) != 1
    ):
        return {
            "classification": "inconclusive",
            "reason": "cross-pair-delta-not-identical",
            "left_case": left_case,
            "right_case": right_case,
            "comparison_id": comparison_id,
            "changed_axis": changed_axis,
            "required_cross_pair_support": required_cross_pair_support,
            "cross_pair_support": winning_support,
            "evaluated_cross_pairs": evaluated_cross_pairs,
            "support_basis": support_basis,
            "candidates": [],
            "stable_delta_spans": [],
            "interpretation": "unknown",
        }
    stable_delta_spans: list[dict[str, object]] = []
    for operation, left_start, left_end, right_start, right_end, removed, added in winning_signature:
        anchor = _anchor_info(
            left,
            right,
            left_start,
            left_end,
            right_start,
            right_end,
            effective_left_volatile,
            effective_right_volatile,
            min_anchor_bytes,
        )
        if anchor.get("status") == "unique":
            anchor["all_observations_unique"] = (
                _anchors_unique_across_observations(left_observations, anchor)
                and _anchors_unique_across_observations(right_observations, anchor)
                and _locator_unique_across_observations(
                    left_observations,
                    anchor,
                    left_end - left_start,
                )
                and _locator_unique_across_observations(
                    right_observations,
                    anchor,
                    right_end - right_start,
                )
            )
            if not anchor["all_observations_unique"]:
                anchor["status"] = "ambiguous"
                anchor["reason"] = "anchor-not-unique-across-all-observations"
        span = {
            "operation": operation,
            "left_span": {"start": left_start, "end": left_end},
            "right_span": {"start": right_start, "end": right_end},
            "removed_hex": removed.hex()[:256],
            "added_hex": added.hex()[:256],
            "cross_pair_support": winning_support,
            "required_cross_pair_support": required_cross_pair_support,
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
        "required_cross_pair_support": required_cross_pair_support,
        "cross_pair_support": winning_support,
        "evaluated_cross_pairs": evaluated_cross_pairs,
        "support_basis": support_basis,
        "candidates": candidates,
        "stable_delta_spans": stable_delta_spans,
        "coordinate_model": "exact-offset"
        if len(left) == len(right)
        else "exact-offset-cross-case-size",
        "interpretation": "unknown",
    }
