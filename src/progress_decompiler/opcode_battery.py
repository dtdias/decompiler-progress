"""Analyze retained controlled compiler pairs without executing R-code."""

from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from .retained_evidence import _identity_errors, _json_shape, _resolve_retained_path
from .segments import segment_byte_evidence
from .stability import derive_stable_case_deltas, observed_volatile_spans


EXPECTED_REPEATS = 2
FREEZE_FORMAT = "progress-r-opcode-candidate-freeze-v2"
VALIDATION_FORMAT = "progress-r-opcode-holdout-validation-v2"
MIN_REQUIRED_HOLDOUT_CONTROLS = 1


def _range_inventory(evidence: dict[str, object]) -> list[dict[str, object]]:
    ranges = evidence.get("ranges")
    if not isinstance(ranges, list):
        return []
    return [
        {
            key: item.get(key)
            for key in ("range_id", "offset", "end_exclusive", "size", "kind", "source")
        }
        for item in ranges
        if isinstance(item, dict)
    ]


def _inventory_signature(inventory: list[dict[str, object]]) -> str:
    return json.dumps(
        sorted(
            inventory,
            key=lambda item: (
                str(item.get("range_id")),
                item.get("offset") if isinstance(item.get("offset"), int) else -1,
            ),
        ),
        sort_keys=True,
        separators=(",", ":"),
    )


def _segment_slices(data: bytes, evidence: dict[str, object]) -> dict[str, bytes]:
    ranges = evidence.get("ranges")
    if not isinstance(ranges, list):
        return {}
    return {
        item["range_id"]: data[item["offset"] : item["end_exclusive"]]
        for item in ranges
        if isinstance(item, dict)
        and isinstance(item.get("range_id"), str)
        and isinstance(item.get("offset"), int)
        and isinstance(item.get("end_exclusive"), int)
    }


def _compact_delta(delta: dict[str, object]) -> dict[str, object]:
    candidates = delta.get("candidates")
    compact_candidates: list[dict[str, object]] = []
    if isinstance(candidates, list):
        for candidate in candidates:
            if not isinstance(candidate, dict):
                continue
            compact_candidates.append(
                {
                    key: candidate.get(key)
                    for key in (
                        "left_span",
                        "right_span",
                        "removed_hex",
                        "added_hex",
                        "anchor",
                    )
                    if key in candidate
                }
            )
    return {
        "classification": delta.get("classification"),
        "cross_pair_support": delta.get("cross_pair_support"),
        "required_cross_pair_support": delta.get("required_cross_pair_support"),
        "evaluated_cross_pairs": delta.get("evaluated_cross_pairs"),
        "stable_delta_span_count": len(delta.get("stable_delta_spans", []))
        if isinstance(delta.get("stable_delta_spans"), list)
        else 0,
        "candidate_count": len(compact_candidates),
        "candidates": compact_candidates,
    }


def _file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _canonical_sha256(value: object) -> str:
    return sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def _manifest_fingerprint(manifest: object) -> dict[str, object]:
    if not isinstance(manifest, dict) or not isinstance(manifest.get("experiments"), list):
        raise ValueError("controlled experiment manifest is missing")
    identifiers: list[str] = []
    source_hashes: list[str] = []
    for index, item in enumerate(manifest["experiments"]):
        if not isinstance(item, dict) or not isinstance(item.get("identifier"), str):
            raise ValueError(f"controlled experiment manifest entry {index} is invalid")
        identifiers.append(item["identifier"])
        for side in ("baseline", "variant"):
            source_hash = item.get(f"{side}_sha256")
            source_path = item.get(f"{side}_source")
            if not isinstance(source_hash, str) or not isinstance(source_path, str):
                raise ValueError(f"controlled experiment manifest entry {index} lacks {side} identity")
            source_hashes.append(source_hash)
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("controlled experiment manifest contains duplicate identifiers")
    return {
        "format": manifest.get("format"),
        "source_encoding": manifest.get("source_encoding"),
        "fixed_control_procedure": manifest.get("fixed_control_procedure"),
        "identifiers": identifiers,
        "source_hashes": sorted(source_hashes),
        "sha256": _canonical_sha256(manifest),
    }


