import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from progress_decompiler.retained_evidence import _candidate_location, revalidate_retained_assign_report
from progress_decompiler.segments import RCODE_MAGIC, segment_byte_evidence


class RetainedEvidenceTests(unittest.TestCase):
    def test_candidate_location_requires_same_range_across_observations(self) -> None:
        field = {
            "comparison_id": "comparison",
            "mode": "normal",
            "locator": {
                "derivation_observed_span": {
                    "left_start": 10,
                    "left_end_exclusive": 12,
                }
            },
        }
        manifest = {
            "comparisons": [{
                "comparison_id": "comparison",
                "left_case": "case",
            }]
        }
        ranges = {
            "normal": {
                "case": [[
                    {
                        "range_id": "directory:1",
                        "kind": "action_code",
                        "source": "table",
                        "offset": 0,
                        "end_exclusive": 20,
                    }
                ], [
                    {
                        "range_id": "directory:43",
                        "kind": "procedure_segment_43",
                        "source": "table",
                        "offset": 0,
                        "end_exclusive": 20,
                    }
                ]]
            }
        }

        result = _candidate_location(field, manifest, ranges)

        self.assertEqual("ambiguous", result["status"])
        self.assertEqual(
            "candidate-range-identity-disagrees-across-observations",
            result["reason"],
        )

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

    def test_revalidates_current_report_schema(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result = revalidate_retained_assign_report(
                self._write_fixture(root), artifact_root=root
            )

        self.assertTrue(result["complete"])
        self.assertEqual("exact", result["compatibility_policy"])
        self.assertEqual({"normal": 1}, result["runs"]["modes"])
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
