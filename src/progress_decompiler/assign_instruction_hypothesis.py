"""Conservative ASSIGN instruction-frame evidence and frozen rules."""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path

from .encoding import write_bytes_atomically
from .literal_hypothesis import profile_fingerprint
from .samples import assert_safe_output_directory


RULE_FORMAT = "progress-r-frozen-assign-instruction-frame-v4"
RULE_ID = "oe-12.2.15-assign-instruction-frame-candidate-v4"
REQUIRED_AXES = ("presence", "procedure", "order", "operand", "target")
CONTROL_AXES = (
    "declaration",
    "procedure_name",
    "comment",
    "whitespace",
    "trailing_comment",
    "trailing_whitespace",
)
COMPILE_MODES = ("normal", "min-size")
CROSS_PAIR_SUPPORT = 100
DERIVATION_CASE_COUNT = 14
OBSERVATIONS_PER_CASE = 10
HOLDOUT_OBSERVATIONS_PER_CASE = 20
DERIVATION_CASE_IDS = {
    "assign_instruction_none",
    "assign_instruction_one_alpha",
    "assign_instruction_one_beta",
    "assign_instruction_two_ab",
    "assign_instruction_two_ba",
    "assign_instruction_two_swap",
    "assign_instruction_two_target_swap",
    "assign_instruction_three_aba",
    "assign_instruction_two_decl_reordered",
    "assign_instruction_one_renamed",
    "assign_instruction_one_comment_changed",
    "assign_instruction_one_whitespace_changed",
    "assign_instruction_one_trailing_comment",
    "assign_instruction_one_trailing_whitespace",
}
HOLDOUT_CASE_IDS = {"assign_instruction_h1_one_beta", "assign_instruction_h2_three_bab"}
EXPECTED_COMPARISONS = {
    "presence_none_one": ("assign_instruction_none", "assign_instruction_one_alpha", "presence", "derivation"),
    "procedure_alpha_beta": ("assign_instruction_one_alpha", "assign_instruction_one_beta", "procedure", "derivation"),
    "order_ab_ba": ("assign_instruction_two_ab", "assign_instruction_two_ba", "order", "derivation"),
    "operand_ab_swap": ("assign_instruction_two_ab", "assign_instruction_two_swap", "operand", "derivation"),
    "target_ab_target_swap": (
        "assign_instruction_two_ab",
        "assign_instruction_two_target_swap",
        "target",
        "derivation",
    ),
    "count_two_three": (
        "assign_instruction_two_ab",
        "assign_instruction_three_aba",
        "count",
        "diagnostic",
    ),
    "declaration_ab_reordered": (
        "assign_instruction_two_ab",
        "assign_instruction_two_decl_reordered",
        "declaration",
        "diagnostic",
    ),
    "procedure_name_alpha_gamma": (
        "assign_instruction_one_alpha",
        "assign_instruction_one_renamed",
        "procedure_name",
        "diagnostic",
    ),
    "comment_one_alpha": (
        "assign_instruction_one_alpha",
        "assign_instruction_one_comment_changed",
        "comment",
        "diagnostic",
    ),
    "whitespace_one_alpha": (
        "assign_instruction_one_alpha",
        "assign_instruction_one_whitespace_changed",
        "whitespace",
        "diagnostic",
    ),
    "trailing_comment_one_alpha": (
        "assign_instruction_one_alpha",
        "assign_instruction_one_trailing_comment",
        "trailing_comment",
        "diagnostic",
    ),
    "trailing_whitespace_one_alpha": (
        "assign_instruction_one_alpha",
        "assign_instruction_one_trailing_whitespace",
        "trailing_whitespace",
        "diagnostic",
    ),
}


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _manifest_sha256(manifest: dict[str, object]) -> str:
    return sha256(json.dumps(manifest, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _mode_report(report: dict[str, object], mode: str) -> dict[str, object]:
    value = report.get("mode_reports", {}).get(mode)
    return value if isinstance(value, dict) else {}


def _delta(report: dict[str, object], mode: str, comparison_id: str) -> dict[str, object] | None:
    for item in _mode_report(report, mode).get("case_deltas", []):
        if item.get("comparison_id") == comparison_id:
            return item
    return None


def _candidate_spans(delta: dict[str, object] | None) -> list[dict[str, object]]:
    if not delta:
        return []
    return [
        span
        for span in delta.get("stable_delta_spans", [])
        if span.get("classification") == "anchored_candidate"
    ]


def _span_signature(span: dict[str, object]) -> tuple[object, ...]:
    anchor = span.get("anchor", {})
    left = span.get("left_span", {})
    return (
        left.get("end", 0) - left.get("start", 0),
        span.get("removed_hex"),
        span.get("added_hex"),
        anchor.get("before_hex"),
        anchor.get("after_hex"),
        anchor.get("length"),
    )


def _survival_status(
    normal: dict[str, object] | None,
    minimum: dict[str, object] | None,
) -> dict[str, object]:
    if normal is None or minimum is None:
        return {"status": "inconclusive", "reason": "missing-mode-comparison"}
    if normal.get("classification") != "observed" or minimum.get("classification") != "observed":
        return {
            "status": "inconclusive",
            "reason": "mode-comparison-not-fully-anchored",
            "normal_classification": normal.get("classification"),
            "min_size_classification": minimum.get("classification"),
        }
    for label, delta in (("normal", normal), ("min-size", minimum)):
        if (
            delta.get("cross_pair_support") != CROSS_PAIR_SUPPORT
            or delta.get("required_cross_pair_support") != CROSS_PAIR_SUPPORT
        ):
            return {
                "status": "inconclusive",
                "reason": f"{label}-mode-lacks-full-cross-pair-support",
            }
    normal_signatures = {_span_signature(span) for span in _candidate_spans(normal)}
    minimum_signatures = {_span_signature(span) for span in _candidate_spans(minimum)}
    if normal_signatures == minimum_signatures and normal_signatures:
        return {
            "status": "survives",
            "candidate_count": len(normal_signatures),
        }
    if normal_signatures & minimum_signatures:
        return {
            "status": "partial",
            "normal_candidate_count": len(normal_signatures),
            "min_size_candidate_count": len(minimum_signatures),
        }
    return {
        "status": "relocated_or_changed",
        "normal_candidate_count": len(normal_signatures),
        "min_size_candidate_count": len(minimum_signatures),
    }


def _candidate_field(mode: str, comparison: dict[str, object], span: dict[str, object]) -> dict[str, object]:
    left = span["left_span"]
    right = span.get("right_span", left)
    anchor = span["anchor"]
    left_width = int(left["end"]) - int(left["start"])
    right_width = int(right["end"]) - int(right["start"])
    locator = {
        "kind": "unique_stable_anchor_pair_with_independent_gaps_v1",
        "match_mode": anchor.get("match_mode", "independent"),
        "before_hex": anchor["before_hex"],
        "before_length_bytes": anchor["length"],
        "left_gap_length_bytes": left_width,
        "right_gap_length_bytes": right_width,
        "after_hex": anchor["after_hex"],
        "after_length_bytes": anchor["length"],
        "required_match_count": 1,
    }
    if left_width == right_width:
        locator["gap_length_bytes"] = left_width
    return {
        "mode": mode,
        "axis": comparison["axis"],
        "comparison_id": comparison["comparison_id"],
        "width_bytes": left_width,
        "right_width_bytes": right_width,
        "locator": {
            **locator,
            "derivation_observed_span": {
                "left_start": left["start"],
                "left_end_exclusive": left["end"],
                "right_start": right["start"],
                "right_end_exclusive": right["end"],
            },
            "derivation_offset_is_locator": False,
        },
        "removed_hex": span.get("removed_hex"),
        "added_hex": span.get("added_hex"),
    }


def _span_interval(span: dict[str, object]) -> tuple[int, int]:
    left = span.get("left_span", {})
    return int(left.get("start", 0)), int(left.get("end", 0))


def _intervals_overlap(left: tuple[int, int], right: tuple[int, int]) -> bool:
    return left[0] < right[1] and right[0] < left[1]


def _axis_support_status(
    items: list[dict[str, object]],
    *,
    require_candidate: bool,
) -> str:
    if not items:
        return "missing"
    supported = all(
        item["normal_classification"] == "observed"
        and item["min_size_classification"] == "observed"
        and item["normal_cross_pair_support"] == CROSS_PAIR_SUPPORT
        and item["min_size_cross_pair_support"] == CROSS_PAIR_SUPPORT
        and item["mode_survival"]["status"] == "survives"
        and (not require_candidate or item["normal_candidate_count"] > 0)
        for item in items
    )
    return "supported" if supported else "inconclusive"


def _normal_axis_supported(items: list[dict[str, object]]) -> bool:
    return bool(items) and all(
        item["normal_classification"] == "observed"
        and item["normal_cross_pair_support"] == CROSS_PAIR_SUPPORT
        and item["normal_candidate_count"] > 0
        for item in items
    )


def _profile_axis_support(
    items: list[dict[str, object]],
    mode: str,
    *,
    require_candidate: bool,
) -> str:
    """Assess one compiler profile without requiring cross-profile survival."""
    if not items:
        return "missing"
    prefix = "min_size" if mode == "min-size" else mode
    classification_key = f"{prefix}_classification"
    support_key = f"{prefix}_cross_pair_support"
    candidate_key = f"{prefix}_candidate_count"
    supported = all(
        item[classification_key] == "observed"
        and item[support_key] == CROSS_PAIR_SUPPORT
        and (not require_candidate or item[candidate_key] > 0)
        for item in items
    )
    return "supported" if supported else "inconclusive"


def analyze_assign_instruction_report(report: dict[str, object]) -> dict[str, object]:
    """Assess frame controls; never label stable bytes as decoded opcodes."""
    comparisons = list(report.get("manifest", {}).get("comparisons", []))
    comparison_reports: list[dict[str, object]] = []
    candidate_fields: list[dict[str, object]] = []
    rejection_reasons: list[str] = []
    execution = report.get("execution")
    if not isinstance(execution, dict) or execution.get("complete") is not True:
        rejection_reasons.append("execution matrix is incomplete")
    for comparison in comparisons:
        comparison_id = str(comparison["comparison_id"])
        normal = _delta(report, "normal", comparison_id)
        minimum = _delta(report, "min-size", comparison_id)
        normal_candidates = _candidate_spans(normal)
        minimum_candidates = _candidate_spans(minimum)
        comparison_reports.append(
            {
                "comparison_id": comparison_id,
                "axis": comparison["axis"],
                "normal_classification": normal.get("classification") if normal else "missing",
                "min_size_classification": minimum.get("classification") if minimum else "missing",
                "normal_cross_pair_support": normal.get("cross_pair_support") if normal else 0,
                "min_size_cross_pair_support": minimum.get("cross_pair_support") if minimum else 0,
                "normal_candidate_count": len(normal_candidates),
                "min_size_candidate_count": len(minimum_candidates),
                "mode_survival": _survival_status(normal, minimum),
            }
        )
        if comparison.get("role") == "derivation" and normal and normal.get("classification") == "observed":
            for span in normal_candidates:
                candidate_fields.append(_candidate_field("normal", comparison, span))

    by_axis = {
        axis: [item for item in comparison_reports if item["axis"] == axis]
        for axis in (*REQUIRED_AXES, *CONTROL_AXES)
    }
    for axis in REQUIRED_AXES:
        items = by_axis[axis]
        if not items:
            rejection_reasons.append(f"missing required {axis} comparison")
            continue
        if any(item["normal_classification"] != "observed" for item in items):
            rejection_reasons.append(f"normal {axis} comparison is not fully anchored")
        if any(item["normal_cross_pair_support"] != CROSS_PAIR_SUPPORT for item in items):
            rejection_reasons.append(f"normal {axis} comparison lacks full cross-pair support")
        if any(item["mode_survival"]["status"] != "survives" for item in items):
            rejection_reasons.append(f"{axis} frame does not survive MIN-SIZE identically")
        if any(item["normal_candidate_count"] == 0 for item in items):
            rejection_reasons.append(f"normal {axis} comparison has no anchored candidate")

    for axis in CONTROL_AXES:
        items = by_axis[axis]
        if not items:
            rejection_reasons.append(f"missing control {axis} comparison")
            continue
        if any(item["normal_classification"] != "observed" for item in items):
            rejection_reasons.append(f"normal {axis} control is not fully anchored")
        if any(item["min_size_classification"] != "observed" for item in items):
            rejection_reasons.append(f"min-size {axis} control is not fully anchored")
        if any(item["normal_cross_pair_support"] != CROSS_PAIR_SUPPORT for item in items):
            rejection_reasons.append(f"normal {axis} control lacks full cross-pair support")
        if any(item["min_size_cross_pair_support"] != CROSS_PAIR_SUPPORT for item in items):
            rejection_reasons.append(f"min-size {axis} control lacks full cross-pair support")
        if any(item["mode_survival"]["status"] != "survives" for item in items):
            rejection_reasons.append(f"{axis} control does not survive MIN-SIZE identically")

    frame_intervals = {
        _span_interval(span)
        for comparison in comparisons
        if comparison["axis"] in REQUIRED_AXES
        for span in _candidate_spans(_delta(report, "normal", comparison["comparison_id"]))
    }
    control_intervals = {
        _span_interval(span)
        for comparison in comparisons
        if comparison["axis"] in CONTROL_AXES
        for span in _candidate_spans(_delta(report, "normal", comparison["comparison_id"]))
    }
    if any(_intervals_overlap(frame, control) for frame in frame_intervals for control in control_intervals):
        rejection_reasons.append("frame candidate overlaps source-metadata control signature")

    support_summary = {
        "required_axes": {
            axis: _axis_support_status(by_axis[axis], require_candidate=True)
            for axis in REQUIRED_AXES
        },
        "control_axes": {
            axis: _axis_support_status(by_axis[axis], require_candidate=False)
            for axis in CONTROL_AXES
        },
    }
    supported_axes = [
        axis for axis in REQUIRED_AXES if support_summary["required_axes"][axis] == "supported"
    ]
    normal_supported_axes = [
        axis for axis in REQUIRED_AXES if _normal_axis_supported(by_axis[axis])
    ]
    supported_controls = [
        axis for axis in CONTROL_AXES if support_summary["control_axes"][axis] == "supported"
    ]
    profile_gates: dict[str, dict[str, object]] = {}
    for mode in COMPILE_MODES:
        required = {
            axis: _profile_axis_support(by_axis[axis], mode, require_candidate=True)
            for axis in REQUIRED_AXES
        }
        controls = {
            axis: _profile_axis_support(by_axis[axis], mode, require_candidate=False)
            for axis in CONTROL_AXES
        }
        profile_gates[mode] = {
            "shape_gate": (
                "open"
                if all(value == "supported" for value in (*required.values(), *controls.values()))
                else "inconclusive"
            ),
            "required_axes": required,
            "control_axes": controls,
            "supported_axes": [axis for axis, value in required.items() if value == "supported"],
            "supported_controls": [axis for axis, value in controls.items() if value == "supported"],
            "decoder_gate": "blocked",
        }
    status = "supported" if not rejection_reasons else "inconclusive"
    return {
        "status": status,
        "claim": "Candidate ASSIGN instruction-frame evidence only; opcode semantics remain unassigned.",
        "candidate_fields": candidate_fields,
        "supported_candidate_fields": [
            field for field in candidate_fields if field["axis"] in supported_axes
        ],
        "comparisons": comparison_reports,
        "required_axes": list(REQUIRED_AXES),
        "control_axes": list(CONTROL_AXES),
        "support_summary": support_summary,
        "supported_axes": supported_axes,
        "normal_supported_axes": normal_supported_axes,
        "supported_controls": supported_controls,
        "profile_gates": profile_gates,
        "rejection_reasons": rejection_reasons,
        "opcode": "not_identified",
        "procedure_body_recovery": "not_identified",
    }


def _validate_derivation_report(report: dict[str, object]) -> None:
    if report.get("result_class") != "metadata":
        raise ValueError("instruction-frame evidence report must remain metadata")
    manifest = report.get("manifest", {})
    if manifest.get("format") != "controlled-abl-assign-instruction-frame-v4":
        raise ValueError("unsupported instruction-frame derivation manifest")
    derivation_cases = [item for item in manifest.get("cases", []) if item.get("role") == "derivation"]
    if (
        len(derivation_cases) != DERIVATION_CASE_COUNT
        or {item.get("case_id") for item in derivation_cases} != DERIVATION_CASE_IDS
    ):
        raise ValueError("unexpected instruction-frame derivation cases")
    profiles = report.get("profiles", {})
    mode_reports = report.get("mode_reports", {})
    if set(profiles) != set(COMPILE_MODES) or set(mode_reports) != set(COMPILE_MODES):
        raise ValueError("normal and min-size derivation reports are required")
    for mode in COMPILE_MODES:
        if mode_reports[mode].get("profile") != profiles[mode]:
            raise ValueError(f"profile mismatch in {mode} derivation report")
        if profile_fingerprint(profiles[mode]) != profiles[mode].get("profile_fingerprint_sha256"):
            raise ValueError(f"invalid {mode} compiler profile fingerprint")
        if profiles[mode].get("compile_mode") != mode:
            raise ValueError(f"invalid compile mode profile: {mode}")
        if profiles[mode].get("manifest_sha256") != _manifest_sha256(manifest):
            raise ValueError(f"manifest fingerprint mismatch: {mode}")
        cases = mode_reports[mode].get("cases", {})
        for item in derivation_cases:
            case = cases.get(item["case_id"])
            if not case or case.get("observation_count") != OBSERVATIONS_PER_CASE:
                raise ValueError(f"incomplete {mode} observations: {item['case_id']}")
    derivation_comparisons = [
        item for item in manifest.get("comparisons", []) if item.get("role") == "derivation"
    ]
    if len(derivation_comparisons) != len(REQUIRED_AXES):
        raise ValueError("expected one derivation comparison per required axis")
    comparison_by_id = {item.get("comparison_id"): item for item in manifest.get("comparisons", [])}
    if set(comparison_by_id) != set(EXPECTED_COMPARISONS):
        raise ValueError("unexpected instruction-frame comparison topology")
    for comparison_id, expected in EXPECTED_COMPARISONS.items():
        actual = comparison_by_id[comparison_id]
        if tuple(actual.get(key) for key in ("left_case", "right_case", "axis", "role")) != expected:
            raise ValueError(f"unexpected comparison definition: {comparison_id}")
    for mode in COMPILE_MODES:
        deltas = mode_reports[mode].get("case_deltas", [])
        for comparison in derivation_comparisons:
            delta = next(
                (item for item in deltas if item.get("comparison_id") == comparison["comparison_id"]),
                None,
            )
            if (
                delta is None
                or delta.get("classification") != "observed"
                or delta.get("cross_pair_support") != CROSS_PAIR_SUPPORT
                or delta.get("required_cross_pair_support") != CROSS_PAIR_SUPPORT
            ):
                raise ValueError(
                    f"{mode} comparison lacks full stable support: {comparison['comparison_id']}"
                )
    expected_run_count = DERIVATION_CASE_COUNT * len(COMPILE_MODES) * OBSERVATIONS_PER_CASE
    runs = report.get("runs", [])
    if len(runs) != expected_run_count:
        raise ValueError("instruction-frame run count is incomplete")
    execution = report.get("execution")
    if not isinstance(execution, dict) or execution.get("complete") is not True:
        raise ValueError("instruction-frame execution matrix is incomplete")
    if execution.get("scheduled_slots") != expected_run_count:
        raise ValueError("instruction-frame scheduled slot count is incomplete")
    if execution.get("accepted_observations") != expected_run_count:
        raise ValueError("instruction-frame accepted observation count is incomplete")
    case_hashes = {item["case_id"]: item["source_sha256"] for item in derivation_cases}
    seen_runs: set[tuple[str, str, int, int]] = set()
    for run in runs:
        key = (run.get("mode"), run.get("case_id"), run.get("batch"), run.get("repeat"))
        if (
            run.get("mode") not in COMPILE_MODES
            or run.get("case_id") not in case_hashes
            or run.get("source_sha256") != case_hashes[run.get("case_id")]
            or run.get("status") != "compiled"
            or run.get("accepted_observation") is not True
            or not isinstance(run.get("attempts"), list)
            or run.get("attempt_count") != len(run.get("attempts", []))
            or run.get("batch") not in {1, 2}
            or run.get("repeat") not in {1, 2, 3, 4, 5}
            or key in seen_runs
        ):
            raise ValueError("invalid instruction-frame run record")
        seen_runs.add(key)
    if len(seen_runs) != expected_run_count:
        raise ValueError("instruction-frame run records are incomplete")


def build_frozen_rule(
    report: dict[str, object],
    evidence_report_sha256: str,
    holdout_manifest: dict[str, object],
) -> dict[str, object]:
    evidence = report.get("instruction_evidence", {})
    recomputed = analyze_assign_instruction_report(report)
    if report.get("result_class") != "metadata" or recomputed.get("status") != "supported":
        raise ValueError("instruction-frame evidence is not supported")
    if recomputed.get("candidate_fields") != evidence.get("candidate_fields"):
        raise ValueError("instruction-frame evidence was altered after analysis")
    _validate_derivation_report(report)
    holdouts = [item for item in holdout_manifest.get("cases", []) if item.get("role") == "holdout"]
    if len(holdouts) != 2 or {item.get("case_id") for item in holdouts} != HOLDOUT_CASE_IDS:
        raise ValueError("unexpected sealed instruction-frame holdouts")
    if holdout_manifest.get("format") != "controlled-abl-assign-instruction-frame-holdout-v4":
        raise ValueError("unsupported instruction-frame holdout manifest")
    profiles = report.get("profiles", {})
    if set(profiles) != set(COMPILE_MODES):
        raise ValueError("normal and min-size profiles are required")
    return {
        "format": RULE_FORMAT,
        "rule_id": RULE_ID,
        "freeze_state": "frozen-pre-holdout",
        "result_class": "metadata",
        "claim": "Profile-scoped candidate ASSIGN instruction frame only; opcode semantics and source reconstruction remain unclaimed.",
        "profiles": profiles,
        "oracle_policy": report["manifest"]["oracle_policy"],
        "scope": {
            "source_construct": "ASSIGN",
            "source_literal_type": "INTEGER",
            "instruction_boundary": "candidate_frame_only",
            "opcode": "not_identified",
            "procedure_body_recovery": "not_identified",
        },
        "candidate_fields": evidence["candidate_fields"],
        "derivation": {
            "manifest_sha256": profiles["normal"]["manifest_sha256"],
            "evidence_report_sha256": evidence_report_sha256,
            "batches": report["batches"],
            "repeats_per_batch": report["repeats_per_batch"],
            "required_observations_per_case": OBSERVATIONS_PER_CASE,
            "required_cross_pair_support": CROSS_PAIR_SUPPORT,
            "required_total_holdout_observations": HOLDOUT_OBSERVATIONS_PER_CASE * len(holdouts),
            "holdout_r_code_observation_count_at_freeze": 0,
        },
        "preregistered_holdouts": [
            {
                "case_id": item["case_id"],
                "source_sha256": item["source_sha256"],
                "required_observations": HOLDOUT_OBSERVATIONS_PER_CASE,
            }
            for item in holdouts
        ],
    }


def write_rule(
    path: Path,
    rule: dict[str, object],
    *,
    corpus_directory: Path = Path("referencias"),
) -> str:
    assert_safe_output_directory(path.parent, corpus_directory)
    write_bytes_atomically(path, _canonical(rule))
    return file_sha256(path)


def validate_frozen_rule(rule: dict[str, object]) -> None:
    if rule.get("format") != RULE_FORMAT or rule.get("freeze_state") != "frozen-pre-holdout":
        raise ValueError("unsupported or mutable frozen ASSIGN instruction-frame rule")
    if rule.get("result_class") != "metadata":
        raise ValueError("frozen instruction-frame rule must remain metadata")
    profiles = rule.get("profiles", {})
    if set(profiles) != set(COMPILE_MODES):
        raise ValueError("frozen rule must contain normal and min-size profiles")
    for profile in profiles.values():
        if profile_fingerprint(profile) != profile.get("profile_fingerprint_sha256"):
            raise ValueError("instruction-frame profile fingerprint mismatch")
    oracle_policy = rule.get("oracle_policy", {})
    if oracle_policy.get("use") != "audit-only" or oracle_policy.get("parser_input") != "r-code-only":
        raise ValueError("invalid instruction-frame oracle policy")
    fields = rule.get("candidate_fields", [])
    if not fields:
        raise ValueError("frozen rule needs candidate fields")
    for field in fields:
        locator = field.get("locator", {})
        gap_lengths = [
            locator.get(f"{side}_gap_length_bytes", locator.get("gap_length_bytes", 0))
            for side in ("left", "right")
        ]
        if locator.get("required_match_count") != 1 or any(
            int(gap_length) < 1 for gap_length in gap_lengths
        ):
            raise ValueError("invalid instruction-frame locator")
    if len(rule.get("preregistered_holdouts", [])) != 2:
        raise ValueError("frozen rule must contain two holdouts")
    if any(
        item.get("required_observations") != HOLDOUT_OBSERVATIONS_PER_CASE
        for item in rule["preregistered_holdouts"]
    ):
        raise ValueError("invalid per-case holdout observation count")


def read_frozen_rule(path: Path, expected_sha256: str) -> dict[str, object]:
    data = path.read_bytes()
    if sha256(data).hexdigest() != expected_sha256:
        raise ValueError("frozen ASSIGN instruction-frame rule SHA-256 mismatch")
    rule = json.loads(data.decode("utf-8"))
    validate_frozen_rule(rule)
    return rule


def locate_frame(
    data: bytes,
    field: dict[str, object],
    *,
    side: str = "left",
) -> list[tuple[int, bytes]]:
    if side not in {"left", "right"}:
        raise ValueError("side must be left or right")
    locator = field["locator"]
    before = bytes.fromhex(locator["before_hex"])
    after = bytes.fromhex(locator["after_hex"])
    gap_key = f"{side}_gap_length_bytes"
    gap_value = locator.get(gap_key)
    if gap_value is None:
        gap_value = locator.get("gap_length_bytes", 0)
    gap = int(gap_value)
    matches: list[tuple[int, bytes]] = []
    for start in range(0, len(data) - len(before) - gap - len(after) + 1):
        if (
            data[start : start + len(before)] == before
            and data[start + len(before) + gap : start + len(before) + gap + len(after)] == after
        ):
            field_start = start + len(before)
            matches.append((field_start, data[field_start : field_start + gap]))
    return matches
