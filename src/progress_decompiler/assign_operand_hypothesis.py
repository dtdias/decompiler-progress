"""Conservative ASSIGN operand-reference evidence and frozen rules."""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path

from .encoding import assert_safe_output_file
from .literal_hypothesis import profile_fingerprint
from .samples import assert_safe_output_directory


RULE_FORMAT = "progress-r-frozen-assign-operand-hypothesis-v1"
RULE_ID = "oe-12.2.15-assign-operand-reference-candidate-v1"
DERIVATION_CASE_COUNT = 8
OBSERVATIONS_PER_CASE = 10
CROSS_PAIR_SUPPORT = 100


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _span_offsets(delta: dict[str, object]) -> set[int]:
    offsets: set[int] = set()
    for span in delta.get("stable_delta_spans", []):
        left = span["left_span"]
        offsets.update(range(left["start"], left["end"]))
    return offsets


def _contiguous_spans(offsets: set[int]) -> list[tuple[int, int]]:
    if not offsets:
        return []
    ordered = sorted(offsets)
    spans: list[tuple[int, int]] = []
    start = previous = ordered[0]
    for offset in ordered[1:]:
        if offset != previous + 1:
            spans.append((start, previous + 1))
            start = offset
        previous = offset
    spans.append((start, previous + 1))
    return spans


def _axis_deltas(report: dict[str, object], axis: str) -> list[dict[str, object]]:
    return [
        item
        for item in report.get("case_deltas", [])
        if item.get("changed_axis") == axis and item.get("role") == "derivation"
    ]


def _exclusive_axis_spans(
    report: dict[str, object],
    axis: str,
    opposite_axis: str,
) -> list[tuple[int, int]]:
    deltas = _axis_deltas(report, axis)
    opposite = _axis_deltas(report, opposite_axis)
    if not deltas or not opposite:
        return []
    common = set.intersection(*[_span_offsets(item) for item in deltas])
    excluded = set.union(*[_span_offsets(item) for item in opposite])
    oracle_text_offsets: set[int] = set()
    for delta in report.get("case_deltas", []):
        for span in delta.get("stable_delta_spans", []):
            removed = bytes.fromhex(span.get("removed_hex", ""))
            added = bytes.fromhex(span.get("added_hex", ""))
            if removed and added and all(0x20 <= value <= 0x7E for value in removed + added):
                left = span["left_span"]
                oracle_text_offsets.update(range(left["start"], left["end"]))
    return _contiguous_spans(common - excluded - oracle_text_offsets)


def _find_representative_span(
    report: dict[str, object],
    axis: str,
    start: int,
    end: int,
) -> dict[str, object] | None:
    for delta in _axis_deltas(report, axis):
        for span in delta.get("stable_delta_spans", []):
            left = span["left_span"]
            if left == {"start": start, "end": end}:
                return {**span, "comparison_id": delta.get("comparison_id")}
    return None


def _group_anchor(
    observations: dict[str, list[bytes]],
    spans: list[tuple[int, int]],
) -> dict[str, object] | None:
    """Locate repeated fields as one uniquely anchored binary group."""
    if not observations or not spans:
        return None
    data = next(iter(next(iter(observations.values()))), None)
    if data is None:
        return None
    group_start = min(start for start, _ in spans)
    group_end = max(end for _, end in spans)
    for length in (64, 32, 16, 8, 4):
        before_start = group_start - length
        after_end = group_end + length
        if before_start < 0 or after_end > len(data):
            continue
        before = data[before_start:group_start]
        after = data[group_end:after_end]
        if any(
            item[before_start:group_start] != before or item[group_end:after_end] != after
            for values in observations.values()
            for item in values
        ):
            continue
        pair_counts = [
            sum(
                1
                for position in range(0, len(item) - len(before) - (group_end - group_start) - len(after) + 1)
                if item[position : position + len(before)] == before
                and item[position + len(before) + (group_end - group_start) : position + len(before) + (group_end - group_start) + len(after)] == after
            )
            for values in observations.values()
            for item in values
        ]
        if pair_counts and all(count == 1 for count in pair_counts):
            return {
                "status": "unique_pair",
                "match_mode": "group",
                "length": length,
                "before_hex": before.hex(),
                "after_hex": after.hex(),
                "group_start": group_start,
                "group_end_exclusive": group_end,
            }
    return None


