import json
from hashlib import sha256
from pathlib import Path
import struct
import tempfile
import unittest

from progress_decompiler.procedure_link_audit import audit_retained_procedure_links
from progress_decompiler.segments import RCODE_MAGIC


REPO_ROOT = Path(__file__).resolve().parents[1]


class ProcedureLinkAuditTests(unittest.TestCase):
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