def _validate_manifest_sources(
    manifest: object,
    root: Path,
    *,
    label: str,
) -> list[dict[str, object]]:
    errors: list[dict[str, object]] = []
    if not isinstance(manifest, dict) or not isinstance(manifest.get("experiments"), list):
        return [{"label": label, "reason": "controlled-experiment-manifest-missing"}]
    for index, item in enumerate(manifest["experiments"]):
        if not isinstance(item, dict):
            continue
        for side in ("baseline", "variant"):
            relative_path = item.get(f"{side}_source")
            expected_sha256 = item.get(f"{side}_sha256")
            try:
                path = _resolve_retained_path(root, relative_path)
                data = path.read_bytes()
            except (OSError, TypeError, ValueError) as error:
                errors.append(
                    {
                        "label": label,
                        "entry": index,
                        "side": side,
                        "reason": "controlled-source-read-failed",
                        "detail": str(error),
                    }
                )
                continue
            actual_sha256 = sha256(data).hexdigest()
            if actual_sha256 != expected_sha256:
                errors.append(
                    {
                        "label": label,
                        "entry": index,
                        "side": side,
                        "reason": "controlled-source-hash-mismatch",
                        "expected": expected_sha256,
                        "actual": actual_sha256,
                    }
                )
    return errors


def _load_json_identity(
    identity: object,
    *,
    label: str,
) -> tuple[bytes | None, dict[str, object] | None, list[dict[str, object]]]:
    errors: list[dict[str, object]] = []
    if not isinstance(identity, dict):
        return None, None, [{"label": label, "reason": "json-identity-missing"}]
    path_value = identity.get("path")
    if not isinstance(path_value, str):
        return None, None, [{"label": label, "reason": "json-identity-path-missing"}]
    path = Path(path_value)
    try:
        data = path.read_bytes()
    except OSError as error:
        return None, None, [{"label": label, "reason": "json-identity-read-failed", "detail": str(error)}]
    actual_size = len(data)
    actual_sha256 = sha256(data).hexdigest()
    if identity.get("size") != actual_size:
        errors.append(
            {
                "label": label,
                "reason": "json-identity-size-mismatch",
                "expected": identity.get("size"),
                "actual": actual_size,
            }
        )
    if identity.get("sha256") != actual_sha256:
        errors.append(
            {
                "label": label,
                "reason": "json-identity-hash-mismatch",
                "expected": identity.get("sha256"),
                "actual": actual_sha256,
            }
        )
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        errors.append({"label": label, "reason": "json-parse-failed", "detail": str(error)})
        return data, None, errors
    if not isinstance(value, dict):
        errors.append({"label": label, "reason": "json-root-is-not-object"})
        return data, None, errors
    return data, value, errors


def _action_code_candidates(analysis: dict[str, object]) -> list[dict[str, object]]:
    candidates: list[dict[str, object]] = []
    experiments = analysis.get("experiments")
    if not isinstance(experiments, list):
        return candidates
    for experiment in experiments:
        if not isinstance(experiment, dict):
            continue
        comparison = experiment.get("comparison")
        if not isinstance(comparison, dict):
            continue
        segments = comparison.get("segments")
        if not isinstance(segments, list):
            continue
        for segment in segments:
            if not isinstance(segment, dict) or segment.get("range_id") != "directory:1":
                continue
            segment_candidates = segment.get("candidates")
            if not isinstance(segment_candidates, list):
                continue
            for candidate in segment_candidates:
                if not isinstance(candidate, dict):
                    continue
                anchor = candidate.get("anchor")
                if not isinstance(anchor, dict):
                    continue
                if anchor.get("status") != "unique" or anchor.get("all_observations_unique") is not True:
                    continue
                candidates.append(
                    {
                        "experiment_identifier": experiment.get("identifier"),
                        "construct": experiment.get("construct"),
                        "range_id": segment.get("range_id"),
                        "candidate": candidate,
                    }
                )
    return candidates


def _candidate_identity(candidate_record: object) -> dict[str, object] | None:
    if not isinstance(candidate_record, dict) or not isinstance(candidate_record.get("candidate"), dict):
        return None
    return {
        "range_id": candidate_record.get("range_id"),
        "candidate": candidate_record["candidate"],
    }


