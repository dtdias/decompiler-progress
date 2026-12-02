import json
from hashlib import sha256
from pathlib import Path
import struct
import tempfile
import unittest
try:
    from reference_corpus import requires_reference
except ImportError:  # imported as tests.<module>
    from tests.reference_corpus import requires_reference

from progress_decompiler.procedure_link_audit import audit_retained_procedure_links
from progress_decompiler.segments import RCODE_MAGIC


REPO_ROOT = Path(__file__).resolve().parents[1]


class ProcedureLinkAuditTests(unittest.TestCase):
    @staticmethod
    def _declared_run(
        data: bytes,
        *,
        case_id: str = "matador",
        batch: int = 1,
        repeat: int = 1,
        size: int | None = None,
        digest: str | None = None,
    ) -> dict[str, object]:
        return {
            "slot_id": f"normal/batch-{batch}/repeat-{repeat}/{case_id}",
            "mode": "normal",
            "case_id": case_id,
            "batch": batch,
            "repeat": repeat,
            "artifacts": {
                "r_code": {
                    "path": "matador.r",
                    "size": len(data) if size is None else size,
                    "sha256": sha256(data).hexdigest() if digest is None else digest,
                }
            },
        }

    @staticmethod
    def _declared_report(runs: list[dict[str, object]], case_ids: list[str]) -> dict[str, object]:
        return {
            "modes": ["normal"],
            "batches": 1,
            "repeats_per_batch": 1,
            "manifest": {"cases": [{"case_id": case_id} for case_id in case_ids]},
            "runs": runs,
        }

    @requires_reference("matador.r")
    def test_audits_hash_pinned_matador_artifact(self) -> None:
        r_code = REPO_ROOT / "referencias" / "matador.r"
        data = r_code.read_bytes()
        source_report = {
            "format": "test-retained-report",
            "runs": [
                {
                    "slot_id": "normal/batch-1/repeat-1/matador",
                    "mode": "normal",
                    "case_id": "matador",
                    "artifacts": {
                        "r_code": {
                            "path": "matador.r",
                            "size": len(data),
                            "sha256": sha256(data).hexdigest(),
                        }
                    },
                }
            ],
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "matador.r").write_bytes(data)
            source = root / "source-report.json"
            source.write_text(json.dumps(source_report), encoding="utf-8")

            result = audit_retained_procedure_links(source, artifact_root=root)

        self.assertTrue(result["complete"])
        self.assertEqual(1, result["runs"]["admitted"])
        self.assertEqual({"12": 1}, result["coverage"]["procedure_record_count_by_run"])
        self.assertEqual(12, len(result["run_reports"][0]["procedure_code_links"]))

    @requires_reference("matador.r")
    def test_hash_mismatch_blocks_admission(self) -> None:
        data = (REPO_ROOT / "referencias" / "matador.r").read_bytes()
        source_report = {
            "runs": [
                {
                    "slot_id": "tampered",
                    "artifacts": {
                        "r_code": {
                            "path": "matador.r",
                            "size": len(data),
                            "sha256": "0" * 64,
                        }
                    },
                }
            ]
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "matador.r").write_bytes(data)
            source = root / "source-report.json"
            source.write_text(json.dumps(source_report), encoding="utf-8")

            result = audit_retained_procedure_links(source, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertEqual(0, result["runs"]["admitted"])
        self.assertTrue(any(item["reason"] == "r-code-sha256-mismatch" for item in result["errors"]))
        self.assertEqual({}, result["coverage"]["link_status_counts"])

    @requires_reference("matador.r")
    def test_declared_contract_rejects_missing_slot(self) -> None:
        data = (REPO_ROOT / "referencias" / "matador.r").read_bytes()
        source_report = self._declared_report(
            [self._declared_run(data)],
            ["matador", "missing"],
        )

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "matador.r").write_bytes(data)
            source = root / "source-report.json"
            source.write_text(json.dumps(source_report), encoding="utf-8")

            result = audit_retained_procedure_links(source, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertEqual("declared", result["slot_contract"]["status"])
        self.assertEqual({"expected": 2, "checked": 1, "admitted": 1, "rejected": 0}, result["runs"])
        self.assertTrue(any(item["reason"] == "declared-slots-missing" for item in result["errors"]))
        self.assertTrue(any(item["reason"] == "declared-slots-not-admitted" for item in result["errors"]))

    @requires_reference("matador.r")
    def test_declared_contract_rejects_duplicate_slot_and_excludes_it_from_coverage(self) -> None:
        data = (REPO_ROOT / "referencias" / "matador.r").read_bytes()
        run = self._declared_run(data)
        source_report = self._declared_report([run, dict(run)], ["matador"])

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "matador.r").write_bytes(data)
            source = root / "source-report.json"
            source.write_text(json.dumps(source_report), encoding="utf-8")

            result = audit_retained_procedure_links(source, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertEqual({"expected": 1, "checked": 2, "admitted": 1, "rejected": 1}, result["runs"])
        self.assertEqual({"12": 1}, result["coverage"]["procedure_record_count_by_run"])
        self.assertTrue(any(item["reason"] == "declared-slot-duplicate" for item in result["errors"]))

    def test_declared_contract_rejects_empty_matrix(self) -> None:
        source_report = self._declared_report([], ["empty"])

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source-report.json"
            source.write_text(json.dumps(source_report), encoding="utf-8")

            result = audit_retained_procedure_links(source, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertEqual({"expected": 1, "checked": 0, "admitted": 0, "rejected": 0}, result["runs"])
        self.assertTrue(any(item["reason"] == "declared-slots-missing" for item in result["errors"]))

    @requires_reference("matador.r")
    def test_invalid_declared_contract_fails_closed_and_excludes_coverage(self) -> None:
        data = (REPO_ROOT / "referencias" / "matador.r").read_bytes()
        source_report = self._declared_report([self._declared_run(data)], ["matador"])
        source_report["modes"] = ["normal", "normal"]

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "matador.r").write_bytes(data)
            source = root / "source-report.json"
            source.write_text(json.dumps(source_report), encoding="utf-8")

            result = audit_retained_procedure_links(source, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertEqual("invalid", result["slot_contract"]["status"])
        self.assertEqual(1, result["runs"]["checked"])
        self.assertEqual(0, result["runs"]["admitted"])
        self.assertEqual(1, result["runs"]["rejected"])
        self.assertEqual({}, result["coverage"]["link_status_counts"])
        self.assertTrue(
            any(
                item["reason"] == "declared-slot-contract-invalid"
                and item.get("slot_id") == "normal/batch-1/repeat-1/matador"
                for item in result["errors"]
            )
        )

    @requires_reference("matador.r")
    def test_size_mismatch_blocks_admission_and_coverage(self) -> None:
        data = (REPO_ROOT / "referencias" / "matador.r").read_bytes()
        source_report = {
            "runs": [
                {
                    "slot_id": "size-mismatch",
                    "artifacts": {
                        "r_code": {
                            "path": "matador.r",
                            "size": len(data) + 1,
                            "sha256": sha256(data).hexdigest(),
                        }
                    },
                }
            ]
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "matador.r").write_bytes(data)
            source = root / "source-report.json"
            source.write_text(json.dumps(source_report), encoding="utf-8")

            result = audit_retained_procedure_links(source, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertEqual(0, result["runs"]["admitted"])
        self.assertEqual({}, result["coverage"]["link_status_counts"])
        self.assertTrue(any(item["reason"] == "r-code-size-mismatch" for item in result["errors"]))

    def test_path_escape_blocks_admission(self) -> None:
        source_report = {
            "runs": [
                {
                    "slot_id": "escape",
                    "artifacts": {
                        "r_code": {
                            "path": "../outside.r",
                            "size": 0,
                            "sha256": "0" * 64,
                        }
                    },
                }
            ]
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source-report.json"
            source.write_text(json.dumps(source_report), encoding="utf-8")

            result = audit_retained_procedure_links(source, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertEqual(0, result["runs"]["admitted"])
        self.assertTrue(any("escapes root" in item["reason"] for item in result["errors"]))

    def test_missing_fixed_table_blocks_admission(self) -> None:
        data = bytearray(160)
        data[:4] = RCODE_MAGIC
        struct.pack_into("<I", data, 0x38, 64)
        struct.pack_into("<3I", data, 64, 1, 96, 32)
        data = bytes(data)
        source_report = {
            "runs": [
                {
                    "slot_id": "missing-fixed-table",
                    "artifacts": {
                        "r_code": {
                            "path": "missing-fixed-table.r",
                            "size": len(data),
                            "sha256": sha256(data).hexdigest(),
                        }
                    },
                }
            ]
        }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "missing-fixed-table.r").write_bytes(data)
            source = root / "source-report.json"
            source.write_text(json.dumps(source_report), encoding="utf-8")

            result = audit_retained_procedure_links(source, artifact_root=root)

        self.assertFalse(result["complete"])
        self.assertEqual(0, result["runs"]["admitted"])
        self.assertTrue(any("fixed segment table is absent" in item["reason"] for item in result["errors"]))


if __name__ == "__main__":
    unittest.main()