def _locator_is_unique(
    observations: dict[str, list[bytes]],
    anchor: dict[str, object],
    gap_length: int,
) -> bool:
    raw_values = [
        data
        for values in observations.values()
        for data in values
        if isinstance(data, bytes)
    ]
    if not raw_values:
        return True
    before = bytes.fromhex(anchor["before_hex"])
    after = bytes.fromhex(anchor["after_hex"])
    counts = [
        sum(
            1
            for position in range(0, len(data) - len(before) - gap_length - len(after) + 1)
            if data[position : position + len(before)] == before
            and data[position + len(before) + gap_length : position + len(before) + gap_length + len(after)] == after
        )
        for data in raw_values
    ]
    return bool(counts) and all(count == 1 for count in counts)


def _field_observations(
    observations: dict[str, list[bytes]],
    start: int,
    end: int,
) -> dict[str, list[str]]:
    return {
        case_id: sorted({data[start:end].hex() for data in values})
        for case_id, values in observations.items()
        if values
    }


def _mapping(
    manifest_cases: dict[str, dict[str, object]],
    field_values: dict[str, list[str]],
    key: str,
) -> tuple[dict[str, str], str | None]:
    values_by_key: dict[str, set[str]] = {}
    for case_id, values in field_values.items():
        if len(values) != 1:
            return {}, f"case {case_id} has non-unique field observations"
        value = str(manifest_cases[case_id][key])
        values_by_key.setdefault(value, set()).add(values[0])
    mapping: dict[str, str] = {}
    for value, observed in values_by_key.items():
        if len(observed) != 1:
            return {}, f"{key} {value} maps to multiple field values"
        mapping[value] = next(iter(observed))
    return mapping, None


def analyze_assign_operand_report(
    report: dict[str, object],
    observations: dict[str, list[bytes]] | None = None,
) -> dict[str, object]:
    """Find one literal-reference and one target-reference field, conservatively."""
    manifest_cases = {item["case_id"]: item for item in report["manifest"]["cases"]}
    if observations is None:
        raw = report.get("field_observations", {})
        field_observations = {
            case_id: list(values) for case_id, values in raw.items()
        }
    else:
        field_observations = observations

    candidate_fields: list[dict[str, object]] = []
    diagnostics: dict[str, object] = {"axes": {}}
    for axis, opposite, key, kind in (
        ("literal", "target", "literal_value", "literal_operand_reference"),
        ("target", "literal", "target", "target_operand_reference"),
    ):
        spans = _exclusive_axis_spans(report, axis, opposite)
        diagnostics["axes"][axis] = {
            "exclusive_spans": [{"start": start, "end": end} for start, end in spans],
            "comparison_count": len(_axis_deltas(report, axis)),
        }
        if (axis == "literal" and len(spans) != 1) or (axis == "target" and not spans):
            continue
        grouped_anchor = _group_anchor(field_observations, spans) if axis == "target" and len(spans) > 1 else None
        if axis == "target" and len(spans) > 1 and grouped_anchor is None:
            diagnostics["axes"][axis]["rejection"] = "target candidate group has no unique stable anchor"
            continue
        for start, end in spans:
            representative = _find_representative_span(report, axis, start, end)
            if representative is None:
                continue
            anchor = grouped_anchor or representative.get("anchor", {})
            values = _field_observations(field_observations, start, end)
            mapping, mapping_error = _mapping(manifest_cases, values, key)
            required_values = sorted({str(item[key]) for item in manifest_cases.values()})
            gap_length = (
                anchor["group_end_exclusive"] - anchor["group_start"]
                if anchor.get("match_mode") == "group"
                else end - start
            )
            locator_unique = _locator_is_unique(field_observations, anchor, gap_length)
            if (
                mapping_error
                or sorted(mapping) != required_values
                or anchor.get("status") not in {"unique", "unique_pair"}
                or not locator_unique
            ):
                diagnostics["axes"][axis].setdefault("rejections", []).append(
                    mapping_error
                    or "candidate requires complete mapping, unique stable anchor, and unique locator across observations"
                )
                continue
            candidate_fields.append(
                {
                    "kind": kind,
                    "start": start,
                    "end_exclusive": end,
                    "width_bytes": end - start,
                    "locator": {
                        "kind": "unique_stable_anchor_pair_with_fixed_gap_v1",
                        "match_mode": anchor.get("match_mode", "independent"),
                        "before_hex": anchor["before_hex"],
                        "before_length_bytes": anchor["length"],
                        "gap_length_bytes": gap_length,
                        "after_hex": anchor["after_hex"],
                        "after_length_bytes": anchor["length"],
                        "required_match_count": 1,
                        "derivation_observed_span": {"start": start, "end_exclusive": end},
                        "derivation_offset_is_locator": False,
                    },
                    "mapping": mapping,
                    "field_observations": values,
                    "representative_comparison_id": representative.get("comparison_id"),
                }
            )
            if anchor.get("match_mode") == "group":
                candidate_fields[-1]["locator"]["field_offset_in_group"] = start - anchor["group_start"]

    kinds = {item["kind"] for item in candidate_fields}
    literal_candidates = [item for item in candidate_fields if item["kind"] == "literal_operand_reference"]
    target_candidates = [item for item in candidate_fields if item["kind"] == "target_operand_reference"]
    status = "supported" if len(literal_candidates) == 1 and target_candidates else "inconclusive"
    all_offsets = [
        set(range(field["start"], field["end_exclusive"]))
        for field in candidate_fields
    ]
    if any(left & right for index, left in enumerate(all_offsets) for right in all_offsets[index + 1 :]):
        status = "inconclusive"
        diagnostics["rejection"] = "candidate fields overlap or duplicate offsets"
    return {
        "status": status,
        "candidate_fields": candidate_fields,
        "diagnostics": diagnostics,
    }