def freeze_opcode_candidate(
    analysis_path: Path,
    *,
    holdout_identifier: str = "repeat_loop_holdout",
    control_identifiers: tuple[str, ...] = (
        "comment_control_holdout",
        "procedure_name_control_holdout",
    ),
) -> dict[str, object]:
    """Freeze one observed action-code candidate before holdout compilation."""
    analysis_path = analysis_path.resolve()
    analysis_data = analysis_path.read_bytes()
    analysis = json.loads(analysis_data.decode("utf-8"))
    if not isinstance(analysis, dict) or analysis.get("format") != "progress-r-opcode-battery-analysis-v1":
        raise ValueError("analysis is not an opcode battery analysis")
    if analysis.get("complete") is not True:
        raise ValueError("cannot freeze an incomplete opcode battery analysis")
    candidates = _action_code_candidates(analysis)
    summary = analysis.get("summary")
    action_code_candidate_count = (
        summary.get("action_code_candidate_count")
        if isinstance(summary, dict)
        else None
    )
    if len(candidates) != 1 or action_code_candidate_count != 1:
        raise ValueError("analysis must contain exactly one unique action-code candidate")
    source_report = analysis.get("source_report")
    if not isinstance(source_report, dict):
        raise ValueError("analysis source report identity is missing")
    source_report_path = source_report.get("path")
    if not isinstance(source_report_path, str):
        raise ValueError("analysis source report path is missing")
    toolchain: dict[str, object] = {}
    source_report_file = Path(source_report_path)
    if not source_report_file.is_file():
        raise ValueError("analysis source report is unavailable")
    source_report_bytes = source_report_file.read_bytes()
    if source_report.get("size") != len(source_report_bytes):
        raise ValueError("analysis source report size changed")
    if source_report.get("sha256") != sha256(source_report_bytes).hexdigest():
        raise ValueError("analysis source report hash changed")
    source_report_data = json.loads(source_report_bytes.decode("utf-8"))
    if not isinstance(source_report_data, dict) or not isinstance(source_report_data.get("openedge"), dict):
        raise ValueError("analysis source report toolchain identity is missing")
    source_manifest = _manifest_fingerprint(source_report_data.get("manifest"))
    artifact_root_value = analysis.get("artifact_root")
    if not isinstance(artifact_root_value, str) or not Path(artifact_root_value).is_dir():
        raise ValueError("analysis artifact root is unavailable")
    manifest_errors = _validate_manifest_sources(
        source_report_data.get("manifest"),
        Path(artifact_root_value),
        label="derivation",
    )
    if manifest_errors:
        raise ValueError(f"analysis source manifest is invalid: {manifest_errors[0]['reason']}")
    toolchain = dict(source_report_data["openedge"])
    executable = toolchain.get("executable")
    if not isinstance(executable, str) or not Path(executable).is_file():
        raise ValueError("analysis compiler executable is unavailable")
    toolchain["executable_sha256"] = _file_sha256(Path(executable))
    selected = candidates[0]
    return {
        "format": FREEZE_FORMAT,
        "result_class": "metadata",
        "claim": "Frozen action-code byte candidate; no opcode or operand semantics claimed.",
        "derivation": {
            "analysis_path": str(analysis_path),
            "analysis_size": len(analysis_data),
            "analysis_sha256": sha256(analysis_data).hexdigest(),
            "source_report": source_report,
            "artifact_root": artifact_root_value,
            "manifest": source_manifest,
            "expected_repeats": analysis.get("expected_repeats", EXPECTED_REPEATS),
            "toolchain": toolchain,
        },
        "candidate": selected,
        "holdout_plan": {
            "target_experiment_identifier": holdout_identifier,
            "control_experiment_identifiers": list(control_identifiers),
        },
    }


