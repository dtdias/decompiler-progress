import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from progress_decompiler.retained_evidence import (
    _candidate_location,
    _matrix_occurrence_verification,
    _matrix_segment_record,
    _matrix_signature_occurrences,
    revalidate_retained_assign_report,
)
from progress_decompiler.segments import RCODE_MAGIC, segment_byte_evidence


class RetainedEvidenceTests(unittest.TestCase):
    def test_matrix_signature_occurrences_keep_retained_identity(self) -> None:
        span = {
            "operation": "replace",
            "left_span": {"start": 4, "end": 5},
            "right_span": {"start": 4, "end": 5},
            "removed_hex": "aa",
            "added_hex": "bb",
            "anchor": {
                "status": "unique",
                "match_mode": "independent",
                "length": 4,
                "left_before_start": 0,
                "left_after_start": 5,
                "right_before_start": 0,
                "right_after_start": 5,
                "before_hex": "01020304",
                "after_hex": "05060708",
            },
        }
        runs = {}
        for mode in ("normal", "min-size"):
            for side in ("left", "right"):
                runs[(mode, "comparison", side, 1, 1)] = {
                    "run": {
                        "slot_id": f"{mode}/{side}",
                        "r_code_sha256": "a" * 64,
                        "segment_evidence": {
                            "ranges": [{
                                "range_id": "directory:1",
                                "kind": "action_code",
                                "source": "table",
                                "rule": "test",
                                "offset": 0,
                                "end_exclusive": 9,
                            }],
                        },
                    },
                    "data": bytes.fromhex("01020304" + ("aa" if side == "left" else "bb") + "05060708"),
                    "path": Path(f"{mode}-{side}.r"),
                }
                runs[(mode, "comparison", side, 1, 1)]["run"]["r_code_sha256"] = hashlib.sha256(
                    runs[(mode, "comparison", side, 1, 1)]["data"]
                ).hexdigest()

        result = _matrix_signature_occurrences(
            comparison_id="comparison",
            normal={"stable_delta": {"candidates": [span], "stable_delta_spans": [span]}},
            minimum={"stable_delta": {"candidates": [span], "stable_delta_spans": [span]}},
            runs_by_slot=runs,
            batches=1,
            repeats=1,
        )

        occurrence = result["candidate_common"][0]["normal"][0]
        self.assertEqual("comparison", occurrence["comparison_id"])
        self.assertEqual("left", occurrence["side"])
        self.assertEqual("normal/left", occurrence["slot_id"])
        self.assertEqual(
            hashlib.sha256(runs[("normal", "comparison", "left", 1, 1)]["data"]).hexdigest(),
            occurrence["r_code_sha256"],
        )
        self.assertEqual({"start": 4, "end": 5}, occurrence["offset"])
        self.assertEqual("directory:1", occurrence["segment"]["range_id"])
        self.assertEqual("unique", occurrence["anchor"]["status"])
        self.assertEqual(
            hashlib.sha256(bytes.fromhex("01020304")).hexdigest(),
            occurrence["anchor"]["before_sha256"],
        )
        self.assertEqual("verified", occurrence["verification"]["status"])
        self.assertEqual("verified", occurrence["verification"]["artifact"]["status"])
        self.assertEqual("verified", occurrence["verification"]["segment"]["status"])
        self.assertEqual("verified", occurrence["verification"]["changed_bytes"]["status"])
        self.assertEqual("verified", occurrence["verification"]["anchor"]["status"])
        self.assertEqual(
            "uncovered",
            _matrix_segment_record(runs[("normal", "comparison", "left", 1, 1)]["run"], 4, 10)["status"],
        )
        runs[("normal", "comparison", "left", 1, 1)]["run"]["segment_evidence"]["ranges"].append({
            "range_id": "directory:overlap",
            "kind": "action_code",
            "source": "table",
            "rule": "test",
            "offset": 1,
            "end_exclusive": 5,
        })
        self.assertEqual(
            "ambiguous",
            _matrix_segment_record(runs[("normal", "comparison", "left", 1, 1)]["run"], 4, 5)["status"],
        )
        preview_span = dict(span)
        preview_span["left_span"] = {"start": 4, "end": 7}
        preview_span["anchor"] = {"status": "unanchored"}
        preview_segment = {"status": "observed"}
        preview_verification = _matrix_occurrence_verification(
            runs[("normal", "comparison", "left", 1, 1)]["run"],
            runs[("normal", "comparison", "left", 1, 1)]["data"],
            preview_span,
            "left",
            4,
            7,
            preview_segment,
        )
        self.assertEqual("partial", preview_verification["status"])
        self.assertEqual("preview-only", preview_verification["changed_bytes"]["status"])

        mismatch_span = dict(span)
        mismatch_span["removed_hex"] = "ff"
        mismatch_span["anchor"] = {"status": "unanchored"}
        mismatch_verification = _matrix_occurrence_verification(
            runs[("normal", "comparison", "left", 1, 1)]["run"],
            runs[("normal", "comparison", "left", 1, 1)]["data"],
            mismatch_span,
            "left",
            4,
            5,
            preview_segment,
        )
        self.assertEqual("mismatch", mismatch_verification["status"])
        self.assertEqual("mismatch", mismatch_verification["changed_bytes"]["status"])

    def test_matrix_signature_occurrences_are_hash_seed_deterministic(self) -> None:
        script = r'''
import json
from pathlib import Path
from progress_decompiler.retained_evidence import _matrix_signature_occurrences

def span(operation, start):
    return {
        "operation": operation,
        "left_span": {"start": start, "end": start + 1},
        "right_span": {"start": start, "end": start + 1},
        "removed_hex": f"{start:02x}",
        "added_hex": f"{start + 1:02x}",
        "anchor": {
            "status": "unique",
            "match_mode": "independent",
            "length": 4,
            "left_before_start": 0,
            "left_after_start": start + 1,
            "right_before_start": 0,
            "right_after_start": start + 1,
            "before_hex": "01020304",
            "after_hex": "05060708",
        },
    }

spans = [span("z", 4), span("a", 2)]
runs = {}
for mode in ("normal", "min-size"):
    for side in ("left", "right"):
        runs[(mode, "comparison", side, 1, 1)] = {
            "run": {
                "slot_id": f"{mode}/{side}",
                "r_code_sha256": "a" * 64,
                "segment_evidence": {
                    "ranges": [{"range_id": "directory:1", "offset": 0, "end_exclusive": 8}]
                },
            },
            "data": bytes.fromhex("01020304" + ("04" if side == "left" else "05") + "05060708"),
            "path": Path(f"{mode}-{side}.r"),
        }
result = _matrix_signature_occurrences(
    comparison_id="comparison",
    normal={"stable_delta": {"candidates": spans, "stable_delta_spans": spans}},
    minimum={"stable_delta": {"candidates": list(reversed(spans)), "stable_delta_spans": list(reversed(spans))}},
    runs_by_slot=runs,
    batches=1,
    repeats=1,
)
print(json.dumps(result, sort_keys=True))
'''
        outputs = []
        environment = os.environ.copy()
        environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
        for seed in ("1", "2"):
            environment["PYTHONHASHSEED"] = seed
            completed = subprocess.run(
                [sys.executable, "-c", script],
                check=True,
                capture_output=True,
                text=True,
                env=environment,
            )
            outputs.append(completed.stdout)
        self.assertEqual(outputs[0], outputs[1])

    @staticmethod
    def _range(range_id: str, size: int) -> dict[str, object]:
        return {
            "range_id": range_id,
            "kind": "action_code" if range_id == "directory:1" else "procedure_segment_43",
            "source": "table",
            "rule": "segment_directory_entry_v1",
            "confidence": "structural",
            "offset": 0,
            "end_exclusive": size,
        }

    def test_candidate_location_maps_both_sides_and_rejects_range_disagreement(self) -> None:
        field = {
            "comparison_id": "comparison",
            "mode": "normal",
            "locator": {
                "before_hex": "4142",
                "after_hex": "4344",
                "left_gap_length_bytes": 2,
                "right_gap_length_bytes": 1,
                "derivation_observed_span": {
                    "left_start": 2,
                    "left_end_exclusive": 4,
                    "right_start": 2,
                    "right_end_exclusive": 3,
                }
            },
        }
        manifest = {
            "comparisons": [{
                "comparison_id": "comparison",
                "left_case": "left",
                "right_case": "right",
            }]
        }
        raw = {
            "normal": {
                "left": [b"AB12CD", b"XXAB12CD"],
                "right": [b"ABXCD", b"YABXCD"],
            }
        }
        ranges = {
            "normal": {
                "left": [
                    [self._range("directory:1", 6)],
                    [self._range("directory:43", 8)],
                ],
                "right": [
                    [self._range("directory:1", 5)],
                    [self._range("directory:1", 6)],
                ],
            }
        }

        result = _candidate_location(field, manifest, raw, ranges)

        self.assertEqual("ambiguous", result["status"])
        self.assertEqual(
            "candidate-range-identity-disagrees-across-observations",
            result["left"]["reason"],
        )
        self.assertEqual("covered", result["right"]["status"])
        self.assertEqual([2, 3], [
            result["right"]["observations"][0]["span"]["start"],
            result["right"]["observations"][1]["span"]["start"],
        ])

    def test_candidate_location_rejects_empty_and_out_of_bounds_spans(self) -> None:
        field = {
            "comparison_id": "comparison",
            "mode": "normal",
            "locator": {
                "before_hex": "4142",
                "after_hex": "4344",
                "gap_length_bytes": 2,
                "derivation_observed_span": {
                    "left_start": 2,
                    "left_end_exclusive": 2,
                    "right_start": 2,
                    "right_end_exclusive": 4,
                },
            },
        }
        manifest = {
            "comparisons": [{
                "comparison_id": "comparison",
                "left_case": "left",
                "right_case": "right",
            }]
        }
        raw = {"normal": {"left": [b"AB12CD"], "right": [b"AB12CD"]}}
        ranges = {
            "normal": {
                "left": [[self._range("directory:1", 6)]],
                "right": [[self._range("directory:1", 6)]],
            }
        }

        result = _candidate_location(field, manifest, raw, ranges)

        self.assertEqual("unknown", result["status"])
        self.assertEqual("candidate-span-invalid", result["left"]["reason"])

        field["locator"]["derivation_observed_span"]["left_start"] = 2
        field["locator"]["derivation_observed_span"]["left_end_exclusive"] = 4
        field["locator"]["derivation_observed_span"]["right_start"] = 2
        field["locator"]["derivation_observed_span"]["right_end_exclusive"] = 8

        result = _candidate_location(field, manifest, raw, ranges)

        self.assertEqual("unknown", result["status"])
        self.assertEqual("candidate-span-out-of-bounds", result["right"]["reason"])

    def test_candidate_location_requires_expected_observation_count(self) -> None:
        field = {
            "comparison_id": "comparison",
            "mode": "normal",
            "locator": {
                "before_hex": "4142",
                "after_hex": "4344",
                "gap_length_bytes": 2,
                "derivation_observed_span": {
                    "left_start": 2,
                    "left_end_exclusive": 4,
                    "right_start": 2,
                    "right_end_exclusive": 4,
                },
            },
        }
        manifest = {
            "comparisons": [{
                "comparison_id": "comparison",
                "left_case": "left",
                "right_case": "right",
            }]
        }
        raw = {"normal": {"left": [b"AB12CD"], "right": [b"AB34CD"]}}
        ranges = {
            "normal": {
                "left": [[self._range("directory:1", 6)]],
                "right": [[self._range("directory:1", 6)]],
            }
        }

        result = _candidate_location(
            field,
            manifest,
            raw,
            ranges,
            {("normal", "left"): 2, ("normal", "right"): 2},
        )

        self.assertEqual("unknown", result["status"])
        self.assertEqual("candidate-observation-count-incomplete", result["left"]["reason"])

    def test_candidate_location_rejects_canonical_and_range_bounds_mismatch(self) -> None:
        field = {
            "comparison_id": "comparison",
            "mode": "normal",
            "locator": {
                "before_hex": "4142",
                "after_hex": "4344",
                "gap_length_bytes": 2,
                "derivation_observed_span": {
                    "left_start": 1,
                    "left_end_exclusive": 3,
                    "right_start": 2,
                    "right_end_exclusive": 4,
                },
            },
        }
        manifest = {
            "comparisons": [{
                "comparison_id": "comparison",
                "left_case": "left",
                "right_case": "right",
            }]
        }
        raw = {"normal": {"left": [b"AB12CD"], "right": [b"AB12CD"]}}
        ranges = {
            "normal": {
                "left": [[self._range("directory:1", 99)]],
                "right": [[self._range("directory:1", 6)]],
            }
        }

        result = _candidate_location(field, manifest, raw, ranges)

        self.assertEqual("unknown", result["status"])
        self.assertEqual("candidate-canonical-span-mismatch", result["left"]["reason"])

        field["locator"]["derivation_observed_span"]["left_start"] = 2
        field["locator"]["derivation_observed_span"]["left_end_exclusive"] = 4
        result = _candidate_location(field, manifest, raw, ranges)

        self.assertEqual("unknown", result["status"])
        self.assertEqual("candidate-range-out-of-bounds", result["left"]["reason"])

    @staticmethod
    def _rcode() -> bytes:
        data = bytearray(320)
        data[:4] = RCODE_MAGIC
        data[0x38 : 0x3C] = (112).to_bytes(4, "little")
        table = (160, 176, 192, 160, 16, 16, 16, 0)
        for index, value in enumerate(table):
            data[112 + index * 4 : 116 + index * 4] = value.to_bytes(4, "little")
        data[144:156] = b"\x01\x00\x00\x00\xf0\x00\x00\x00\x10\x00\x00\x00"
        return bytes(data)

    @staticmethod
    def _drop_provenance(value: object) -> object:
        if isinstance(value, dict):
            return {
                key: RetainedEvidenceTests._drop_provenance(item)
                for key, item in value.items()
                if key not in {"source_field_offsets", "table_offset"}
            }
        if isinstance(value, list):
            return [RetainedEvidenceTests._drop_provenance(item) for item in value]
        return value

    def _write_fixture(self, root: Path, *, legacy_report: bool = False) -> Path:
        data = self._rcode()
        r_code = root / "raw-artifacts" / "normal" / "program.r"
        r_code.parent.mkdir(parents=True)
        r_code.write_bytes(data)
        sidecar = root / "raw-artifacts" / "normal" / "program.listing"
        sidecar.write_bytes(b"LISTING\n")
        evidence = segment_byte_evidence(data)
        if legacy_report:
            evidence = self._drop_provenance(evidence)
        identity = {"path": "raw-artifacts/normal/program.r", "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        sidecar_identity = {
            "path": "raw-artifacts/normal/program.listing",
            "size": sidecar.stat().st_size,
            "sha256": hashlib.sha256(sidecar.read_bytes()).hexdigest(),
        }
        report = {
            "manifest": {"cases": [], "comparisons": []},
            "runs": [
                {
                    "slot_id": "normal/program",
                    "mode": "normal",
                    "case_id": "program",
                    "r_code_size": len(data),
                    "r_code_sha256": identity["sha256"],
                    "segment_evidence": evidence,
                    "artifacts": {
                        "status": "retained",
                        "r_code": identity,
                        "sidecars": {"listing": sidecar_identity},
                    },
                }
            ],
            "mode_reports": {
                "normal": {"case_deltas": [], "segment_case_deltas": []},
            },
        }
        report_path = root / "report.json"
        report_path.write_text(json.dumps(report), encoding="utf-8")
        return report_path

    @staticmethod
    def _declare_contract(report_path: Path, *, repeats: int = 10) -> None:
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["modes"] = ["normal"]
        report["batches"] = 1
        report["repeats_per_batch"] = repeats
        report["manifest"]["compile_modes"] = ["normal"]
        report["manifest"]["cases"] = [{"case_id": "program", "axis": "synthetic"}]
        template = report["runs"][0]
        report["runs"] = []
        for repeat in range(1, repeats + 1):
            run = dict(template)
            run["batch"] = 1
            run["repeat"] = repeat
            run["slot_id"] = f"normal/batch-1/repeat-{repeat}/program"
            report["runs"].append(run)
        report_path.write_text(json.dumps(report), encoding="utf-8")

    def test_revalidates_current_report_schema(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result = revalidate_retained_assign_report(
                self._write_fixture(root), artifact_root=root
            )

        self.assertTrue(result["complete"])
        self.assertEqual("exact", result["compatibility_policy"])
        self.assertEqual({"normal": 1}, result["runs"]["modes"])
        self.assertEqual(1, result["runs"]["admitted"])
        self.assertEqual({"expected": 1, "checked": 1}, result["sidecars"])
        self.assertEqual({"observed": 1}, result["segment_evidence"]["statuses"])

    def test_revalidates_legacy_report_without_provenance_fields(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result = revalidate_retained_assign_report(
                self._write_fixture(root, legacy_report=True), artifact_root=root
            )

        self.assertTrue(result["complete"])
        self.assertEqual(
            "legacy-report-omits-provenance-fields",
            result["compatibility_policy"],
        )

    def test_reports_hash_mismatch_without_promoting_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = self._write_fixture(root)
            (root / "raw-artifacts" / "normal" / "program.r").write_bytes(
                self._rcode()[:-1]
            )
            result = revalidate_retained_assign_report(report_path, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertTrue(any(item["reason"] == "sha256-mismatch" for item in result["errors"]))
        self.assertTrue(any(item["reason"] == "segment-evidence-mismatch" for item in result["errors"]))
        self.assertEqual(0, result["runs"]["admitted"])

    def test_missing_segment_evidence_is_not_admitted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = self._write_fixture(root)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            report["runs"][0].pop("segment_evidence")
            report_path.write_text(json.dumps(report), encoding="utf-8")
            result = revalidate_retained_assign_report(report_path, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertTrue(any(item["reason"] == "stored-segment-evidence-missing" for item in result["errors"]))
        self.assertEqual(0, result["runs"]["admitted"])

    def test_declared_contract_admits_exact_slot(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = self._write_fixture(root)
            self._declare_contract(report_path)
            result = revalidate_retained_assign_report(report_path, artifact_root=root)

        self.assertTrue(result["complete"])
        self.assertEqual(
            {"expected": 10, "checked": 10, "admitted": 10, "modes": {"normal": 10}},
            result["runs"],
        )

    def test_declared_contract_rejects_duplicate_slot(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = self._write_fixture(root)
            self._declare_contract(report_path)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            report["runs"].append(dict(report["runs"][0]))
            report_path.write_text(json.dumps(report), encoding="utf-8")
            result = revalidate_retained_assign_report(report_path, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertTrue(any(item["reason"] == "declared-slot-duplicate" for item in result["errors"]))
        self.assertEqual(10, result["runs"]["admitted"])

    def test_declared_contract_rejects_missing_slot_and_unadmitted_hash(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = self._write_fixture(root)
            self._declare_contract(report_path)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            report["runs"] = report["runs"][:1]
            report_path.write_text(json.dumps(report), encoding="utf-8")
            (root / "raw-artifacts" / "normal" / "program.r").write_bytes(
                self._rcode()[:-1]
            )
            result = revalidate_retained_assign_report(report_path, artifact_root=root)

        self.assertFalse(result["complete"])
        reasons = {item["reason"] for item in result["errors"]}
        self.assertIn("declared-slots-missing", reasons)
        self.assertIn("declared-slots-not-admitted", reasons)
        self.assertEqual(0, result["runs"]["admitted"])

    def test_declared_contract_rejects_invalid_declaration_without_admission(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = self._write_fixture(root)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            report["modes"] = ["normal"]
            report["batches"] = 1
            report["manifest"]["cases"] = []
            report_path.write_text(json.dumps(report), encoding="utf-8")
            result = revalidate_retained_assign_report(report_path, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertTrue(any(item["reason"] == "declared-slot-contract-invalid" for item in result["errors"]))
        self.assertEqual(0, result["runs"]["admitted"])

    def test_declared_contract_rejects_slot_id_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = self._write_fixture(root)
            self._declare_contract(report_path)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            report["runs"][0]["slot_id"] = "normal/wrong-slot"
            report_path.write_text(json.dumps(report), encoding="utf-8")
            result = revalidate_retained_assign_report(report_path, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertTrue(any(item["reason"] == "declared-slot-id-mismatch" for item in result["errors"]))
        self.assertEqual(9, result["runs"]["admitted"])

    def test_declared_contract_rejects_unexpected_coordinates(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = self._write_fixture(root)
            self._declare_contract(report_path)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            report["runs"][0]["batch"] = 2
            report["runs"][0]["slot_id"] = "normal/batch-2/repeat-1/program"
            report_path.write_text(json.dumps(report), encoding="utf-8")
            result = revalidate_retained_assign_report(report_path, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertTrue(any(item["reason"] == "declared-slot-unexpected" for item in result["errors"]))
        self.assertEqual(9, result["runs"]["admitted"])

    def test_sidecar_hash_mismatch_is_not_admitted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = self._write_fixture(root)
            (root / "raw-artifacts" / "normal" / "program.listing").write_bytes(b"TAMPERED\n")
            result = revalidate_retained_assign_report(report_path, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertTrue(any(item["reason"] == "sha256-mismatch" for item in result["errors"]))
        self.assertEqual(0, result["runs"]["admitted"])

    def test_missing_sidecar_record_is_not_admitted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = self._write_fixture(root)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            report["runs"][0]["artifacts"].pop("sidecars")
            report_path.write_text(json.dumps(report), encoding="utf-8")
            result = revalidate_retained_assign_report(report_path, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertTrue(any(item["reason"] == "sidecar-record-missing" for item in result["errors"]))
        self.assertEqual(0, result["runs"]["admitted"])

    def test_missing_declared_case_is_not_admitted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = self._write_fixture(root)
            self._declare_contract(report_path)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            report["runs"] = []
            report_path.write_text(json.dumps(report), encoding="utf-8")
            result = revalidate_retained_assign_report(report_path, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertTrue(any(item["reason"] == "declared-slots-missing" for item in result["errors"]))
        self.assertEqual(0, result["runs"]["admitted"])

    def test_rejects_artifact_path_escape(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report_path = self._write_fixture(root)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            report["runs"][0]["artifacts"]["r_code"]["path"] = "../program.r"
            report_path.write_text(json.dumps(report), encoding="utf-8")
            result = revalidate_retained_assign_report(report_path, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertTrue(any("escapes root" in item["reason"] for item in result["errors"]))


if __name__ == "__main__":
    unittest.main()