def _validate_derivation_report(report: dict[str, object]) -> None:
    if report.get("result_class") != "metadata":
        raise ValueError("operand evidence report must remain metadata")
    if report.get("operand_evidence", {}).get("status") != "supported":
        raise ValueError("operand evidence is not supported")
    cases = report.get("cases", {})
    manifest_cases = [item for item in report["manifest"]["cases"] if item.get("role") == "derivation"]
    if len(manifest_cases) != DERIVATION_CASE_COUNT:
        raise ValueError("expected exactly eight derivation cases")
    if any(cases[item["case_id"]]["observation_count"] != OBSERVATIONS_PER_CASE for item in manifest_cases):
        raise ValueError("derivation observations are incomplete")
    sizes = {
        size
        for item in manifest_cases
        for size in cases[item["case_id"]].get("observed_sizes", [])
    }
    if len(sizes) != 1:
        raise ValueError("derivation R-code sizes are not identical")
    derivation_deltas = [item for item in report["case_deltas"] if item.get("role") == "derivation"]
    if len(derivation_deltas) != 8:
        raise ValueError("expected eight derivation comparisons")
    for delta in derivation_deltas:
        if delta.get("classification") != "observed" or delta.get("cross_pair_support") != CROSS_PAIR_SUPPORT:
            raise ValueError(f"comparison {delta.get('comparison_id')} lacks full stable support")


