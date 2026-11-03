"""Revalidate retained OpenEdge experiment artifacts without recompilation."""

from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from .assign_instruction_hypothesis import analyze_assign_instruction_report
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


def _candidate_location(
    field: dict[str, object],
    manifest: dict[str, object],
    range_observations: dict[str, dict[str, list[list[dict[str, object]]]]],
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
    start = span.get("left_start")
    end = span.get("left_end_exclusive")
    mode = field.get("mode")
    left_case = comparison.get("left_case")
    if not isinstance(start, int) or not isinstance(end, int):
        return {"status": "unknown", "reason": "candidate-span-invalid"}
    observations = range_observations.get(str(mode), {}).get(str(left_case), [])
    if not observations:
        return {
            "status": "unknown",
            "reason": "candidate-range-observations-missing",
            "span": {"start": start, "end_exclusive": end},
        }
    matches_by_observation = [
        [
            item
            for item in ranges
            if isinstance(item, dict)
            and isinstance(item.get("offset"), int)
            and isinstance(item.get("end_exclusive"), int)
            and item["offset"] <= start
            and (start == end or end <= item["end_exclusive"])
        ]
        for ranges in observations
    ]
    match_counts = [len(matches) for matches in matches_by_observation]
    if any(count != 1 for count in match_counts):
        return {
            "status": "uncovered" if not any(match_counts) else "ambiguous",
            "reason": "candidate-range-coverage-disagrees-across-observations",
            "span": {"start": start, "end_exclusive": end},
            "observation_match_counts": match_counts,
        }
    matches = [matches[0] for matches in matches_by_observation]
    signatures = {
        (
            match.get("range_id"),
            match.get("kind"),
            match.get("source"),
            match.get("offset"),
            match.get("end_exclusive"),
        )
        for match in matches
    }
    if len(signatures) != 1:
        return {
            "status": "ambiguous",
            "reason": "candidate-range-identity-disagrees-across-observations",
            "span": {"start": start, "end_exclusive": end},
            "observations": [
                {
                    "range_id": match.get("range_id"),
                    "kind": match.get("kind"),
                    "source": match.get("source"),
                    "offset": match.get("offset"),
                    "end_exclusive": match.get("end_exclusive"),
                }
                for match in matches
            ],
        }
    match = matches[0]
    return {
        "status": "covered",
        "span": {"start": start, "end_exclusive": end},
        "observation_count": len(matches),
        "range_id": match.get("range_id"),
        "kind": match.get("kind"),
        "source": match.get("source"),
        "range_offset": match.get("offset"),
        "range_end_exclusive": match.get("end_exclusive"),
    }


def _hypothesis_summary(
    report: dict[str, object],
    manifest: dict[str, object],
    range_observations: dict[str, dict[str, list[list[dict[str, object]]]]],
    recomputed_mode_reports: dict[str, dict[str, object]],
) -> dict[str, object]:
    analysis_report = {**report, "mode_reports": recomputed_mode_reports}
    hypothesis = analyze_assign_instruction_report(analysis_report)
    fields: list[dict[str, object]] = []
    location_counts: Counter[str] = Counter()
    for field in hypothesis.get("supported_candidate_fields", []):
        if not isinstance(field, dict):
            continue
        location = _candidate_location(field, manifest, range_observations)
        bucket = str(location.get("range_id", location.get("status", "unknown")))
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
        item for item in fields if item["location"].get("range_id") == "directory:1"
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
    raw_observations: dict[str, dict[str, list[bytes]]] = {}
    segment_observations: dict[str, dict[str, list[dict[str, bytes]]]] = {}
    mode_counts: Counter[str] = Counter()
    segment_statuses: Counter[str] = Counter()
    range_observations: dict[str, dict[str, list[list[dict[str, object]]]]] = {}
    sidecar_expected = 0
    sidecar_checked = 0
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
        mode_counts[mode] += 1
        raw_observations.setdefault(mode, {}).setdefault(case_id, [])
        segment_observations.setdefault(mode, {}).setdefault(case_id, [])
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
        errors.extend(_identity_errors(label=label, data=data, expected=r_code))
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
        if actual_evidence.get("status") == "observed":
            ranges = actual_evidence.get("ranges", [])
            if isinstance(ranges, list):
                slices = {
                    item["range_id"]: data[item["offset"] : item["end_exclusive"]]
                    for item in ranges
                    if isinstance(item, dict)
                    and isinstance(item.get("range_id"), str)
                    and isinstance(item.get("offset"), int)
                    and isinstance(item.get("end_exclusive"), int)
                }
                raw_observations[mode][case_id].append(data)
                segment_observations[mode][case_id].append(slices)
                range_observations[mode][case_id].append(
                    [item for item in ranges if isinstance(item, dict)]
                )

        sidecars = artifacts.get("sidecars")
        if not isinstance(sidecars, dict):
            errors.append({"label": label, "reason": "sidecar-record-missing"})
            continue
        for sidecar_name, item in sidecars.items():
            sidecar_expected += 1
            if not isinstance(item, dict) or item.get("status") == "unavailable":
                errors.append(
                    {"label": label, "reason": "sidecar-unavailable", "sidecar": sidecar_name}
                )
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
                continue
            sidecar_checked += 1
            errors.extend(
                _identity_errors(
                    label=f"{label}:{sidecar_name}",
                    data=sidecar_data,
                    expected=item,
                )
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
        range_observations,
        recomputed_mode_reports,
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
            "expected": len(report["runs"]),
            "checked": sum(mode_counts.values()),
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
