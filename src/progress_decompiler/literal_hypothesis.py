"""Frozen, profile-scoped candidate literal encoding and blind validation."""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path

from .encoding import write_bytes_atomically
from .samples import assert_safe_output_directory

RULE_FORMAT = "progress-r-frozen-literal-hypothesis-v1"
RULE_ID = "oe-12.2.15-assign-integer-candidate-literal-field-v1"


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def profile_fingerprint(profile: dict[str, object]) -> str:
    selected = {
        key: profile[key]
        for key in ("openedge_version", "executable_sha256", "driver_sha256", "flags", "platform")
    }
    if "compile_mode" in profile:
        selected["compile_mode"] = profile["compile_mode"]
    if "toolchain" in profile:
        selected["toolchain"] = profile["toolchain"]
    return sha256(_canonical(selected)).hexdigest()


def encode_positive_integer_little_endian(value: int) -> bytes:
    if value < 0 or value > 0xFFFF:
        raise ValueError("candidate codec accepts only unsigned values from 0 through 65535")
    return bytes((value & 0xFF, (value >> 8) & 0xFF))


def _spans(delta: dict[str, object]) -> set[int]:
    result: set[int] = set()
    for span in delta.get("stable_delta_spans", []):
        result.update(range(span["left_span"]["start"], span["left_span"]["end"]))
    return result


def _find_literal_field(report: dict[str, object]) -> tuple[int, int]:
    literal = [_spans(item) for item in report["case_deltas"] if item.get("changed_axis") == "literal" and item.get("role") == "derivation"]
    target = [_spans(item) for item in report["case_deltas"] if item.get("changed_axis") == "target" and item.get("role") == "derivation"]
    if len(literal) != 3 or len(target) != 1:
        raise ValueError("expected three literal and one target derivation comparisons")
    candidates = set.union(*literal) - set.union(*target)
    if len(candidates) != 2 or candidates != set(range(min(candidates), min(candidates) + 2)):
        raise ValueError("literal-only candidate is not one contiguous two-byte region")
    return min(candidates), min(candidates) + 2


def _field_hex(report: dict[str, object], case_id: str) -> str:
    fields = report.get("field_observations", {}).get(case_id, [])
    if len(fields) != 1:
        raise ValueError(f"case {case_id} does not have one stable field observation")
    return fields[0]


def build_frozen_rule(report: dict[str, object], evidence_report_sha256: str) -> dict[str, object]:
    if report.get("result_class") != "metadata":
        raise ValueError("stability report must remain metadata")
    start, end = _find_literal_field(report)
    expected = {
        "assign_a_101": "6500",
        "assign_a_102": "6600",
        "assign_a_257": "0101",
        "assign_b_101": "6500",
    }
    cases = []
    for item in report["manifest"]["cases"]:
        if item.get("changed_axis") == "holdout":
            continue
        case_id = item["case_id"]
        actual = _field_hex(report, case_id)
        if actual != expected[case_id]:
            raise ValueError(f"unexpected candidate field for {case_id}: {actual}")
        cases.append({
            "case_id": case_id,
            "target": item["target"],
            "literal_value": item["literal_value"],
            "source_sha256": item["source_sha256"],
            "field_hex": actual,
            "observation_count": report["cases"][case_id]["observation_count"],
        })
    if len(cases) != 4 or any(item["observation_count"] != 10 for item in cases):
        raise ValueError("derivation observations are incomplete")
    boundary = next(item for item in report["case_deltas"] if item.get("comparison_id") == "literal_boundary")
    candidate = next(item for item in boundary["stable_delta_spans"] if item["left_span"] == {"start": start, "end": end})
    anchor = candidate["anchor"]
    if anchor.get("status") != "unique":
        raise ValueError("candidate has no unique stable anchor")
    profile = dict(report["profile"])
    profile["profile_fingerprint_sha256"] = profile_fingerprint(profile)
    return {
        "format": RULE_FORMAT,
        "rule_id": RULE_ID,
        "freeze_state": "frozen-pre-holdout",
        "result_class": "metadata",
        "claim": "Profile-scoped candidate literal-storage encoding only; no instruction operand, opcode, procedure-body recovery, or source reconstruction.",
        "profile": profile,
        "scope": {
            "source_construct": "ASSIGN",
            "source_literal_type": "INTEGER",
            "storage_classification": "candidate_literal_pool_value_octets",
            "observed_value_octet_count": 2,
            "literal_entry_width": "unknown",
            "signedness": "unknown",
            "instruction_boundary": "not_identified",
            "instruction_operand": "not_identified",
            "opcode": "not_identified",
        },
        "locator": {
            "kind": "unique_stable_anchor_pair_with_fixed_gap_v1",
            "before_hex": anchor["before_hex"],
            "before_length_bytes": anchor["length"],
            "gap_length_bytes": 2,
            "after_hex": anchor["after_hex"],
            "after_length_bytes": anchor["length"],
            "required_match_count": 1,
            "derivation_observed_span": {"start": start, "end_exclusive": end},
            "derivation_offset_is_locator": False,
        },
        "codec_hypothesis": {
            "kind": "positive_integer_base256_little_endian_v1",
            "octets": [
                {"index": 0, "operation": "value_mod_256"},
                {"index": 1, "operation": "floor_value_div_256_mod_256"},
            ],
            "observed_values": [101, 102, 257],
            "allowed_unseen_predictions": [513],
        },
        "derivation": {
            "manifest_sha256": report["profile"]["manifest_sha256"],
            "evidence_report_sha256": evidence_report_sha256,
            "batches": report["batches"],
            "repeats_per_batch": report["repeats_per_batch"],
            "required_observations_per_case": 10,
            "required_cross_pair_support": 100,
            "observed_r_code_size_bytes": report["cases"]["assign_a_101"]["observed_sizes"][0],
            "cases": cases,
            "excluded_case_ids": ["assign_b_513"],
            "holdout_r_code_observation_count_at_freeze": 0,
        },
        "preregistered_holdout": {
            "case_id": "assign_b_513",
            "target": "sampleB",
            "literal_value": 513,
            "source_sha256": next(item["source_sha256"] for item in report["manifest"]["cases"] if item["case_id"] == "assign_b_513"),
            "expected_hex": encode_positive_integer_little_endian(513).hex(),
            "required_batches": 2,
            "required_repeats_per_batch": 5,
            "required_observations": 10,
        },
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


def read_frozen_rule(path: Path, expected_sha256: str) -> dict[str, object]:
    data = path.read_bytes()
    actual = sha256(data).hexdigest()
    if actual != expected_sha256:
        raise ValueError("frozen rule SHA-256 mismatch")
    rule = json.loads(data.decode("utf-8"))
    if rule.get("format") != RULE_FORMAT or rule.get("freeze_state") != "frozen-pre-holdout":
        raise ValueError("unsupported or mutable frozen rule")
    return rule


def locate_candidate(data: bytes, rule: dict[str, object]) -> list[tuple[int, bytes]]:
    locator = rule["locator"]
    before = bytes.fromhex(locator["before_hex"])
    after = bytes.fromhex(locator["after_hex"])
    matches: list[tuple[int, bytes]] = []
    width = locator["gap_length_bytes"]
    for start in range(0, len(data) - len(before) - width - len(after) + 1):
        if data[start : start + len(before)] == before and data[start + len(before) + width : start + len(before) + width + len(after)] == after:
            field_start = start + len(before)
            matches.append((field_start, data[field_start : field_start + width]))
    return matches