def validate_opcode_holdout(
    rule_path: Path,
    holdout_analysis_path: Path,
    *,
    expected_rule_sha256: str | None = None,
) -> dict[str, object]:
    """Check a frozen candidate against disjoint target and control pairs."""
    rule_path = rule_path.resolve()
    holdout_analysis_path = holdout_analysis_path.resolve()
    rule_data = rule_path.read_bytes()
    holdout_data = holdout_analysis_path.read_bytes()
    rule = json.loads(rule_data.decode("utf-8"))
    analysis = json.loads(holdout_data.decode("utf-8"))
    errors: list[dict[str, object]] = []
    actual_rule_sha256 = sha256(rule_data).hexdigest()
    if not isinstance(expected_rule_sha256, str) or not expected_rule_sha256:
        errors.append({"reason": "rule-sha256-not-pinned"})
    elif expected_rule_sha256.lower() != actual_rule_sha256:
        errors.append(
            {
                "reason": "rule-sha256-mismatch",
                "expected": expected_rule_sha256,
                "actual": actual_rule_sha256,
            }
        )
    if not isinstance(rule, dict) or rule.get("format") != FREEZE_FORMAT:
        errors.append({"reason": "invalid-freeze-format"})
        rule = {}
    if not isinstance(analysis, dict) or analysis.get("format") != "progress-r-opcode-battery-analysis-v1":
        errors.append({"reason": "invalid-holdout-analysis-format"})
        analysis = {}
    if analysis.get("complete") is not True:
        errors.append({"reason": "holdout-analysis-incomplete"})
    derivation = rule.get("derivation") if isinstance(rule, dict) else None
    derivation_toolchain = derivation.get("toolchain") if isinstance(derivation, dict) else None
    derivation_analysis: dict[str, object] | None = None
    derivation_source_report: dict[str, object] | None = None
    holdout_source_report_data: dict[str, object] | None = None
    derivation_manifest: dict[str, object] | None = None
    holdout_manifest: dict[str, object] | None = None

    if isinstance(derivation, dict):
        derivation_analysis_identity = {
            "path": derivation.get("analysis_path"),
            "size": derivation.get("analysis_size"),
            "sha256": derivation.get("analysis_sha256"),
        }
        _, derivation_analysis, identity_errors = _load_json_identity(
            derivation_analysis_identity,
            label="derivation-analysis",
        )
        errors.extend(identity_errors)
        derivation_source_report_identity = derivation.get("source_report")
        _, derivation_source_report, identity_errors = _load_json_identity(
            derivation_source_report_identity,
            label="derivation-source-report",
        )
        errors.extend(identity_errors)
    else:
        errors.append({"reason": "derivation-missing"})

    holdout_source_report_identity = analysis.get("source_report") if isinstance(analysis, dict) else None
    _, holdout_source_report_data, identity_errors = _load_json_identity(
        holdout_source_report_identity,
        label="holdout-source-report",
    )
    errors.extend(identity_errors)

    if derivation_analysis is not None:
        if derivation_analysis.get("format") != "progress-r-opcode-battery-analysis-v1":
            errors.append({"reason": "derivation-analysis-format-mismatch"})
        if derivation_analysis.get("complete") is not True:
            errors.append({"reason": "derivation-analysis-incomplete"})
        if derivation_analysis.get("source_report") != derivation.get("source_report"):
            errors.append({"reason": "derivation-analysis-source-report-mismatch"})
        if derivation_analysis.get("artifact_root") != derivation.get("artifact_root"):
            errors.append({"reason": "derivation-analysis-artifact-root-mismatch"})

    derivation_root_value = derivation.get("artifact_root") if isinstance(derivation, dict) else None
    holdout_root_value = analysis.get("artifact_root") if isinstance(analysis, dict) else None
    if not isinstance(derivation_root_value, str) or not Path(derivation_root_value).is_dir():
        errors.append({"reason": "derivation-artifact-root-missing"})
    if not isinstance(holdout_root_value, str) or not Path(holdout_root_value).is_dir():
        errors.append({"reason": "holdout-artifact-root-missing"})
    if isinstance(derivation_root_value, str) and isinstance(holdout_root_value, str):
        if Path(derivation_root_value).resolve() == Path(holdout_root_value).resolve():
            errors.append({"reason": "derivation-and-holdout-artifact-root-reused"})

    expected_repeats = derivation.get("expected_repeats") if isinstance(derivation, dict) else None
    if not isinstance(expected_repeats, int) or expected_repeats < 1:
        errors.append({"reason": "derivation-repeat-profile-missing"})
    elif isinstance(derivation_root_value, str) and derivation_source_report is not None:
        try:
            derivation_source_report_path = derivation.get("source_report", {}).get("path")
            if not isinstance(derivation_source_report_path, str):
                raise ValueError("derivation source report path is missing")
            recomputed_derivation = analyze_retained_openedge_report(
                Path(derivation_source_report_path),
                artifact_root=Path(derivation_root_value),
                expected_repeats=expected_repeats,
            )
        except (AttributeError, KeyError, OSError, TypeError, ValueError) as error:
            errors.append({"reason": "derivation-analysis-recompute-failed", "detail": str(error)})
        else:
            if derivation_analysis is None or recomputed_derivation != derivation_analysis:
                errors.append({"reason": "derivation-analysis-recompute-mismatch"})
    if isinstance(holdout_root_value, str) and holdout_source_report_data is not None:
        try:
            holdout_source_report_path = analysis.get("source_report", {}).get("path")
            if not isinstance(holdout_source_report_path, str):
                raise ValueError("holdout source report path is missing")
            recomputed_holdout = analyze_retained_openedge_report(
                Path(holdout_source_report_path),
                artifact_root=Path(holdout_root_value),
                expected_repeats=expected_repeats if isinstance(expected_repeats, int) else EXPECTED_REPEATS,
            )
        except (AttributeError, KeyError, OSError, TypeError, ValueError) as error:
            errors.append({"reason": "holdout-analysis-recompute-failed", "detail": str(error)})
        else:
            if recomputed_holdout != analysis:
                errors.append({"reason": "holdout-analysis-recompute-mismatch"})

    if derivation_source_report is not None:
        try:
            derivation_manifest = _manifest_fingerprint(derivation_source_report.get("manifest"))
        except ValueError as error:
            errors.append({"reason": "derivation-manifest-invalid", "detail": str(error)})
        if isinstance(derivation_root_value, str):
            errors.extend(
                _validate_manifest_sources(
                    derivation_source_report.get("manifest"),
                    Path(derivation_root_value),
                    label="derivation",
                )
            )
    if holdout_source_report_data is not None:
        try:
            holdout_manifest = _manifest_fingerprint(holdout_source_report_data.get("manifest"))
        except ValueError as error:
            errors.append({"reason": "holdout-manifest-invalid", "detail": str(error)})
        if isinstance(holdout_root_value, str):
            errors.extend(
                _validate_manifest_sources(
                    holdout_source_report_data.get("manifest"),
                    Path(holdout_root_value),
                    label="holdout",
                )
            )

    expected_manifest = derivation.get("manifest") if isinstance(derivation, dict) else None
    if derivation_manifest is not None and expected_manifest != derivation_manifest:
        errors.append({"reason": "derivation-manifest-fingerprint-mismatch"})
    if holdout_manifest is not None:
        if holdout_manifest.get("format") != "controlled-abl-opcode-holdouts-v1":
            errors.append({"reason": "unsupported-holdout-manifest-format"})
        if holdout_manifest.get("source_encoding") != "cp850":
            errors.append({"reason": "holdout-source-encoding-mismatch"})
        if holdout_manifest.get("fixed_control_procedure") != "FixedExperimentControl":
            errors.append({"reason": "holdout-fixed-control-mismatch"})
    if derivation_manifest is not None and holdout_manifest is not None:
        derivation_hashes = set(derivation_manifest.get("source_hashes", []))
        holdout_hashes = set(holdout_manifest.get("source_hashes", []))
        if derivation_hashes & holdout_hashes:
            errors.append(
                {
                    "reason": "derivation-and-holdout-source-overlap",
                    "source_hashes": sorted(derivation_hashes & holdout_hashes),
                }
            )

    for label, candidate_analysis, candidate_manifest in (
        ("derivation", derivation_analysis, derivation_manifest),
        ("holdout", analysis, holdout_manifest),
    ):
        if candidate_analysis is None or candidate_manifest is None:
            continue
        experiments = candidate_analysis.get("experiments")
        if not isinstance(experiments, list):
            errors.append({"reason": f"{label}-analysis-experiments-missing"})
            continue
        analysis_identifiers = [
            item.get("identifier")
            for item in experiments
            if isinstance(item, dict) and isinstance(item.get("identifier"), str)
        ]
        if analysis_identifiers != candidate_manifest.get("identifiers"):
            errors.append(
                {
                    "reason": f"{label}-analysis-manifest-identifiers-mismatch",
                    "analysis": analysis_identifiers,
                    "manifest": candidate_manifest.get("identifiers"),
                }
            )

    target_identifier = None
    control_identifiers: list[str] = []
    expected = rule.get("candidate") if isinstance(rule, dict) else None
    plan = rule.get("holdout_plan") if isinstance(rule, dict) else None
    if not isinstance(plan, dict) or not isinstance(plan.get("target_experiment_identifier"), str):
        errors.append({"reason": "holdout-plan-missing"})
    else:
        target_identifier = plan["target_experiment_identifier"]
        raw_controls = plan.get("control_experiment_identifiers")
        if not isinstance(raw_controls, list) or not all(isinstance(item, str) for item in raw_controls):
            errors.append({"reason": "holdout-control-plan-invalid"})
        else:
            control_identifiers = list(raw_controls)
            if len(control_identifiers) < MIN_REQUIRED_HOLDOUT_CONTROLS:
                errors.append(
                    {
                        "reason": "holdout-controls-missing",
                        "minimum": MIN_REQUIRED_HOLDOUT_CONTROLS,
                        "actual": len(control_identifiers),
                    }
                )
            if len(control_identifiers) != len(set(control_identifiers)):
                errors.append({"reason": "holdout-control-plan-duplicates"})
            if target_identifier in control_identifiers:
                errors.append({"reason": "holdout-target-control-overlap"})

    if holdout_manifest is not None and target_identifier is not None:
        expected_identifiers = {target_identifier, *control_identifiers}
        actual_identifiers = set(holdout_manifest.get("identifiers", []))
        if actual_identifiers != expected_identifiers or len(holdout_manifest.get("identifiers", [])) != len(expected_identifiers):
            errors.append(
                {
                    "reason": "holdout-manifest-identifiers-mismatch",
                    "expected": sorted(expected_identifiers),
                    "actual": sorted(actual_identifiers),
                }
            )

    derivation_candidates: list[dict[str, object]] = []
    if derivation_analysis is not None:
        derivation_candidates = _action_code_candidates(derivation_analysis)
    if isinstance(expected, dict):
        expected_identifier = expected.get("experiment_identifier")
        derivation_matches = [
            item for item in derivation_candidates
            if item.get("experiment_identifier") == expected_identifier
        ]
        expected_identity = _candidate_identity(expected)
        actual_identity = _candidate_identity(derivation_matches[0]) if len(derivation_matches) == 1 else None
        if len(derivation_matches) != 1 or expected_identity != actual_identity:
            errors.append({"reason": "frozen-derivation-candidate-mismatch"})

    holdout_toolchain: dict[str, object] = {}
    if isinstance(holdout_source_report_data, dict) and isinstance(holdout_source_report_data.get("openedge"), dict):
        holdout_toolchain = dict(holdout_source_report_data["openedge"])
    if not isinstance(derivation_toolchain, dict):
        errors.append({"reason": "derivation-toolchain-missing"})
        derivation_toolchain = {}
    for key in ("executable", "dlc", "timeout_seconds"):
        if derivation_toolchain.get(key) != holdout_toolchain.get(key):
            errors.append(
                {
                    "reason": "toolchain-mismatch",
                    "field": key,
                    "expected": derivation_toolchain.get(key),
                    "actual": holdout_toolchain.get(key),
                }
            )
    expected_executable_sha256 = derivation_toolchain.get("executable_sha256")
    holdout_executable = holdout_toolchain.get("executable")
    if not isinstance(expected_executable_sha256, str):
        errors.append({"reason": "derivation-executable-hash-missing"})
    elif not isinstance(holdout_executable, str) or not Path(holdout_executable).is_file():
        errors.append({"reason": "holdout-executable-missing", "path": holdout_executable})
    elif _file_sha256(Path(holdout_executable)) != expected_executable_sha256:
        errors.append(
            {
                "reason": "toolchain-executable-hash-mismatch",
                "expected": expected_executable_sha256,
                "actual": _file_sha256(Path(holdout_executable)),
            }
        )

    if isinstance(expected_repeats, int) and analysis.get("expected_repeats") != expected_repeats:
        errors.append(
            {
                "reason": "holdout-repeat-profile-mismatch",
                "expected": expected_repeats,
                "actual": analysis.get("expected_repeats"),
            }
        )
    candidates = _action_code_candidates(analysis)
    target_candidates = [
        item for item in candidates
        if item.get("experiment_identifier") == target_identifier
    ]
    if len(target_candidates) != 1:
        errors.append(
            {
                "reason": "holdout-target-candidate-count",
                "expected": 1,
                "actual": len(target_candidates),
            }
        )
    elif not isinstance(expected, dict):
        errors.append({"reason": "frozen-candidate-missing"})
    else:
        expected_identity = _candidate_identity(expected)
        actual_identity = _candidate_identity(target_candidates[0])
        if expected_identity != actual_identity:
            errors.append(
                {
                    "reason": "holdout-candidate-shape-mismatch",
                    "expected": expected_identity,
                    "actual": actual_identity,
                }
            )
    experiment_records = analysis.get("experiments", [])
    experiment_map = {
        item.get("identifier"): item
        for item in experiment_records
        if isinstance(item, dict)
    } if isinstance(experiment_records, list) else {}
    control_results: list[dict[str, object]] = []
    for identifier in control_identifiers:
        experiment = experiment_map.get(identifier)
        if experiment is None:
            errors.append({"reason": "holdout-control-missing", "identifier": identifier})
            continue
        comparison = experiment.get("comparison", {})
        comparison_segments = comparison.get("segments", []) if isinstance(comparison, dict) else []
        action_segments = [
            segment for segment in comparison_segments
            if isinstance(segment, dict) and segment.get("range_id") == "directory:1"
        ] if isinstance(comparison_segments, list) else []
        candidate_count = sum(
            int(segment.get("candidate_count", 0))
            for segment in action_segments
            if isinstance(segment.get("candidate_count", 0), int)
        )
        control_results.append(
            {
                "identifier": identifier,
                "action_code_candidate_count": candidate_count,
            }
        )
        if candidate_count != 0:
            errors.append(
                {
                    "reason": "holdout-control-produced-action-candidate",
                    "identifier": identifier,
                    "candidate_count": candidate_count,
                }
            )
    return {
        "format": VALIDATION_FORMAT,
        "result_class": "metadata",
        "status": "pass" if not errors else "inconclusive",
        "claim": "Holdout validates a profile-scoped byte shape only; no opcode semantics claimed.",
        "rule": {
            "path": str(rule_path),
            "sha256": actual_rule_sha256,
        },
        "rule_integrity": {
            "expected_sha256": expected_rule_sha256,
            "actual_sha256": actual_rule_sha256,
            "pinned": isinstance(expected_rule_sha256, str)
            and expected_rule_sha256.lower() == actual_rule_sha256,
        },
        "holdout_analysis": {
            "path": str(holdout_analysis_path),
            "sha256": sha256(holdout_data).hexdigest(),
        },
        "toolchain": holdout_toolchain,
        "derivation_manifest": derivation_manifest,
        "holdout_manifest": holdout_manifest,
        "target": target_candidates,
        "controls": control_results,
        "errors": errors,
        "candidate_gate": "open" if not errors else "closed",
        "candidate_gate_reason": (
            "independent holdout matched frozen action-code shape and controls produced no action-code candidate"
            if not errors
            else "frozen action-code shape failed independent holdout or control checks"
        ),
        "decoder_gate": "blocked",
        "decoder_gate_reason": "holdout cannot establish instruction boundaries or operand semantics",
    }


