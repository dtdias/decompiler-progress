"""Revalidate retained OpenEdge experiment artifacts without recompilation."""

from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from .assign_instruction_hypothesis import analyze_assign_instruction_report, locate_frame
from .binary_diff import diff_r_code
from .openedge import (
    _instruction_case_report,
    _segment_case_report,
    _summarize_diff,
    validate_assign_instruction_path_matrix,
)
from .segments import segment_byte_evidence
from .stability import analyze_case, derive_stable_case_deltas, observed_volatile_spans


_PROVENANCE_FIELDS = frozenset({"source_field_offsets", "table_offset"})


def _strip_added_provenance(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: _strip_added_provenance(item)
            for key, item in value.items()
            if key not in _PROVENANCE_FIELDS
        }
    if isinstance(value, list):
        return [_strip_added_provenance(item) for item in value]
    return value


def _contains_provenance_field(value: Any) -> bool:
    if isinstance(value, dict):
        return any(
            key in _PROVENANCE_FIELDS or _contains_provenance_field(item)
            for key, item in value.items()
        )
    if isinstance(value, list):
        return any(_contains_provenance_field(item) for item in value)
    return False


def _json_shape(value: Any) -> Any:
    if isinstance(value, tuple):
        return [_json_shape(item) for item in value]
    if isinstance(value, dict):
        return {key: _json_shape(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_shape(item) for item in value]
    return value


def _resolve_retained_path(root: Path, relative_path: object) -> Path:
    if not isinstance(relative_path, str) or not relative_path:
        raise ValueError("retained artifact path must be a non-empty string")
    candidate = Path(relative_path)
    if candidate.is_absolute():
        raise ValueError("retained artifact path must be relative")
    root_resolved = root.resolve()
    resolved = (root / candidate).resolve()
    if resolved != root_resolved and root_resolved not in resolved.parents:
        raise ValueError(f"retained artifact path escapes root: {relative_path}")
    return resolved


def _identity_errors(
    *,
    label: str,
    data: bytes,
    expected: object,
) -> list[dict[str, object]]:
    if not isinstance(expected, dict):
        return [{"label": label, "reason": "missing-identity-record"}]
    errors: list[dict[str, object]] = []
    expected_size = expected.get("size")
    expected_sha256 = expected.get("sha256")
    actual_sha256 = sha256(data).hexdigest()
    if expected_size != len(data):
        errors.append(
            {
                "label": label,
                "reason": "size-mismatch",
                "expected": expected_size,
                "actual": len(data),
            }
        )
    if expected_sha256 != actual_sha256:
        errors.append(
            {
                "label": label,
                "reason": "sha256-mismatch",
                "expected": expected_sha256,
                "actual": actual_sha256,
            }
        )
    return errors


def _declared_observation_contract(report: dict[str, object]) -> dict[str, object]:
    """Read expected matrix slots without deriving completeness from observations."""
    manifest = report.get("manifest")
    manifest = manifest if isinstance(manifest, dict) else {}
    declared_keys = {"modes", "batches", "repeats_per_batch"}
    has_contract_fields = bool(declared_keys.intersection(report)) or bool(
        manifest.get("compile_modes")
    )
    if not has_contract_fields:
        return {"available": False, "reason": "not-declared"}

    modes = report.get("modes")
    if not isinstance(modes, list):
        modes = manifest.get("compile_modes")
    if (
        not isinstance(modes, list)
        or not modes
        or any(not isinstance(mode, str) or not mode for mode in modes)
        or len(set(modes)) != len(modes)
    ):
        return {"available": False, "reason": "modes-invalid"}

    batches = report.get("batches")
    repeats = report.get("repeats_per_batch")
    if (
        not isinstance(batches, int)
        or isinstance(batches, bool)
        or batches < 1
        or not isinstance(repeats, int)
        or isinstance(repeats, bool)
        or repeats < 1
    ):
        return {"available": False, "reason": "batch-repeat-contract-invalid"}

    cases = manifest.get("cases")
    if not isinstance(cases, list) or not cases:
        return {"available": False, "reason": "manifest-cases-missing"}
    case_ids: list[str] = []
    for case in cases:
        if not isinstance(case, dict) or not isinstance(case.get("case_id"), str):
            return {"available": False, "reason": "manifest-case-invalid"}
        case_ids.append(case["case_id"])
    if len(set(case_ids)) != len(case_ids):
        return {"available": False, "reason": "manifest-case-ids-duplicate"}

    expected_slots = {
        (mode, case_id, batch, repeat)
        for mode in modes
        for batch in range(1, batches + 1)
        for repeat in range(1, repeats + 1)
        for case_id in case_ids
    }
    return {
        "available": True,
        "modes": tuple(modes),
        "batches": batches,
        "repeats_per_batch": repeats,
        "case_ids": tuple(case_ids),
        "expected_slots": expected_slots,
        "expected_run_count": len(expected_slots),
        "required_observations_by_case": {
            (mode, case_id): batches * repeats
            for mode in modes
            for case_id in case_ids
        },
    }


def _delta_summary(deltas: list[dict[str, object]]) -> dict[str, object]:
    classifications: Counter[str] = Counter()
    candidate_count = 0
    survivors: list[dict[str, object]] = []
    for delta in deltas:
        classification = delta.get("classification")
        if isinstance(classification, str):
            classifications[classification] += 1
        candidates = delta.get("candidates")
        if isinstance(candidates, list):
            candidate_count += len(candidates)
            if classification == "survives":
                survivors.append(
                    {
                        "comparison_id": delta.get("comparison_id"),
                        "changed_axis": delta.get("changed_axis"),
                        "candidate_count": len(candidates),
                    }
                )
    return {
        "delta_count": len(deltas),
        "classification_counts": dict(sorted(classifications.items())),
        "candidate_count": candidate_count,
        "surviving_candidates": survivors,
    }


def _segment_delta_summary(comparisons: list[dict[str, object]]) -> dict[str, object]:
    classifications: Counter[str] = Counter()
    segment_counts: Counter[str] = Counter()
    candidate_count = 0
    survivors: list[dict[str, object]] = []
    for comparison in comparisons:
        segments = comparison.get("segments")
        if not isinstance(segments, list):
            continue
        for delta in segments:
            if not isinstance(delta, dict):
                continue
            classification = delta.get("classification")
            if isinstance(classification, str):
                classifications[classification] += 1
            segment_id = delta.get("segment_id")
            if isinstance(segment_id, str):
                segment_counts[segment_id] += 1
            candidates = delta.get("candidates")
            if isinstance(candidates, list):
                candidate_count += len(candidates)
                if classification == "survives":
                    survivors.append(
                        {
                            "comparison_id": delta.get("comparison_id"),
                            "segment_id": segment_id,
                            "changed_axis": delta.get("changed_axis"),
                            "candidate_count": len(candidates),
                        }
                    )
    return {
        "comparison_count": len(comparisons),
        "classification_counts": dict(sorted(classifications.items())),
        "segment_counts": dict(sorted(segment_counts.items())),
        "candidate_count": candidate_count,
        "surviving_candidates": survivors,
    }


def _valid_span(start: object, end: object) -> bool:
    return (
        isinstance(start, int)
        and not isinstance(start, bool)
        and isinstance(end, int)
        and not isinstance(end, bool)
        and start >= 0
        and end > start
    )


def _candidate_side_location(
    field: dict[str, object],
    *,
    side: str,
    case_id: object,
    raw_observations: dict[str, dict[str, list[bytes]]],
    range_observations: dict[str, dict[str, list[list[dict[str, object]]]]],
    observation_contexts: dict[str, dict[str, list[dict[str, object]]]] | None,
    canonical_start: object,
    canonical_end: object,
    required_observations: int | None,
) -> dict[str, object]:
    span = {"start": canonical_start, "end_exclusive": canonical_end}
    if not _valid_span(canonical_start, canonical_end):
        return {
            "status": "unknown",
            "reason": "candidate-span-invalid",
            "span": span,
        }
    mode = str(field.get("mode"))
    observations = raw_observations.get(mode, {}).get(str(case_id), [])
    ranges_by_observation = range_observations.get(mode, {}).get(str(case_id), [])
    contexts_by_observation = (
        observation_contexts.get(mode, {}).get(str(case_id), [])
        if observation_contexts is not None
        else None
    )
    if not observations or len(observations) != len(ranges_by_observation):
        return {
            "status": "unknown",
            "reason": "candidate-observation-range-count-mismatch",
            "span": span,
            "observation_count": len(observations),
            "range_observation_count": len(ranges_by_observation),
        }
    if contexts_by_observation is not None and len(observations) != len(contexts_by_observation):
        return {
            "status": "unknown",
            "reason": "candidate-observation-context-count-mismatch",
            "span": span,
            "observation_count": len(observations),
            "context_count": len(contexts_by_observation),
        }
    if required_observations is not None and len(observations) != required_observations:
        return {
            "status": "unknown",
            "reason": "candidate-observation-count-incomplete",
            "span": span,
            "observation_count": len(observations),
            "required_observation_count": required_observations,
        }
    if canonical_end > len(observations[0]):
        return {
            "status": "unknown",
            "reason": "candidate-span-out-of-bounds",
            "span": span,
            "first_observation_size": len(observations[0]),
        }

    mapped: list[dict[str, object]] = []
    logical_ranges: set[tuple[object, ...]] = set()
    for observation_index, (data, ranges) in enumerate(
        zip(observations, ranges_by_observation)
    ):
        try:
            matches = locate_frame(data, field, side=side)
        except (KeyError, TypeError, ValueError):
            return {
                "status": "unknown",
                "reason": "candidate-locator-invalid",
                "span": span,
                "observation_index": observation_index,
            }
        if len(matches) != 1:
            return {
                "status": "uncovered" if not matches else "ambiguous",
                "reason": "candidate-locator-match-count-invalid",
                "span": span,
                "observation_index": observation_index,
                "match_count": len(matches),
            }
        field_start, field_bytes = matches[0]
        field_end = field_start + len(field_bytes)
        if not _valid_span(field_start, field_end) or field_end > len(data):
            return {
                "status": "unknown",
                "reason": "candidate-observed-span-out-of-bounds",
                "span": {"start": field_start, "end_exclusive": field_end},
                "observation_index": observation_index,
                "observation_size": len(data),
            }
        if observation_index == 0 and (
            field_start != canonical_start or field_end != canonical_end
        ):
            return {
                "status": "unknown",
                "reason": "candidate-canonical-span-mismatch",
                "span": span,
                "observed_span": {"start": field_start, "end_exclusive": field_end},
            }
        valid_ranges: list[dict[str, object]] = []
        for item in ranges:
            if not isinstance(item, dict):
                return {
                    "status": "unknown",
                    "reason": "candidate-range-record-invalid",
                    "observation_index": observation_index,
                }
            range_start = item.get("offset")
            range_end = item.get("end_exclusive")
            range_id = item.get("range_id")
            if (
                not _valid_span(range_start, range_end)
                or not isinstance(range_id, str)
                or not range_id
            ):
                return {
                    "status": "unknown",
                    "reason": "candidate-range-bounds-invalid",
                    "observation_index": observation_index,
                    "range_id": range_id,
                }
            if range_end > len(data):
                return {
                    "status": "unknown",
                    "reason": "candidate-range-out-of-bounds",
                    "observation_index": observation_index,
                    "range_id": range_id,
                    "observation_size": len(data),
                }
            metadata = tuple(item.get(key) for key in ("kind", "source", "rule", "confidence"))
            if any(value is not None and not isinstance(value, str) for value in metadata):
                return {
                    "status": "unknown",
                    "reason": "candidate-range-metadata-invalid",
                    "observation_index": observation_index,
                    "range_id": range_id,
                }
            source_field_offsets = item.get("source_field_offsets", [])
            if (
                not isinstance(source_field_offsets, list)
                or any(
                    not isinstance(offset, int) or isinstance(offset, bool)
                    for offset in source_field_offsets
                )
            ):
                return {
                    "status": "unknown",
                    "reason": "candidate-range-source-offsets-invalid",
                    "observation_index": observation_index,
                    "range_id": range_id,
                }
            if range_start <= field_start and field_end <= range_end:
                valid_ranges.append(item)
        if len(valid_ranges) != 1:
            return {
                "status": "uncovered" if not valid_ranges else "ambiguous",
                "reason": "candidate-range-match-count-invalid",
                "span": {"start": field_start, "end_exclusive": field_end},
                "observation_index": observation_index,
                "match_count": len(valid_ranges),
            }
        matched_range = valid_ranges[0]
        matched_source_field_offsets = matched_range.get("source_field_offsets", [])
        context = (
            contexts_by_observation[observation_index]
            if contexts_by_observation is not None
            else None
        )
        if context is not None and not isinstance(context, dict):
            return {
                "status": "unknown",
                "reason": "candidate-observation-context-invalid",
                "observation_index": observation_index,
            }
        logical_range = (
            matched_range.get("range_id"),
            matched_range.get("kind"),
            matched_range.get("source"),
            matched_range.get("rule"),
            matched_range.get("confidence"),
        )
        logical_ranges.add(logical_range)
        mapped.append(
            {
                "observation_index": observation_index,
                "span": {"start": field_start, "end_exclusive": field_end},
                "range_id": matched_range.get("range_id"),
                "kind": matched_range.get("kind"),
                "source": matched_range.get("source"),
                "rule": matched_range.get("rule"),
                "confidence": matched_range.get("confidence"),
                "source_field_offsets": matched_source_field_offsets,
                "range_offset": matched_range.get("offset"),
                "range_end_exclusive": matched_range.get("end_exclusive"),
                "field_offset_in_range": field_start - int(matched_range["offset"]),
                "field_sha256": sha256(field_bytes).hexdigest(),
            }
        )
        if context is not None:
            mapped[-1]["artifact"] = context
    if len(logical_ranges) != 1:
        return {
            "status": "ambiguous",
            "reason": "candidate-range-identity-disagrees-across-observations",
            "span": span,
            "observations": mapped,
        }
    matched_range = mapped[0]
    return {
        "status": "covered",
        "span": span,
        "observation_count": len(mapped),
        "range_id": matched_range.get("range_id"),
        "kind": matched_range.get("kind"),
        "source": matched_range.get("source"),
        "rule": matched_range.get("rule"),
        "confidence": matched_range.get("confidence"),
        "observations": mapped,
    }


def _candidate_location(
    field: dict[str, object],
    manifest: dict[str, object],
    raw_observations: dict[str, dict[str, list[bytes]]],
    range_observations: dict[str, dict[str, list[list[dict[str, object]]]]],
    required_observations_by_case: dict[tuple[str, str], int] | None = None,
    observation_contexts: dict[str, dict[str, list[dict[str, object]]]] | None = None,
) -> dict[str, object]:
    comparison_id = field.get("comparison_id")
    comparison = next(
        (
            item
            for item in manifest.get("comparisons", [])
            if isinstance(item, dict) and item.get("comparison_id") == comparison_id
        ),
        None,
    )
    locator = field.get("locator")
    span = locator.get("derivation_observed_span") if isinstance(locator, dict) else None
    if not isinstance(comparison, dict) or not isinstance(span, dict):
        return {"status": "unknown", "reason": "candidate-location-fields-missing"}
    locator_span = span
    mode = str(field.get("mode"))
    required_observations_by_case = required_observations_by_case or {}
    left = _candidate_side_location(
        field,
        side="left",
        case_id=comparison.get("left_case"),
        raw_observations=raw_observations,
        range_observations=range_observations,
        observation_contexts=observation_contexts,
        canonical_start=locator_span.get("left_start"),
        canonical_end=locator_span.get("left_end_exclusive"),
        required_observations=required_observations_by_case.get(
            (mode, str(comparison.get("left_case")))
        ),
    )
    right = _candidate_side_location(
        field,
        side="right",
        case_id=comparison.get("right_case"),
        raw_observations=raw_observations,
        range_observations=range_observations,
        observation_contexts=observation_contexts,
        canonical_start=locator_span.get("right_start"),
        canonical_end=locator_span.get("right_end_exclusive"),
        required_observations=required_observations_by_case.get(
            (mode, str(comparison.get("right_case")))
        ),
    )
    statuses = {left.get("status"), right.get("status")}
    if statuses == {"covered"}:
        status = "covered"
    elif "unknown" in statuses:
        status = "unknown"
    elif "ambiguous" in statuses:
        status = "ambiguous"
    else:
        status = "uncovered"
    return {
        "status": status,
        "left": left,
        "right": right,
        "range_identity_equal": (
            left.get("range_id") == right.get("range_id")
            if left.get("status") == "covered" and right.get("status") == "covered"
            else None
        ),
    }


def _hypothesis_summary(
    report: dict[str, object],
    manifest: dict[str, object],
    raw_observations: dict[str, dict[str, list[bytes]]],
    range_observations: dict[str, dict[str, list[list[dict[str, object]]]]],
    recomputed_mode_reports: dict[str, dict[str, object]],
    *,
    observation_contexts: dict[str, dict[str, list[dict[str, object]]]] | None = None,
    required_observations_by_case: dict[tuple[str, str], int] | None = None,
) -> dict[str, object]:
    analysis_report = {**report, "mode_reports": recomputed_mode_reports}
    hypothesis = analyze_assign_instruction_report(analysis_report)
    if required_observations_by_case is None:
        required_observations_by_case = {}
        for mode, mode_report in recomputed_mode_reports.items():
            cases = mode_report.get("cases", {})
            if not isinstance(cases, dict):
                continue
            for case_id, case in cases.items():
                if not isinstance(case, dict):
                    continue
                observation_count = case.get("observation_count")
                if isinstance(observation_count, int) and not isinstance(observation_count, bool):
                    required_observations_by_case[(str(mode), str(case_id))] = observation_count
    fields: list[dict[str, object]] = []
    location_counts: Counter[str] = Counter()
    for field in hypothesis.get("supported_candidate_fields", []):
        if not isinstance(field, dict):
            continue
        location = _candidate_location(
            field,
            manifest,
            raw_observations,
            range_observations,
            required_observations_by_case,
            observation_contexts,
        )
        left_location = location.get("left")
        right_location = location.get("right")
        if (
            location.get("status") == "covered"
            and isinstance(left_location, dict)
            and isinstance(right_location, dict)
        ):
            left_range_id = str(left_location.get("range_id"))
            right_range_id = str(right_location.get("range_id"))
            bucket = (
                left_range_id
                if left_range_id == right_range_id
                else f"left:{left_range_id}|right:{right_range_id}"
            )
        else:
            bucket = str(location.get("status", "unknown"))
        location_counts[bucket] += 1
        fields.append(
            {
                "mode": field.get("mode"),
                "axis": field.get("axis"),
                "comparison_id": field.get("comparison_id"),
                "width_bytes": field.get("width_bytes"),
                "removed_hex": field.get("removed_hex"),
                "added_hex": field.get("added_hex"),
                "location": location,
            }
        )
    action_code_fields = [
        item
        for item in fields
        if item["location"].get("status") == "covered"
        and isinstance(item["location"].get("left"), dict)
        and isinstance(item["location"].get("right"), dict)
        and item["location"]["left"].get("range_id") == "directory:1"
        and item["location"]["right"].get("range_id") == "directory:1"
    ]
    return {
        "status": hypothesis.get("status"),
        "supported_axes": hypothesis.get("supported_axes", []),
        "normal_supported_axes": hypothesis.get("normal_supported_axes", []),
        "supported_candidate_field_count": len(fields),
        "supported_candidate_location_counts": dict(sorted(location_counts.items())),
        "supported_candidate_fields": fields,
        "action_code_candidate_field_count": len(action_code_fields),
        "rejection_reasons": hypothesis.get("rejection_reasons", []),
        "opcode": hypothesis.get("opcode"),
        "procedure_body_recovery": hypothesis.get("procedure_body_recovery"),
    }


def _matrix_artifact_roots(artifact_root: Path) -> tuple[Path, Path]:
    candidate_root = artifact_root.resolve()
    if candidate_root.name == "raw-artifacts":
        return candidate_root.parent, candidate_root
    return candidate_root, candidate_root / "raw-artifacts"


def _resolve_matrix_artifact_path(artifact_root: Path, relative_path: object) -> Path:
    if not isinstance(relative_path, str) or not relative_path:
        raise ValueError("retained matrix artifact path must be a non-empty string")
    relative = Path(relative_path)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("retained matrix artifact path must be relative")
    _output_root, raw_root = _matrix_artifact_roots(artifact_root)
    if relative.parts and relative.parts[0] == raw_root.name:
        relative = Path(*relative.parts[1:])
    resolved = (raw_root / relative).resolve()
    if not resolved.is_relative_to(raw_root.resolve()):
        raise ValueError(f"retained matrix artifact path escapes root: {relative_path}")
    return resolved


def _matrix_span_signature(span: object) -> tuple[object, ...]:
    if not isinstance(span, dict):
        return ("invalid", repr(span))
    left = span.get("left_span")
    right = span.get("right_span")
    anchor = span.get("anchor")
    left = left if isinstance(left, dict) else {}
    right = right if isinstance(right, dict) else {}
    anchor = anchor if isinstance(anchor, dict) else {}
    return (
        span.get("operation"),
        int(left.get("end", 0)) - int(left.get("start", 0)),
        int(right.get("end", 0)) - int(right.get("start", 0)),
        span.get("removed_hex"),
        span.get("added_hex"),
        anchor.get("before_hex"),
        anchor.get("after_hex"),
        anchor.get("length"),
    )


def _matrix_span_signatures(delta: object, key: str) -> set[tuple[object, ...]]:
    if not isinstance(delta, dict):
        return set()
    values = delta.get(key)
    if not isinstance(values, list):
        return set()
    return {_matrix_span_signature(value) for value in values}


def _matrix_json_sort_key(value: object) -> str:
    return json.dumps(
        _json_shape(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=repr,
    )


def _matrix_span_groups(
    delta: object,
    key: str,
) -> dict[tuple[object, ...], list[dict[str, object]]]:
    if not isinstance(delta, dict):
        return {}
    values = delta.get(key)
    if not isinstance(values, list):
        return {}
    groups: dict[tuple[object, ...], list[dict[str, object]]] = {}
    for value in values:
        if isinstance(value, dict):
            groups.setdefault(_matrix_span_signature(value), []).append(value)
    for spans in groups.values():
        spans.sort(key=_matrix_json_sort_key)
    return groups


def _matrix_sha256_hex(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        return sha256(bytes.fromhex(value)).hexdigest()
    except ValueError:
        return None


def _matrix_hex_bytes(value: object) -> bytes | None:
    if not isinstance(value, str):
        return None
    try:
        return bytes.fromhex(value)
    except ValueError:
        return None


def _matrix_anchor_record(span: dict[str, object], side: str) -> dict[str, object]:
    anchor = span.get("anchor")
    if not isinstance(anchor, dict):
        return {"status": "unknown"}
    return {
        "status": anchor.get("status"),
        "match_mode": anchor.get("match_mode"),
        "length": anchor.get("length"),
        "before_start": anchor.get(f"{side}_before_start"),
        "after_start": anchor.get(f"{side}_after_start"),
        "before_sha256": _matrix_sha256_hex(anchor.get("before_hex")),
        "after_sha256": _matrix_sha256_hex(anchor.get("after_hex")),
    }


def _matrix_anchor_verification(
    data: bytes,
    span: dict[str, object],
    side: str,
) -> dict[str, object]:
    anchor = span.get("anchor")
    if not isinstance(anchor, dict):
        return {"status": "unavailable", "reason": "anchor-missing"}
    anchor_status = anchor.get("status")
    if anchor_status not in {"unique", "unique_pair"}:
        return {"status": "unavailable", "reason": anchor_status or "anchor-not-verified"}
    length = anchor.get("length")
    before_start = anchor.get(f"{side}_before_start")
    after_start = anchor.get(f"{side}_after_start")
    before_expected = _matrix_hex_bytes(anchor.get("before_hex"))
    after_expected = _matrix_hex_bytes(anchor.get("after_hex"))
    if (
        not isinstance(length, int)
        or length < 1
        or not isinstance(before_start, int)
        or not isinstance(after_start, int)
        or before_start < 0
        or after_start < 0
        or before_expected is None
        or after_expected is None
        or len(before_expected) != length
        or len(after_expected) != length
        or before_start + length > len(data)
        or after_start + length > len(data)
    ):
        return {"status": "invalid-bounds-or-anchor"}
    before_actual = data[before_start : before_start + length]
    after_actual = data[after_start : after_start + length]
    before_sha256 = sha256(before_actual).hexdigest()
    after_sha256 = sha256(after_actual).hexdigest()
    expected_before_sha256 = sha256(before_expected).hexdigest()
    expected_after_sha256 = sha256(after_expected).hexdigest()
    return {
        "status": "verified"
        if before_actual == before_expected and after_actual == after_expected
        else "mismatch",
        "before_sha256": before_sha256,
        "after_sha256": after_sha256,
        "expected_before_sha256": expected_before_sha256,
        "expected_after_sha256": expected_after_sha256,
        "length": length,
    }


def _matrix_occurrence_verification(
    run: dict[str, object],
    data: bytes,
    span: dict[str, object],
    side: str,
    start: int,
    end: int,
    segment: dict[str, object],
) -> dict[str, object]:
    actual_file_sha256 = sha256(data).hexdigest()
    declared_file_sha256 = run.get("r_code_sha256")
    artifact = {
        "status": "verified"
        if isinstance(declared_file_sha256, str) and declared_file_sha256 == actual_file_sha256
        else "mismatch"
        if isinstance(declared_file_sha256, str)
        else "unavailable",
        "declared_sha256": declared_file_sha256,
        "actual_sha256": actual_file_sha256,
    }
    expected_hex = span.get("removed_hex" if side == "left" else "added_hex")
    expected_bytes = _matrix_hex_bytes(expected_hex)
    if start < 0 or end < start or end > len(data):
        changed_bytes = {
            "status": "invalid-bounds",
            "expected_length": len(expected_bytes) if expected_bytes is not None else None,
            "actual_length": None,
        }
    elif expected_bytes is None:
        changed_bytes = {"status": "expected-hex-invalid"}
    else:
        actual_bytes = data[start:end]
        changed_bytes = {
            "status": "verified"
            if len(expected_bytes) == len(actual_bytes) and actual_bytes == expected_bytes
            else "preview-only"
            if len(expected_bytes) != len(actual_bytes)
            else "mismatch",
            "expected_length": len(expected_bytes),
            "actual_length": len(actual_bytes),
            "expected_sha256": sha256(expected_bytes).hexdigest(),
            "actual_sha256": sha256(actual_bytes).hexdigest(),
        }
    anchor = _matrix_anchor_verification(data, span, side)
    segment_verification = {
        "status": "verified" if segment.get("status") == "observed" else segment.get("status")
    }
    required = (artifact, changed_bytes, segment_verification, anchor)
    status = (
        "verified"
        if all(item.get("status") == "verified" for item in required)
        else "mismatch"
        if any(item.get("status") in {"mismatch", "invalid-bounds", "expected-hex-invalid"} for item in required)
        else "partial"
    )
    return {
        "status": status,
        "artifact": artifact,
        "segment": segment_verification,
        "changed_bytes": changed_bytes,
        "anchor": anchor,
    }


def _matrix_segment_record(run: dict[str, object], start: int, end: int) -> dict[str, object]:
    if end < start:
        return {"status": "invalid", "range_ids": []}
    evidence = run.get("segment_evidence")
    ranges = evidence.get("ranges") if isinstance(evidence, dict) else None
    matches = [
        item
        for item in ranges or []
        if isinstance(item, dict)
        and isinstance(item.get("offset"), int)
        and isinstance(item.get("end_exclusive"), int)
        and item["offset"] <= start < item["end_exclusive"]
        and end <= item["end_exclusive"]
    ]
    if len(matches) != 1:
        return {
            "status": "ambiguous" if matches else "uncovered",
            "range_ids": [item.get("range_id") for item in matches],
        }
    item = matches[0]
    return {
        "status": "observed",
        "range_id": item.get("range_id"),
        "kind": item.get("kind"),
        "source": item.get("source"),
        "rule": item.get("rule"),
    }


def _matrix_signature_record(signature: tuple[object, ...]) -> dict[str, object]:
    return {
        "operation": signature[0],
        "left_length": signature[1],
        "right_length": signature[2],
        "removed_hex": signature[3],
        "added_hex": signature[4],
        "anchor_before_sha256": _matrix_sha256_hex(signature[5]),
        "anchor_after_sha256": _matrix_sha256_hex(signature[6]),
        "anchor_length": signature[7],
    }


def _matrix_span_occurrences(
    *,
    mode: str,
    comparison_id: str,
    spans: list[dict[str, object]],
    runs_by_slot: dict[tuple[str, str, str, int, int], dict[str, object]],
    batches: int,
    repeats: int,
) -> list[dict[str, object]]:
    occurrences: list[dict[str, object]] = []
    for span in spans:
        for side in ("left", "right"):
            side_span = span.get(f"{side}_span")
            if not isinstance(side_span, dict):
                continue
            start = side_span.get("start")
            end = side_span.get("end")
            if not isinstance(start, int) or not isinstance(end, int):
                continue
            for batch in range(1, batches + 1):
                for repeat in range(1, repeats + 1):
                    item = runs_by_slot.get((mode, comparison_id, side, batch, repeat))
                    if not isinstance(item, dict):
                        continue
                    run = item.get("run")
                    path = item.get("path")
                    data = item.get("data")
                    if not isinstance(run, dict):
                        continue
                    if not isinstance(data, bytes):
                        data = b""
                    segment = _matrix_segment_record(run, start, end)
                    occurrences.append(
                        {
                            "profile": mode,
                            "comparison_id": comparison_id,
                            "side": side,
                            "slot_id": run.get("slot_id"),
                            "r_code_sha256": run.get("r_code_sha256"),
                            "artifact_path": str(path) if isinstance(path, Path) else None,
                            "offset": {"start": start, "end": end},
                            "segment": segment,
                            "anchor": _matrix_anchor_record(span, side),
                            "verification": _matrix_occurrence_verification(
                                run,
                                data,
                                span,
                                side,
                                start,
                                end,
                                segment,
                            ),
                        }
                    )
    return occurrences


def _matrix_signature_occurrences(
    *,
    comparison_id: str,
    normal: dict[str, object] | None,
    minimum: dict[str, object] | None,
    runs_by_slot: dict[tuple[str, str, str, int, int], dict[str, object]],
    batches: int,
    repeats: int,
) -> dict[str, list[dict[str, object]]]:
    result: dict[str, list[dict[str, object]]] = {
        "candidate_common": [],
        "candidate_normal_only": [],
        "candidate_min_size_only": [],
        "range_common": [],
        "range_normal_only": [],
        "range_min_size_only": [],
    }
    if normal is None or minimum is None:
        return result
    for label, key in (("candidate", "candidates"), ("range", "stable_delta_spans")):
        normal_groups = _matrix_span_groups(normal.get("stable_delta"), key)
        minimum_groups = _matrix_span_groups(minimum.get("stable_delta"), key)
        categories = (
            ("common", normal_groups.keys() & minimum_groups.keys()),
            ("normal_only", normal_groups.keys() - minimum_groups.keys()),
            ("min_size_only", minimum_groups.keys() - normal_groups.keys()),
        )
        for category, signatures in categories:
            for signature in sorted(signatures, key=_matrix_json_sort_key):
                normal_occurrences = _matrix_span_occurrences(
                    mode="normal",
                    comparison_id=comparison_id,
                    spans=normal_groups.get(signature, []),
                    runs_by_slot=runs_by_slot,
                    batches=batches,
                    repeats=repeats,
                )
                minimum_occurrences = _matrix_span_occurrences(
                    mode="min-size",
                    comparison_id=comparison_id,
                    spans=minimum_groups.get(signature, []),
                    runs_by_slot=runs_by_slot,
                    batches=batches,
                    repeats=repeats,
                )
                result[f"{label}_{category}"].append(
                    {
                        "signature": _matrix_signature_record(signature),
                        "normal": normal_occurrences,
                        "min_size": minimum_occurrences,
                    }
                )
    return result


def _matrix_mode_survival(
    normal: dict[str, object] | None,
    minimum: dict[str, object] | None,
) -> dict[str, object]:
    if normal is None or minimum is None:
        return {
            "status": "inconclusive",
            "candidate_status": "inconclusive",
            "range_status": "inconclusive",
            "reason": "missing-mode-comparison",
        }
    if normal.get("classification") != "observed" or minimum.get("classification") != "observed":
        return {
            "status": "inconclusive",
            "candidate_status": "inconclusive",
            "range_status": "inconclusive",
            "reason": "mode-comparison-not-observed",
            "normal_classification": normal.get("classification"),
            "min_size_classification": minimum.get("classification"),
        }

    statuses: dict[str, object] = {}
    for label, key in (("candidate", "candidates"), ("range", "stable_delta_spans")):
        normal_signatures = _matrix_span_signatures(normal, key)
        minimum_signatures = _matrix_span_signatures(minimum, key)
        common_signatures = normal_signatures & minimum_signatures
        normal_only_signatures = normal_signatures - minimum_signatures
        minimum_only_signatures = minimum_signatures - normal_signatures
        if normal_signatures == minimum_signatures and normal_signatures:
            status = "survives"
        elif normal_signatures & minimum_signatures:
            status = "partial"
        elif not normal_signatures and not minimum_signatures:
            status = "no-observed-spans"
        else:
            status = "relocated-or-changed"
        statuses[f"{label}_status"] = status
        statuses[f"normal_{label}_count"] = len(normal_signatures)
        statuses[f"min_size_{label}_count"] = len(minimum_signatures)
        statuses[f"common_{label}_count"] = len(common_signatures)
        statuses[f"normal_only_{label}_count"] = len(normal_only_signatures)
        statuses[f"min_size_only_{label}_count"] = len(minimum_only_signatures)
    statuses["status"] = (
        "survives"
        if statuses["candidate_status"] == "survives"
        else "partial"
        if statuses["candidate_status"] == "partial"
        else "no-observed-candidates"
        if statuses["candidate_status"] == "no-observed-spans"
        else "relocated-or-changed"
    )
    return statuses


def analyze_retained_assign_instruction_path_matrix(
    report_path: Path,
    *,
    artifact_root: Path | None = None,
) -> dict[str, object]:
    """Recompute retained ASSIGN path differentials without recompilation."""
    report_path = report_path.resolve()
    report_data = report_path.read_bytes()
    source_report = {
        "path": str(report_path),
        "size": len(report_data),
        "sha256": sha256(report_data).hexdigest(),
    }
    try:
        report = json.loads(report_data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        return {
            "format": "progress-r-retained-assign-instruction-path-matrix-analysis-v1",
            "result_class": "metadata",
            "status": "inconclusive",
            "complete": False,
            "claim": "Retained-byte differential reanalysis only; no opcode or source reconstruction claimed.",
            "source_report": source_report,
            "errors": [{"reason": "report-json-invalid", "detail": str(error)}],
        }
    if not isinstance(report, dict):
        return {
            "format": "progress-r-retained-assign-instruction-path-matrix-analysis-v1",
            "result_class": "metadata",
            "status": "inconclusive",
            "complete": False,
            "claim": "Retained-byte differential reanalysis only; no opcode or source reconstruction claimed.",
            "source_report": source_report,
            "errors": [{"reason": "report-json-root-invalid"}],
        }

    validation = validate_assign_instruction_path_matrix(
        report_path,
        artifact_root=artifact_root,
    )
    if validation.get("status") != "pass":
        return {
            "format": "progress-r-retained-assign-instruction-path-matrix-analysis-v1",
            "result_class": "metadata",
            "status": "inconclusive",
            "complete": False,
            "claim": "Retained-byte differential reanalysis only; no opcode or source reconstruction claimed.",
            "source_report": source_report,
            "validation": validation,
            "errors": list(validation.get("errors", [])),
        }
    if artifact_root is None:
        return {
            "format": "progress-r-retained-assign-instruction-path-matrix-analysis-v1",
            "result_class": "metadata",
            "status": "inconclusive",
            "complete": False,
            "claim": "Retained-byte differential reanalysis only; no opcode or source reconstruction claimed.",
            "source_report": source_report,
            "validation": validation,
            "errors": [{"reason": "retained-artifacts-root-required"}],
        }

    manifest = report["manifest"]
    modes = [str(mode) for mode in report["modes"]]
    comparisons = [item for item in manifest["comparisons"] if isinstance(item, dict)]
    case_by_id = {
        str(item["case_id"]): item
        for item in manifest["cases"]
        if isinstance(item, dict) and isinstance(item.get("case_id"), str)
    }
    runs_by_slot: dict[tuple[str, str, str, int, int], dict[str, object]] = {}
    errors: list[dict[str, object]] = []
    for run in report["runs"]:
        if not isinstance(run, dict):
            errors.append({"reason": "matrix-run-invalid"})
            continue
        key = (
            str(run.get("mode")),
            str(run.get("comparison_id")),
            str(run.get("side")),
            run.get("batch"),
            run.get("repeat"),
        )
        try:
            artifact_record = run["artifacts"]
            artifact = artifact_record["r_code"]
            path = _resolve_matrix_artifact_path(artifact_root, artifact["path"])
            data = path.read_bytes()
        except (KeyError, OSError, TypeError, ValueError) as error:
            errors.append({"reason": "retained-r-code-read-failed", "slot": list(key), "detail": str(error)})
            continue
        runs_by_slot[key] = {
            "run": run,
            "path": path,
            "data": data,
        }

    observations: dict[str, dict[str, dict[str, list[bytes]]]] = {
        mode: {
            str(comparison["comparison_id"]): {"left": [], "right": []}
            for comparison in comparisons
        }
        for mode in modes
    }
    segment_observations: dict[str, dict[str, dict[str, list[dict[str, bytes]]]]] = {
        mode: {
            str(comparison["comparison_id"]): {"left": [], "right": []}
            for comparison in comparisons
        }
        for mode in modes
    }
    artifact_paths: dict[str, dict[str, dict[str, list[Path]]]] = {
        mode: {
            str(comparison["comparison_id"]): {"left": [], "right": []}
            for comparison in comparisons
        }
        for mode in modes
    }
    batches = int(report["batches"])
    repeats = int(report["repeats_per_batch"])
    for mode in modes:
        for comparison in comparisons:
            comparison_id = str(comparison["comparison_id"])
            for side in ("left", "right"):
                for batch in range(1, batches + 1):
                    for repeat in range(1, repeats + 1):
                        item = runs_by_slot.get((mode, comparison_id, side, batch, repeat))
                        if item is None:
                            errors.append({
                                "reason": "matrix-slot-not-loaded",
                                "slot": [mode, comparison_id, side, batch, repeat],
                            })
                            continue
                        data = item["data"]
                        evidence = segment_byte_evidence(data)
                        if evidence.get("status") != "observed":
                            errors.append({
                                "reason": "segment-evidence-not-observed",
                                "slot": [mode, comparison_id, side, batch, repeat],
                            })
                            continue
                        slices: dict[str, bytes] = {}
                        for segment in evidence.get("ranges", []):
                            if not isinstance(segment, dict):
                                continue
                            range_id = segment.get("range_id")
                            start = segment.get("offset")
                            end = segment.get("end_exclusive")
                            if isinstance(range_id, str) and isinstance(start, int) and isinstance(end, int):
                                slices[range_id] = data[start:end]
                        observations[mode][comparison_id][side].append(data)
                        segment_observations[mode][comparison_id][side].append(slices)
                        artifact_paths[mode][comparison_id][side].append(item["path"])

    stored_mode_reports = report.get("mode_reports")
    if not isinstance(stored_mode_reports, dict):
        errors.append({"reason": "stored-mode-reports-invalid"})
        stored_mode_reports = {}
    unexpected_modes = sorted(set(stored_mode_reports) - set(modes))
    if unexpected_modes:
        errors.append({"reason": "stored-mode-set-invalid", "modes": unexpected_modes})
    recomputed_mode_reports: dict[str, dict[str, object]] = {}
    comparison_index: dict[str, dict[str, dict[str, object]]] = {}
    for mode in modes:
        mode_comparisons: list[dict[str, object]] = []
        mode_cases: dict[str, dict[str, object]] = {}
        stored_mode = stored_mode_reports.get(mode)
        if not isinstance(stored_mode, dict):
            errors.append({"reason": "stored-mode-report-missing", "mode": mode})
            stored_mode = {}
        stored_comparisons_value = stored_mode.get("comparisons", [])
        if not isinstance(stored_comparisons_value, list):
            errors.append({"reason": "stored-mode-comparisons-invalid", "mode": mode})
            stored_comparisons_value = []
        elif any(not isinstance(item, dict) for item in stored_comparisons_value):
            errors.append({"reason": "stored-mode-comparison-entry-invalid", "mode": mode})
        stored_comparisons: dict[str, dict[str, object]] = {}
        stored_comparison_ids: list[str] = []
        for item in stored_comparisons_value:
            if not isinstance(item, dict):
                errors.append({"reason": "stored-mode-comparison-entry-invalid", "mode": mode})
                continue
            raw_comparison_id = item.get("comparison_id")
            if not isinstance(raw_comparison_id, str) or not raw_comparison_id.strip():
                errors.append(
                    {
                        "reason": "stored-mode-comparison-id-invalid",
                        "mode": mode,
                        "comparison_id": raw_comparison_id,
                    }
                )
                continue
            comparison_id = raw_comparison_id
            if comparison_id in stored_comparisons:
                errors.append(
                    {
                        "reason": "stored-mode-comparison-duplicate",
                        "mode": mode,
                        "comparison_id": comparison_id,
                    }
                )
                continue
            stored_comparisons[comparison_id] = item
            stored_comparison_ids.append(comparison_id)
        expected_comparison_ids = [str(item["comparison_id"]) for item in comparisons]
        if set(stored_comparison_ids) != set(expected_comparison_ids):
            errors.append(
                {
                    "reason": "stored-mode-comparison-set-invalid",
                    "mode": mode,
                    "missing": sorted(set(expected_comparison_ids) - set(stored_comparison_ids)),
                    "unexpected": sorted(set(stored_comparison_ids) - set(expected_comparison_ids)),
                }
            )
        stored_cases = stored_mode.get("cases")
        if not isinstance(stored_cases, dict):
            errors.append({"reason": "stored-mode-cases-invalid", "mode": mode})
        elif any(not isinstance(item, dict) for item in stored_cases.values()):
            errors.append({"reason": "stored-mode-case-entry-invalid", "mode": mode})
        for comparison in comparisons:
            comparison_id = str(comparison["comparison_id"])
            left_case = str(comparison["left_case"])
            right_case = str(comparison["right_case"])
            left_values = observations[mode][comparison_id]["left"]
            right_values = observations[mode][comparison_id]["right"]
            left_volatile = observed_volatile_spans(left_values)[1] if left_values else []
            right_volatile = observed_volatile_spans(right_values)[1] if right_values else []
            left_key = f"{comparison_id}/left"
            right_key = f"{comparison_id}/right"
            left_case_report = analyze_case(left_key, left_values) if left_values else {
                "case_id": left_key,
                "observation_count": 0,
                "status": "no-observations",
            }
            right_case_report = analyze_case(right_key, right_values) if right_values else {
                "case_id": right_key,
                "observation_count": 0,
                "status": "no-observations",
            }
            segment_comparison = _segment_case_report(
                {"comparisons": [comparison]},
                {
                    left_case: segment_observations[mode][comparison_id]["left"],
                    right_case: segment_observations[mode][comparison_id]["right"],
                },
            )[0]
            pair_identities = {
                (batch, repeat): {
                    side: runs_by_slot[(mode, comparison_id, side, batch, repeat)]["run"]
                    for side in ("left", "right")
                    if (mode, comparison_id, side, batch, repeat) in runs_by_slot
                }
                for batch in range(1, batches + 1)
                for repeat in range(1, repeats + 1)
            }
            path_pairs = [
                pair for pair in pair_identities.values()
                if set(pair) == {"left", "right"}
            ]
            path_control = {
                "same_source_path": bool(path_pairs) and all(
                    pair["left"]["compile_identity"]["source_path"]
                    == pair["right"]["compile_identity"]["source_path"]
                    for pair in path_pairs
                ),
                "same_propath": bool(path_pairs) and all(
                    pair["left"]["compile_identity"]["propath"]
                    == pair["right"]["compile_identity"]["propath"]
                    for pair in path_pairs
                ),
                "distinct_process_cwd": bool(path_pairs) and all(
                    pair["left"]["compile_identity"]["process_cwd"]
                    != pair["right"]["compile_identity"]["process_cwd"]
                    for pair in path_pairs
                ),
                "source_hashes_differ": case_by_id[left_case]["source_sha256"]
                != case_by_id[right_case]["source_sha256"],
                "slot_count": len(path_pairs),
            }
            stable_delta = derive_stable_case_deltas(
                left_case,
                left_values,
                right_case,
                right_values,
                left_volatile,
                right_volatile,
                changed_axis=str(comparison["axis"]),
                comparison_id=comparison_id,
            )
            status = (
                "observed"
                if len(left_values) == batches * repeats and len(right_values) == batches * repeats
                else "inconclusive"
            )
            recomputed: dict[str, object] = {
                "comparison_id": comparison_id,
                "left_case": left_case,
                "right_case": right_case,
                "axis": comparison["axis"],
                "role": comparison["role"],
                "status": status,
                "path_control": path_control,
                "segment_comparison": segment_comparison,
            }
            if status == "observed":
                left_paths = artifact_paths[mode][comparison_id]["left"]
                right_paths = artifact_paths[mode][comparison_id]["right"]
                try:
                    diff = _json_shape(
                        _summarize_diff(
                            diff_r_code(left_paths[0], right_paths[0]),
                            left_case,
                            right_case,
                        )
                    )
                except (OSError, ValueError) as error:
                    errors.append({
                        "reason": "retained-diff-failed",
                        "mode": mode,
                        "comparison_id": comparison_id,
                        "detail": str(error),
                    })
                else:
                    recomputed.update(
                        {
                            "diff": diff,
                            "stable_delta": stable_delta,
                            "repeat_pair_hashes": {
                                "left": [
                                    item["run"].get("r_code_sha256")
                                    for item in (
                                        runs_by_slot[(mode, comparison_id, "left", batch, repeat)]
                                        for batch in range(1, batches + 1)
                                        for repeat in range(1, repeats + 1)
                                    )
                                ],
                                "right": [
                                    item["run"].get("r_code_sha256")
                                    for item in (
                                        runs_by_slot[(mode, comparison_id, "right", batch, repeat)]
                                        for batch in range(1, batches + 1)
                                        for repeat in range(1, repeats + 1)
                                    )
                                ],
                            },
                        }
                    )
            recomputed["cases"] = {
                left_key: {**left_case_report, "source_case_id": left_case, "role": comparison["role"]},
                right_key: {**right_case_report, "source_case_id": right_case, "role": comparison["role"]},
            }
            mode_cases.update(recomputed["cases"])
            stored = stored_comparisons.get(comparison_id)
            checks: dict[str, str] = {}
            if stored is None:
                errors.append({"reason": "stored-comparison-missing", "mode": mode, "comparison_id": comparison_id})
            else:
                for field in (
                    "comparison_id",
                    "left_case",
                    "right_case",
                    "axis",
                    "role",
                    "status",
                    "path_control",
                    "segment_comparison",
                    "diff",
                    "stable_delta",
                    "repeat_pair_hashes",
                ):
                    if field in recomputed:
                        checks[field] = "matched" if stored.get(field) == recomputed[field] else "mismatch"
                        if checks[field] == "mismatch":
                            errors.append({
                                "reason": "stored-analysis-mismatch",
                                "mode": mode,
                                "comparison_id": comparison_id,
                                "field": field,
                            })
            recomputed["stored_checks"] = checks
            mode_comparisons.append(recomputed)
            comparison_index.setdefault(comparison_id, {})[mode] = recomputed
        expected_profile = report.get("profiles", {}).get(mode)
        if stored_mode.get("profile") != expected_profile:
            errors.append({"reason": "stored-mode-profile-mismatch", "mode": mode})
        if stored_mode.get("cases") != mode_cases:
            errors.append({"reason": "stored-mode-cases-mismatch", "mode": mode})
        recomputed_mode_reports[mode] = {
            "profile": expected_profile,
            "cases": mode_cases,
            "comparisons": mode_comparisons,
        }

    cross_mode: list[dict[str, object]] = []
    for comparison in comparisons:
        comparison_id = str(comparison["comparison_id"])
        normal = comparison_index.get(comparison_id, {}).get("normal")
        minimum = comparison_index.get(comparison_id, {}).get("min-size")
        normal_delta = normal.get("stable_delta") if isinstance(normal, dict) else None
        minimum_delta = minimum.get("stable_delta") if isinstance(minimum, dict) else None
        survival = _matrix_mode_survival(normal_delta, minimum_delta)
        cross_mode.append({
            "comparison_id": comparison_id,
            "axis": comparison["axis"],
            "mode_survival": survival,
            "signature_occurrences": _matrix_signature_occurrences(
                comparison_id=comparison_id,
                normal=normal,
                minimum=minimum,
                runs_by_slot=runs_by_slot,
                batches=batches,
                repeats=repeats,
            ),
        })

    finding_status = (
        "candidate-survives-both-modes"
        if not errors and cross_mode and all(
            item["mode_survival"].get("candidate_status") == "survives"
            for item in cross_mode
        )
        else "inconclusive"
    )
    complete = not errors
    return {
        "format": "progress-r-retained-assign-instruction-path-matrix-analysis-v1",
        "result_class": "metadata",
        "status": "complete" if complete else "inconclusive",
        "complete": complete,
        "finding_status": finding_status,
        "claim": "Retained-byte differential reanalysis only; no opcode or source reconstruction claimed.",
        "not_claimed": [
            "literal-pool boundaries",
            "instruction boundaries",
            "opcode decoding",
            "operand semantics",
            "procedure-body recovery",
            "functional decompilation",
        ],
        "source_report": source_report,
        "artifact_root": str(artifact_root.resolve()),
        "validation": validation,
        "observations": {
            "expected": len(modes) * len(comparisons) * batches * repeats * 2,
            "loaded": len(runs_by_slot),
            "modes": modes,
            "batches": batches,
            "repeats_per_batch": repeats,
        },
        "mode_reports": recomputed_mode_reports,
        "cross_mode": cross_mode,
        "errors": errors,
    }


def revalidate_retained_assign_report(
    report_path: Path,
    *,
    artifact_root: Path | None = None,
) -> dict[str, object]:
    """Verify retained files and recompute stored ASSIGN comparisons."""
    report_path = report_path.resolve()
    report_data = report_path.read_bytes()
    report = json.loads(report_data.decode("utf-8"))
    if not isinstance(report, dict) or not isinstance(report.get("runs"), list):
        raise ValueError("report must contain a runs list")
    if artifact_root is None:
        suffix = "-report.json"
        if not report_path.name.endswith(suffix):
            raise ValueError("artifact root required when report name does not end with -report.json")
        artifact_root = report_path.with_name(report_path.name[: -len(suffix)])
    artifact_root = artifact_root.resolve()
    if not artifact_root.is_dir():
        raise ValueError(f"retained artifact root is not a directory: {artifact_root}")

    errors: list[dict[str, object]] = []
    contract = _declared_observation_contract(report)
    contract_available = contract.get("available") is True
    contract_invalid = (
        not contract_available and contract.get("reason") != "not-declared"
    )
    if contract_invalid:
        errors.append(
            {
                "label": "matrix",
                "reason": "declared-slot-contract-invalid",
                "detail": contract.get("reason"),
            }
        )
    expected_slots = (
        contract.get("expected_slots", set()) if contract_available else set()
    )
    seen_slots: set[tuple[str, str, int, int]] = set()
    admitted_slots: set[tuple[str, str, int, int]] = set()
    raw_observations: dict[str, dict[str, list[bytes]]] = {}
    segment_observations: dict[str, dict[str, list[dict[str, bytes]]]] = {}
    observation_contexts: dict[str, dict[str, list[dict[str, object]]]] = {}
    mode_counts: Counter[str] = Counter()
    segment_statuses: Counter[str] = Counter()
    range_observations: dict[str, dict[str, list[list[dict[str, object]]]]] = {}
    sidecar_expected = 0
    sidecar_checked = 0
    admitted_observation_count = 0
    compatibility_policy = "exact"

    for index, run in enumerate(report["runs"]):
        label = f"run[{index}]"
        if not isinstance(run, dict):
            errors.append({"label": label, "reason": "run-is-not-an-object"})
            continue
        slot_id = run.get("slot_id", label)
        label = str(slot_id)
        mode = run.get("mode")
        case_id = run.get("case_id")
        if not isinstance(mode, str) or not isinstance(case_id, str):
            errors.append({"label": label, "reason": "missing-mode-or-case-id"})
            continue
        run_valid = not contract_invalid
        slot_key: tuple[str, str, int, int] | None = None
        if contract_available:
            batch = run.get("batch")
            repeat = run.get("repeat")
            if (
                not isinstance(batch, int)
                or isinstance(batch, bool)
                or not isinstance(repeat, int)
                or isinstance(repeat, bool)
            ):
                errors.append({"label": label, "reason": "declared-slot-coordinates-invalid"})
                run_valid = False
            else:
                slot_key = (mode, case_id, batch, repeat)
                if slot_key not in expected_slots:
                    errors.append(
                        {
                            "label": label,
                            "reason": "declared-slot-unexpected",
                            "slot": list(slot_key),
                        }
                    )
                    run_valid = False
                if slot_key in seen_slots:
                    errors.append(
                        {
                            "label": label,
                            "reason": "declared-slot-duplicate",
                            "slot": list(slot_key),
                        }
                    )
                    run_valid = False
                seen_slots.add(slot_key)
                expected_slot_id = (
                    f"{mode}/batch-{batch}/repeat-{repeat}/{case_id}"
                )
                if run.get("slot_id") != expected_slot_id:
                    errors.append(
                        {
                            "label": label,
                            "reason": "declared-slot-id-mismatch",
                            "expected": expected_slot_id,
                            "actual": run.get("slot_id"),
                        }
                    )
                    run_valid = False
        mode_counts[mode] += 1
        raw_observations.setdefault(mode, {}).setdefault(case_id, [])
        segment_observations.setdefault(mode, {}).setdefault(case_id, [])
        observation_contexts.setdefault(mode, {}).setdefault(case_id, [])
        range_observations.setdefault(mode, {}).setdefault(case_id, [])
        artifacts = run.get("artifacts")
        if not isinstance(artifacts, dict) or artifacts.get("status") != "retained":
            errors.append({"label": label, "reason": "artifacts-not-retained"})
            continue
        r_code = artifacts.get("r_code")
        try:
            r_code_path = _resolve_retained_path(
                artifact_root,
                r_code.get("path") if isinstance(r_code, dict) else None,
            )
        except (TypeError, ValueError) as error:
            errors.append({"label": label, "reason": str(error)})
            continue
        try:
            data = r_code_path.read_bytes()
        except OSError as error:
            errors.append({"label": label, "reason": "r-code-read-failed", "detail": str(error)})
            continue
        identity_errors = _identity_errors(label=label, data=data, expected=r_code)
        errors.extend(identity_errors)
        if identity_errors:
            run_valid = False
        for expected_key in ("r_code_size", "r_code_sha256"):
            expected_value = run.get(expected_key)
            actual_value = len(data) if expected_key == "r_code_size" else sha256(data).hexdigest()
            if expected_value is not None and expected_value != actual_value:
                errors.append(
                    {
                        "label": label,
                        "reason": f"{expected_key}-mismatch",
                        "expected": expected_value,
                        "actual": actual_value,
                    }
                )
                run_valid = False
        try:
            actual_evidence = segment_byte_evidence(data)
        except (OSError, ValueError) as error:
            errors.append({"label": label, "reason": "segment-evidence-failed", "detail": str(error)})
            continue
        segment_statuses[str(actual_evidence.get("status"))] += 1
        expected_evidence = run.get("segment_evidence")
        if not isinstance(expected_evidence, dict):
            nested = artifacts.get("segment_evidence")
            expected_evidence = nested if isinstance(nested, dict) else None
        if not isinstance(expected_evidence, dict):
            errors.append({"label": label, "reason": "stored-segment-evidence-missing"})
            run_valid = False
        else:
            if not _contains_provenance_field(expected_evidence):
                compatibility_policy = "legacy-report-omits-provenance-fields"
                expected_compare = _strip_added_provenance(expected_evidence)
                actual_compare = _strip_added_provenance(_json_shape(actual_evidence))
            else:
                expected_compare = expected_evidence
                actual_compare = _json_shape(actual_evidence)
            if actual_compare != expected_compare:
                errors.append({"label": label, "reason": "segment-evidence-mismatch"})
                run_valid = False

        sidecars = artifacts.get("sidecars")
        if not isinstance(sidecars, dict):
            errors.append({"label": label, "reason": "sidecar-record-missing"})
            run_valid = False
            continue
        for sidecar_name, item in sidecars.items():
            sidecar_expected += 1
            if not isinstance(item, dict) or item.get("status") == "unavailable":
                errors.append(
                    {"label": label, "reason": "sidecar-unavailable", "sidecar": sidecar_name}
                )
                run_valid = False
                continue
            try:
                sidecar_path = _resolve_retained_path(artifact_root, item.get("path"))
                sidecar_data = sidecar_path.read_bytes()
            except (OSError, TypeError, ValueError) as error:
                errors.append(
                    {
                        "label": label,
                        "reason": "sidecar-read-failed",
                        "sidecar": sidecar_name,
                        "detail": str(error),
                    }
                )
                run_valid = False
                continue
            sidecar_checked += 1
            sidecar_errors = _identity_errors(
                label=f"{label}:{sidecar_name}",
                data=sidecar_data,
                expected=item,
            )
            errors.extend(sidecar_errors)
            if sidecar_errors:
                run_valid = False

        if run_valid:
            ranges = actual_evidence.get("ranges", [])
            if actual_evidence.get("status") != "observed" or not isinstance(ranges, list):
                errors.append({"label": label, "reason": "segment-evidence-not-admitted"})
                run_valid = False
            else:
                slices: dict[str, bytes] = {}
                valid_ranges = True
                for item in ranges:
                    if not isinstance(item, dict):
                        valid_ranges = False
                        break
                    range_id = item.get("range_id")
                    range_start = item.get("offset")
                    range_end = item.get("end_exclusive")
                    if (
                        not isinstance(range_id, str)
                        or not range_id
                        or range_id in slices
                        or not isinstance(range_start, int)
                        or isinstance(range_start, bool)
                        or not isinstance(range_end, int)
                        or isinstance(range_end, bool)
                        or range_start < 0
                        or range_end <= range_start
                        or range_end > len(data)
                    ):
                        valid_ranges = False
                        break
                    slices[range_id] = data[range_start:range_end]
                if not valid_ranges or len(slices) != len(ranges):
                    errors.append({"label": label, "reason": "segment-range-not-admitted"})
                    run_valid = False
                else:
                    raw_observations[mode][case_id].append(data)
                    segment_observations[mode][case_id].append(slices)
                    observation_contexts[mode][case_id].append(
                        {
                            "slot_id": run.get("slot_id", label),
                            "mode": mode,
                            "case_id": case_id,
                            "batch": run.get("batch"),
                            "repeat": run.get("repeat"),
                            "r_code": {
                                "path": r_code.get("path") if isinstance(r_code, dict) else None,
                                "size": len(data),
                                "sha256": sha256(data).hexdigest(),
                            },
                        }
                    )
                    range_observations[mode][case_id].append(
                        [item for item in ranges if isinstance(item, dict)]
                    )
                    admitted_observation_count += 1
                    if contract_available and slot_key is not None:
                        admitted_slots.add(slot_key)

    if contract_available:
        missing_slots = sorted(expected_slots - seen_slots)
        if missing_slots:
            errors.append(
                {
                    "label": "matrix",
                    "reason": "declared-slots-missing",
                    "count": len(missing_slots),
                    "slots": [list(slot) for slot in missing_slots],
                }
            )
        not_admitted_slots = sorted(expected_slots - admitted_slots)
        if not_admitted_slots:
            errors.append(
                {
                    "label": "matrix",
                    "reason": "declared-slots-not-admitted",
                    "count": len(not_admitted_slots),
                    "slots": [list(slot) for slot in not_admitted_slots],
                }
            )

    manifest = report.get("manifest")
    if not isinstance(manifest, dict):
        manifest = {"cases": [], "comparisons": []}
    mode_reports = report.get("mode_reports")
    if not isinstance(mode_reports, dict):
        mode_reports = {}
    analysis: dict[str, object] = {}
    comparison_checks: dict[str, object] = {}
    recomputed_mode_reports: dict[str, dict[str, object]] = {}
    for mode in sorted(raw_observations):
        cases, deltas = _instruction_case_report(manifest, raw_observations[mode])
        segment_deltas = _segment_case_report(manifest, segment_observations[mode])
        stored = mode_reports.get(mode)
        if not isinstance(stored, dict):
            errors.append({"label": mode, "reason": "stored-mode-report-missing"})
            stored = {}
        case_match = stored.get("case_deltas") == deltas
        segment_match = stored.get("segment_case_deltas") == segment_deltas
        comparison_checks[mode] = {
            "case_deltas": "matched" if case_match else "mismatch",
            "segment_case_deltas": "matched" if segment_match else "mismatch",
        }
        if not case_match:
            errors.append({"label": mode, "reason": "case-delta-mismatch"})
        if not segment_match:
            errors.append({"label": mode, "reason": "segment-case-delta-mismatch"})
        recomputed_mode_reports[mode] = {
            **stored,
            "cases": cases,
            "case_deltas": deltas,
            "segment_case_deltas": segment_deltas,
        }
        analysis[mode] = {
            "global": _delta_summary(deltas),
            "segment_local": _segment_delta_summary(segment_deltas),
            "case_count": len(cases),
        }

    hypothesis_summary = _hypothesis_summary(
        report,
        manifest,
        raw_observations,
        range_observations,
        recomputed_mode_reports,
        observation_contexts=observation_contexts,
        required_observations_by_case=(
            contract.get("required_observations_by_case")
            if contract_available
            else None
        ),
    )

    complete = not errors and bool(report["runs"])
    return {
        "format": "progress-r-retained-assign-revalidation-v1",
        "result_class": "metadata",
        "claim": "Retained R-code and sidecar identity plus reproducible ASSIGN differential reanalysis; no opcode or source reconstruction claimed.",
        "source_report": {
            "path": str(report_path),
            "size": len(report_data),
            "sha256": sha256(report_data).hexdigest(),
        },
        "artifact_root": str(artifact_root),
        "compatibility_policy": compatibility_policy,
        "runs": {
            "expected": (
                contract.get("expected_run_count")
                if contract_available
                else len(report["runs"])
            ),
            "checked": sum(mode_counts.values()),
            "admitted": admitted_observation_count,
            "modes": dict(sorted(mode_counts.items())),
        },
        "sidecars": {"expected": sidecar_expected, "checked": sidecar_checked},
        "segment_evidence": {"statuses": dict(sorted(segment_statuses.items()))},
        "comparison_checks": comparison_checks,
        "analysis": analysis,
        "hypothesis": hypothesis_summary,
        "errors": errors,
        "complete": complete,
    }