def build_frozen_rule(
    report: dict[str, object],
    evidence_report_sha256: str,
    holdout_manifest: dict[str, object],
) -> dict[str, object]:
    """Freeze only a complete derivation; holdout bytes remain unobserved."""
    _validate_derivation_report(report)
    holdouts = [item for item in holdout_manifest.get("cases", []) if item.get("role") == "holdout"]
    if len(holdouts) != 2:
        raise ValueError("expected exactly two sealed holdout cases")
    candidate_fields = report["operand_evidence"]["candidate_fields"]
    by_kind = {
        "literal_operand_reference": [item for item in candidate_fields if item["kind"] == "literal_operand_reference"],
        "target_operand_reference": [item for item in candidate_fields if item["kind"] == "target_operand_reference"],
    }
    expected_fields = {
        item["case_id"]: {
            "target": [field["mapping"][item["target"]] for field in by_kind["target_operand_reference"]],
            "literal": by_kind["literal_operand_reference"][0]["mapping"][str(item["literal_value"])],
        }
        for item in holdouts
    }
    profile = dict(report["profile"])
    profile["profile_fingerprint_sha256"] = profile_fingerprint(profile)
    return {
        "format": RULE_FORMAT,
        "rule_id": RULE_ID,
        "freeze_state": "frozen-pre-holdout",
        "result_class": "metadata",
        "claim": "Profile-scoped candidate ASSIGN operand-reference fields only; no opcode or source reconstruction.",
        "profile": profile,
        "oracle_policy": report["manifest"]["oracle_policy"],
        "scope": {
            "source_construct": "ASSIGN",
            "source_literal_type": "INTEGER",
            "target_variable_family": "sampleA..sampleD",
            "literal_values": [101, 257, 513, 769],
            "literal_pool_boundary": "not_identified",
            "instruction_boundary": "not_identified",
            "opcode": "not_identified",
            "procedure_body_recovery": "not_identified",
        },
        "candidate_fields": candidate_fields,
        "derivation": {
            "manifest_sha256": report["profile"]["manifest_sha256"],
            "evidence_report_sha256": evidence_report_sha256,
            "batches": report["batches"],
            "repeats_per_batch": report["repeats_per_batch"],
            "required_observations_per_case": OBSERVATIONS_PER_CASE,
            "required_cross_pair_support": CROSS_PAIR_SUPPORT,
            "case_ids": [item["case_id"] for item in report["manifest"]["cases"]],
            "holdout_r_code_observation_count_at_freeze": 0,
        },
        "preregistered_holdouts": [
            {
                "case_id": item["case_id"],
                "target": item["target"],
                "literal_value": item["literal_value"],
                "source_sha256": item["source_sha256"],
                "expected_fields": expected_fields[item["case_id"]],
                "required_batches": 2,
                "required_repeats_per_batch": 5,
                "required_observations": 10,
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
    assert_safe_output_file(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_canonical(rule))
    return file_sha256(path)


def validate_frozen_rule(rule: dict[str, object]) -> None:
    if rule.get("format") != RULE_FORMAT or rule.get("freeze_state") != "frozen-pre-holdout":
        raise ValueError("unsupported or mutable frozen ASSIGN operand rule")
    if rule.get("result_class") != "metadata":
        raise ValueError("frozen ASSIGN operand rule must remain metadata")
    profile = rule.get("profile", {})
    if profile_fingerprint(profile) != profile.get("profile_fingerprint_sha256"):
        raise ValueError("frozen ASSIGN operand profile fingerprint mismatch")
    oracle_policy = rule.get("oracle_policy", {})
    if oracle_policy.get("use") != "audit-only" or oracle_policy.get("parser_input") != "r-code-only":
        raise ValueError("invalid ASSIGN operand oracle policy")
    fields = rule.get("candidate_fields", [])
    kinds = {item.get("kind") for item in fields}
    if (
        len([item for item in fields if item.get("kind") == "literal_operand_reference"]) != 1
        or not [item for item in fields if item.get("kind") == "target_operand_reference"]
        or not kinds <= {"literal_operand_reference", "target_operand_reference"}
    ):
        raise ValueError("frozen rule must contain one literal and at least one target candidate")
    if len(rule.get("preregistered_holdouts", [])) != 2:
        raise ValueError("frozen rule must contain two holdouts")
    target_field_count = len([item for item in fields if item.get("kind") == "target_operand_reference"])
    for field in fields:
        locator = field.get("locator", {})
        if locator.get("required_match_count") != 1:
            raise ValueError("invalid candidate locator")
        if locator.get("match_mode") == "group":
            if int(locator.get("field_offset_in_group", -1)) + int(field.get("width_bytes", 0)) > int(locator.get("gap_length_bytes", 0)):
                raise ValueError("invalid grouped candidate locator")
        elif locator.get("gap_length_bytes") != field.get("width_bytes"):
            raise ValueError("invalid candidate locator")
        if len(field.get("mapping", {})) != 4:
            raise ValueError("candidate mapping must cover four observed values")
    for holdout in rule["preregistered_holdouts"]:
        expected = holdout.get("expected_fields", {})
        if len(expected.get("target", [])) != target_field_count or not expected.get("literal"):
            raise ValueError("holdout prediction shape does not match candidate fields")


def read_frozen_rule(path: Path, expected_sha256: str) -> dict[str, object]:
    data = path.read_bytes()
    actual = sha256(data).hexdigest()
    if actual != expected_sha256:
        raise ValueError("frozen ASSIGN operand rule SHA-256 mismatch")
    rule = json.loads(data.decode("utf-8"))
    validate_frozen_rule(rule)
    return rule


def locate_field(data: bytes, field: dict[str, object]) -> list[tuple[int, bytes]]:
    locator = field["locator"]
    before = bytes.fromhex(locator["before_hex"])
    after = bytes.fromhex(locator["after_hex"])
    width = int(locator["gap_length_bytes"])
    field_offset = int(locator.get("field_offset_in_group", 0))
    field_width = int(field.get("width_bytes", width))
    matches: list[tuple[int, bytes]] = []
    for start in range(0, len(data) - len(before) - width - len(after) + 1):
        if (
            data[start : start + len(before)] == before
            and data[start + len(before) + width : start + len(before) + width + len(after)] == after
        ):
            field_start = start + len(before) + field_offset
            matches.append((field_start, data[field_start : field_start + field_width]))
    return matches


def expected_holdout_fields(rule: dict[str, object], target: str, literal_value: int) -> dict[str, object]:
    fields = {
        "literal_operand_reference": [item for item in rule["candidate_fields"] if item["kind"] == "literal_operand_reference"],
        "target_operand_reference": [item for item in rule["candidate_fields"] if item["kind"] == "target_operand_reference"],
    }
    return {
        "target": [field["mapping"][target] for field in fields["target_operand_reference"]],
        "literal": fields["literal_operand_reference"][0]["mapping"][str(literal_value)],
    }