def _resolve_report_root(report_path: Path, artifact_root: Path | None) -> Path:
    if artifact_root is not None:
        return artifact_root.resolve()
    suffix = "-report.json"
    if not report_path.name.endswith(suffix):
        raise ValueError("artifact root required when report name does not end with -report.json")
    return report_path.with_name(report_path.name[: -len(suffix)]).resolve()


def analyze_retained_openedge_report(
    report_path: Path,
    *,
    artifact_root: Path | None = None,
    expected_repeats: int = EXPECTED_REPEATS,
) -> dict[str, object]:
    """Verify retained construct pairs and compute segment-local differentials."""
    if expected_repeats < 1:
        raise ValueError("expected_repeats must be positive")
    report_path = report_path.resolve()
    report_data = report_path.read_bytes()
    report = json.loads(report_data.decode("utf-8"))
    if not isinstance(report, dict) or not isinstance(report.get("experiments"), list):
        raise ValueError("report must contain an experiments list")
    root = _resolve_report_root(report_path, artifact_root)
    if not root.is_dir():
        raise ValueError(f"retained artifact root is not a directory: {root}")

    errors: list[dict[str, object]] = []
    experiments: list[dict[str, object]] = []
    global_classifications: Counter[str] = Counter()
    global_candidate_ranges: Counter[str] = Counter()
    retained_count = 0
    compiled_count = 0
    seen_paths: dict[str, str] = {}

    for experiment in report["experiments"]:
        if not isinstance(experiment, dict):
            errors.append({"reason": "experiment-is-not-an-object"})
            continue
        identifier = str(experiment.get("identifier", "unknown"))
        construct = str(experiment.get("construct", "unknown"))
        observations: dict[str, list[dict[str, object]]] = {
            "baseline": [],
            "variant": [],
        }
        side_summary: dict[str, object] = {}
        side_eligible: dict[str, bool] = {"baseline": False, "variant": False}
        runs = experiment.get("runs")
        if not isinstance(runs, dict):
            errors.append({"experiment": identifier, "reason": "runs-missing"})
            continue
        for side in ("baseline", "variant"):
            side_runs = runs.get(side)
            if not isinstance(side_runs, list):
                errors.append({"experiment": identifier, "side": side, "reason": "side-runs-missing"})
                continue
            if len(side_runs) != expected_repeats:
                errors.append(
                    {
                        "experiment": identifier,
                        "side": side,
                        "reason": "unexpected-repeat-count",
                        "expected": expected_repeats,
                        "actual": len(side_runs),
                    }
                )
            statuses: list[str] = []
            for index, run in enumerate(side_runs):
                label = f"{identifier}:{side}:{index + 1}"
                if not isinstance(run, dict):
                    errors.append({"label": label, "reason": "run-is-not-an-object"})
                    continue
                statuses.append(str(run.get("status")))
                if run.get("status") != "compiled":
                    errors.append({"label": label, "reason": "run-not-compiled"})
                    continue
                compiled_count += 1
                artifacts = run.get("artifacts")
                if not isinstance(artifacts, dict) or artifacts.get("status") != "retained":
                    errors.append({"label": label, "reason": "artifacts-not-retained"})
                    continue
                r_code = artifacts.get("r_code")
                try:
                    path = _resolve_retained_path(
                        root,
                        r_code.get("path") if isinstance(r_code, dict) else None,
                    )
                    data = path.read_bytes()
                except (OSError, TypeError, ValueError) as error:
                    errors.append({"label": label, "reason": "r-code-read-failed", "detail": str(error)})
                    continue
                identity_errors = _identity_errors(label=label, data=data, expected=r_code)
                errors.extend(identity_errors)
                path_key = path.as_posix()
                previous_label = seen_paths.get(path_key)
                if previous_label is not None and previous_label != label:
                    errors.append(
                        {
                            "label": label,
                            "reason": "duplicate-retained-path",
                            "path": path_key,
                            "previous_label": previous_label,
                        }
                    )
                else:
                    seen_paths[path_key] = label
                if identity_errors or previous_label is not None:
                    continue
                actual_evidence = segment_byte_evidence(data)
                expected_evidence = artifacts.get("segment_evidence")
                if not isinstance(expected_evidence, dict):
                    errors.append({"label": label, "reason": "segment-evidence-missing"})
                    continue
                if _json_shape(actual_evidence) != expected_evidence:
                    errors.append({"label": label, "reason": "segment-evidence-mismatch"})
                    continue
                if actual_evidence.get("status") != "observed":
                    errors.append({"label": label, "reason": "segment-evidence-unavailable"})
                    continue
                inventory = _range_inventory(actual_evidence)
                observations[side].append(
                    {
                        "data": data,
                        "evidence": actual_evidence,
                        "slices": _segment_slices(data, actual_evidence),
                        "inventory": inventory,
                    }
                )
                retained_count += 1
            inventories = {
                _inventory_signature(item["inventory"])
                for item in observations[side]
            }
            inventory_compatible = len(inventories) == 1 and bool(observations[side])
            if not inventory_compatible and observations[side]:
                errors.append(
                    {
                        "experiment": identifier,
                        "side": side,
                        "reason": "incompatible-range-inventory",
                        "observed_inventory_count": len(inventories),
                    }
                )
            side_eligible[side] = (
                len(side_runs) == expected_repeats
                and len(observations[side]) == expected_repeats
                and inventory_compatible
            )
            side_summary[side] = {
                "run_count": len(side_runs),
                "statuses": statuses,
                "retained_count": len(observations[side]),
                "expected_repeat_count": expected_repeats,
                "inventory_compatible": inventory_compatible,
                "admitted": side_eligible[side],
            }

        comparison: dict[str, object] = {
            "status": "inconclusive",
            "reason": "missing-baseline-or-variant-observations",
            "segments": [],
        }
        if side_eligible["baseline"] and side_eligible["variant"]:
            baseline_inventories = [
                _range_inventory(item["evidence"]) for item in observations["baseline"]
            ]
            variant_inventories = [
                _range_inventory(item["evidence"]) for item in observations["variant"]
            ]
            deltas: list[dict[str, object]] = []
            baseline_keys = set(observations["baseline"][0]["slices"])
            variant_keys = set(observations["variant"][0]["slices"])
            common_keys = sorted(baseline_keys & variant_keys)
            for range_id in common_keys:
                left_values = [item["slices"][range_id] for item in observations["baseline"]]
                right_values = [item["slices"][range_id] for item in observations["variant"]]
                left_volatile = observed_volatile_spans(left_values)[1]
                right_volatile = observed_volatile_spans(right_values)[1]
                delta = derive_stable_case_deltas(
                    f"{identifier}:baseline",
                    left_values,
                    f"{identifier}:variant",
                    right_values,
                    left_volatile,
                    right_volatile,
                    changed_axis=construct,
                    comparison_id=f"{identifier}:{range_id}",
                )
                compact = _compact_delta(delta)
                compact["range_id"] = range_id
                deltas.append(compact)
                classification = compact.get("classification")
                if isinstance(classification, str):
                    global_classifications[classification] += 1
                if compact["candidate_count"]:
                    global_candidate_ranges[range_id] += int(compact["candidate_count"])
            comparison = {
                "status": "observed" if common_keys else "inconclusive",
                "reason": "matching-range-identities" if common_keys else "no-common-range-identities",
                "baseline_inventory": baseline_inventories,
                "variant_inventory": variant_inventories,
                "baseline_repeat_equal": observations["baseline"][0]["data"]
                == observations["baseline"][-1]["data"],
                "variant_repeat_equal": observations["variant"][0]["data"]
                == observations["variant"][-1]["data"],
                "common_range_count": len(common_keys),
                "segments": deltas,
            }
        experiments.append(
            {
                "identifier": identifier,
                "construct": construct,
                "sides": side_summary,
                "comparison": comparison,
            }
        )

    action_code_candidates = global_candidate_ranges.get("directory:1", 0)
    if action_code_candidates:
        next_probe = {
            "status": "required",
            "decision": "candidate in directory:1 action-code range",
            "reason": "a segment-local differential survived the repeated cross-pair comparison",
            "action": "freeze the candidate location and differential, then compile disjoint controls and holdouts before opcode mapping",
        }
    else:
        next_probe = {
            "status": "required",
            "decision": "no candidate in directory:1 action-code range",
            "reason": "current construct battery yields candidates only outside action_code or in directory:43 procedure ranges",
            "action": "add fixed two-procedure controls and isolate each construct inside the second procedure before opcode mapping",
        }
    return {
        "format": "progress-r-opcode-battery-analysis-v1",
        "result_class": "metadata",
        "claim": "Controlled construct differentials and segment-local byte evidence only; no opcode semantics or source reconstruction claimed.",
        "source_report": {
            "path": str(report_path),
            "size": len(report_data),
            "sha256": sha256(report_data).hexdigest(),
        },
        "artifact_root": str(root),
        "expected_repeats": expected_repeats,
        "summary": {
            "experiment_count": len(experiments),
            "compiled_runs": compiled_count,
            "retained_runs": retained_count,
            "segment_delta_classifications": dict(sorted(global_classifications.items())),
            "candidate_ranges": dict(sorted(global_candidate_ranges.items())),
            "action_code_candidate_count": action_code_candidates,
        },
        "experiments": experiments,
        "next_probe": next_probe,
        "errors": errors,
        "complete": not errors and bool(experiments),
    }
