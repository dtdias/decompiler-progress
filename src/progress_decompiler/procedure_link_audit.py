"""Audit structural procedure-to-range links over retained R-code artifacts."""

from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from .binary_reader import BoundedBinary
from .procedure_links import (
    link_procedure_records_to_code_ranges,
    procedure_code_links_as_dict,
)
from .procedure_records import parse_proc_records, records_as_dict
from .retained_evidence import _declared_observation_contract
from .segments import parse_segments_from_bytes, verified_segment_ranges


AUDIT_FORMAT = "progress-r-procedure-link-audit-v1"


def _resolve_retained_path(root: Path, value: object) -> Path:
    if not isinstance(value, str) or not value:
        raise ValueError("retained artifact path must be non-empty text")
    relative = Path(value)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"retained artifact path escapes root: {value}")
    resolved_root = root.resolve()
    resolved = (resolved_root / relative).resolve()
    if resolved != resolved_root and resolved_root not in resolved.parents:
        raise ValueError(f"retained artifact path escapes root: {value}")
    return resolved


def _range_evidence(data: bytes, ranges: tuple) -> list[dict[str, object]]:
    return [
        {
            **item.as_dict(),
            "sha256": sha256(data[item.offset : item.end]).hexdigest(),
        }
        for item in ranges
    ]


