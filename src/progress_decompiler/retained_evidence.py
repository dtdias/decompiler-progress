"""Revalidate retained OpenEdge experiment artifacts without recompilation."""

from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from .assign_instruction_hypothesis import analyze_assign_instruction_report, locate_frame
from .openedge import _instruction_case_report, _segment_case_report
from .segments import segment_byte_evidence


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
