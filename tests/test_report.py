from pathlib import Path
import tempfile
import unittest

from progress_decompiler.report import build_inspection_report, write_json_report


REPO_ROOT = Path(__file__).resolve().parents[1]


class ReportTests(unittest.TestCase):
    def test_report_keeps_metadata_claim_and_provenance(self) -> None:
        report = build_inspection_report(
            REPO_ROOT / "referencias" / "matador.r",
            corpus_root=REPO_ROOT / "referencias",
        )

        self.assertEqual("metadata", report["result_class"])
        self.assertEqual(12, len(report["procedures"]))
        self.assertEqual(12, len(report["procedure_records"]))
        self.assertIn("DOCUMENTARY RECONSTRUCTION", report["reconstructed_abl"])
        self.assertEqual("partial-non-compilable", report["reconstruction"]["result_class"])
        self.assertGreater(report["reconstruction"]["text_evidence_count"], 0)
        self.assertEqual(19, sum(len(record["parameters"]) for record in report["procedure_records"]))
        self.assertGreaterEqual(report["procedures"][0]["offset"], 0)
        self.assertEqual("observed", report["procedure_code_links"]["status"])
        self.assertEqual(12, len(report["procedure_code_links"]["links"]))
        self.assertTrue(
            all(
                item["status"] in {"candidate", "ambiguous", "unresolved"}
                for item in report["procedure_code_links"]["links"]
            )
        )
        self.assertTrue(
            all(
                "procedure body" in item["diagnostics"][0]
                for item in report["procedure_code_links"]["links"]
                if item["status"] in {"candidate", "ambiguous"}
            )
        )

    def test_json_report_is_utf8_audit_data_not_reconstructed_source(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory) / "report.json"
            write_json_report(output, {"status": "metadados"})

            self.assertEqual('{\n  "status": "metadados"\n}\n', output.read_text(encoding="utf-8"))

    def test_json_report_cannot_overwrite_reference_corpus(self) -> None:
        with self.assertRaises(ValueError):
            write_json_report(
                REPO_ROOT / "referencias" / "generated-report.json",
                {},
                corpus_directory=REPO_ROOT / "referencias",
            )