def audit_retained_procedure_links(
    report_path: Path,
    *,
    artifact_root: Path | None = None,
) -> dict[str, object]:
    """Audit every retained R-code artifact without executing compiled input."""
    report_path = report_path.resolve()
    report_bytes = report_path.read_bytes()
    report = json.loads(report_bytes.decode("utf-8"))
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
    contract_reason = contract.get("reason")
    contract_invalid = not contract_available and contract_reason != "not-declared"
    if contract_invalid:
        errors.append(
            {
                "label": "matrix",
                "reason": "declared-slot-contract-invalid",
                "detail": contract_reason,
            }
        )
    expected_slots = set(contract.get("expected_slots", set())) if contract_available else set()
    expected_runs = (
        int(contract["expected_run_count"])
        if contract_available
        else len(report["runs"])
    )
    seen_slots: set[tuple[str, str, int, int]] = set()
    admitted_slots: set[tuple[str, str, int, int]] = set()
    run_reports: list[dict[str, object]] = []
    status_counts: Counter[str] = Counter()
    relation_counts: Counter[str] = Counter()
    range_counts: Counter[str] = Counter()
    procedure_counts: Counter[str] = Counter()
    checked = 0
    admitted = 0
    rejected = 0

    for index, run in enumerate(report["runs"]):
        label = str(run.get("slot_id", f"run[{index}]")) if isinstance(run, dict) else f"run[{index}]"
        run_report: dict[str, object] = {
            "slot_id": run.get("slot_id") if isinstance(run, dict) else None,
            "mode": run.get("mode") if isinstance(run, dict) else None,
            "case_id": run.get("case_id") if isinstance(run, dict) else None,
            "status": "rejected",
            "errors": [],
            "procedure_records": [],
            "procedure_code_links": [],
            "segment_ranges": [],
        }
        run_errors: list[dict[str, object]] = []
        run_valid = not contract_invalid
        if contract_invalid:
            run_errors.append(
                {
                    "reason": "declared-slot-contract-invalid",
                    "detail": contract_reason,
                }
            )
        slot_key: tuple[str, str, int, int] | None = None
        try:
            if not isinstance(run, dict):
                raise ValueError("run is not an object")
            if contract_available:
                mode = run.get("mode")
                case_id = run.get("case_id")
                batch = run.get("batch")
                repeat = run.get("repeat")
                if (
                    not isinstance(mode, str)
                    or not isinstance(case_id, str)
                    or not isinstance(batch, int)
                    or isinstance(batch, bool)
                    or not isinstance(repeat, int)
                    or isinstance(repeat, bool)
                ):
                    run_errors.append({"reason": "declared-slot-coordinates-invalid"})
                    run_valid = False
                else:
                    slot_key = (mode, case_id, batch, repeat)
                    if slot_key not in expected_slots:
                        run_errors.append(
                            {
                                "reason": "declared-slot-unexpected",
                                "slot": list(slot_key),
                            }
                        )
                        run_valid = False
                    if slot_key in seen_slots:
                        run_errors.append(
                            {
                                "reason": "declared-slot-duplicate",
                                "slot": list(slot_key),
                            }
                        )
                        run_valid = False
                    seen_slots.add(slot_key)
                    expected_slot_id = f"{mode}/batch-{batch}/repeat-{repeat}/{case_id}"
                    if run.get("slot_id") != expected_slot_id:
                        run_errors.append(
                            {
                                "reason": "declared-slot-id-mismatch",
                                "expected": expected_slot_id,
                                "actual": run.get("slot_id"),
                            }
                        )
                        run_valid = False
            artifacts = run.get("artifacts")
            if not isinstance(artifacts, dict):
                raise ValueError("artifacts are missing")
            expected = artifacts.get("r_code")
            if not isinstance(expected, dict):
                raise ValueError("retained r_code identity is missing")
            expected_size = expected.get("size")
            expected_sha256 = expected.get("sha256")
            if (
                not isinstance(expected_size, int)
                or isinstance(expected_size, bool)
                or expected_size < 0
            ):
                raise ValueError("retained r_code size is invalid")
            if not isinstance(expected_sha256, str) or not re.fullmatch(
                r"[0-9a-f]{64}", expected_sha256
            ):
                raise ValueError("retained r_code sha256 is invalid")
            path = _resolve_retained_path(artifact_root, expected.get("path"))
            binary = BoundedBinary.read(path)
            actual_sha256 = sha256(binary.data).hexdigest()
            if expected_size != binary.size:
                run_errors.append(
                    {
                        "reason": "r-code-size-mismatch",
                        "expected": expected_size,
                        "actual": binary.size,
                    }
                )
            if expected_sha256 != actual_sha256:
                run_errors.append(
                    {
                        "reason": "r-code-sha256-mismatch",
                        "expected": expected_sha256,
                        "actual": actual_sha256,
                    }
                )
            segment_map = parse_segments_from_bytes(binary.data)
            if segment_map.fixed_table is None:
                raise ValueError("verified fixed segment table is absent")
            ranges = verified_segment_ranges(segment_map)
            records = parse_proc_records(binary.data)
            links = link_procedure_records_to_code_ranges(records, binary.data, ranges)
            admitted_run = run_valid and not run_errors
            run_report.update(
                {
                    "status": "admitted" if admitted_run else "rejected",
                    "r_code": {
                        "path": str(path),
                        "size": binary.size,
                        "sha256": actual_sha256,
                    },
                    "procedure_records": records_as_dict(records),
                    "procedure_code_links": procedure_code_links_as_dict(links),
                    "segment_ranges": _range_evidence(binary.data, ranges),
                }
            )
            checked += 1
            if admitted_run:
                for link in links:
                    status_counts[link.status] += 1
                    relation_counts[link.relation] += 1
                    for item in link.candidate_ranges:
                        range_counts[item.range_id] += 1
                procedure_counts[str(len(records))] += 1
                admitted += 1
                if slot_key is not None:
                    admitted_slots.add(slot_key)
        except (OSError, TypeError, ValueError) as error:
            run_errors.append({"reason": str(error)})
        run_report["errors"] = run_errors
        if run_errors:
            rejected += 1
            errors.extend({"slot_id": label, **item} for item in run_errors)
        run_reports.append(run_report)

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

    return {
        "format": AUDIT_FORMAT,
        "result_class": "metadata",
        "claim": (
            "Structural procedure-to-range candidates over hash-checked retained R-code; "
            "no procedure body, instruction boundary, opcode, operand, or execution order claimed."
        ),
        "source_report": {
            "path": str(report_path),
            "size": len(report_bytes),
            "sha256": sha256(report_bytes).hexdigest(),
        },
        "artifact_root": str(artifact_root),
        "slot_contract": {
            "status": (
                "declared"
                if contract_available
                else "invalid"
                if contract_invalid
                else "not-declared"
            ),
            "reason": contract_reason,
            "expected_runs": expected_runs,
        },
        "runs": {
            "expected": expected_runs,
            "checked": checked,
            "admitted": admitted,
            "rejected": rejected,
        },
        "coverage": {
            "procedure_record_count_by_run": dict(sorted(procedure_counts.items())),
            "link_status_counts": dict(sorted(status_counts.items())),
            "link_relation_counts": dict(sorted(relation_counts.items())),
            "candidate_range_refs": dict(sorted(range_counts.items())),
        },
        "run_reports": run_reports,
        "errors": errors,
        "complete": (
            checked == expected_runs
            and admitted == expected_runs
            and (not contract_available or admitted_slots == expected_slots)
            and not errors
        ),
    }
