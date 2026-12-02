from pathlib import Path
import tempfile
import unittest
try:
    from reference_corpus import requires_reference
except ImportError:  # imported as tests.<module>
    from tests.reference_corpus import requires_reference
from unittest.mock import patch

from progress_decompiler.assign_decoder import decode_assign_literals
from progress_decompiler.report import build_inspection_report, write_json_report

try:  # works under both `unittest discover -s tests` and `unittest tests.test_report`
    from assign_fixture import _fake_ranges, build as build_assign_family
except ImportError:  # pragma: no cover
    from tests.assign_fixture import _fake_ranges, build as build_assign_family


REPO_ROOT = Path(__file__).resolve().parents[1]


class ReportTests(unittest.TestCase):
    @requires_reference("matador.r")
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

    def test_accepted_assign_family_serializes_statement_and_name_provenance(self) -> None:
        """ASSUMPTION: no versioned `.r` fixture of this family exists in the repo or in
        `referencias/`, so this synthetic R-code reuses the same fixture and the same
        `parse_segments_from_bytes`/`verified_segment_ranges` stub as T08
        (`tests/assign_fixture.py`), making `decode_assign_literals` recognize a byte
        layout it genuinely parses, not a mocked decision."""
        with tempfile.TemporaryDirectory() as temporary_directory, patch(
            "progress_decompiler.assign_decoder.parse_segments_from_bytes", lambda data: data
        ), patch("progress_decompiler.assign_decoder.verified_segment_ranges", _fake_ranges):
            root = Path(temporary_directory)
            r_code = root / "family.r"
            data = build_assign_family("min-size", [(1, 7), (2, 2147483647)])
            r_code.write_bytes(data)

            report = build_inspection_report(r_code)
            direct = decode_assign_literals(data)

        decode = report["assign_family_decode"]
        self.assertEqual("decoded", decode["status"])
        self.assertEqual(2, len(decode["statements"]))
        for item, statement in zip(decode["statements"], direct.program.statements):
            self.assertEqual(statement.variable, item["variable"])
            self.assertEqual(statement.variable_number, item["variable_number"])
            self.assertEqual(statement.literal, item["literal"])
            for key in ("literal_provenance", "target_provenance"):
                expected = getattr(statement, key)
                observed = item[key]
                self.assertEqual(expected.offset, observed["offset"])
                self.assertEqual(expected.length, observed["length"])
                self.assertEqual(expected.rule, observed["rule"])
                self.assertEqual(expected.confidence, observed["confidence"])
                self.assertGreaterEqual(observed["offset"], 0)
                self.assertLessEqual(observed["offset"] + observed["length"], len(data))

        self.assertEqual(direct.program.variable_provenance.offset, decode["variable_provenance"]["offset"])
        self.assertEqual(direct.program.variable_provenance.length, decode["variable_provenance"]["length"])
        self.assertGreaterEqual(decode["variable_provenance"]["offset"], 0)
        self.assertLessEqual(
            decode["variable_provenance"]["offset"] + decode["variable_provenance"]["length"], len(data)
        )

        self.assertEqual(2, len(decode["procedures"]))
        for item, procedure in zip(decode["procedures"], direct.program.procedures):
            self.assertEqual(procedure.name, item["name"])
            self.assertEqual(procedure.name_source, item["name_source"])
            self.assertEqual(procedure.provenance.offset, item["provenance"]["offset"])
            self.assertEqual(procedure.provenance.rule, item["provenance"]["rule"])
            self.assertEqual(procedure.provenance.confidence, item["provenance"]["confidence"])

        reconstruction_provenance = report["reconstruction"]["provenance"]
        self.assertEqual(decode["statements"], reconstruction_provenance["statements"])
        self.assertEqual(decode["variable_provenance"], reconstruction_provenance["variable_provenance"])
        self.assertEqual(decode["procedures"], reconstruction_provenance["procedures"])

        write_json_report(root / "report.json", report)

    def test_refused_assign_family_carries_no_provenance_fields(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00")

            report = build_inspection_report(r_code)

        decode = report["assign_family_decode"]
        self.assertEqual("unknown", decode["status"])
        self.assertIn("reason", decode)
        for key in ("statements", "variable_provenance", "procedures"):
            self.assertNotIn(key, decode)
        self.assertEqual("partial-non-compilable", report["reconstruction"]["result_class"])
        self.assertNotIn("provenance", report["reconstruction"])

    @requires_reference("matador.r")
    def test_refused_assign_family_serializes_checks_without_inventing_abl(self) -> None:
        """Three distinct `_unknown` call sites (assign_decoder.py:156, 159, 203), each with
        its own `reason`, serialize the decoder's `checks` verbatim and never fabricate
        ASSIGN statements or a family-validated result."""
        matador = REPO_ROOT / "referencias" / "matador.r"
        direct_matador = decode_assign_literals(matador.read_bytes())
        self.assertEqual("unknown", direct_matador.status)
        self.assertEqual("verified segment ranges differ from the supported family", direct_matador.reason)
        matador_report = build_inspection_report(matador, corpus_root=REPO_ROOT / "referencias")

        with tempfile.TemporaryDirectory() as temporary_directory, patch(
            "progress_decompiler.assign_decoder.parse_segments_from_bytes", lambda data: data
        ), patch("progress_decompiler.assign_decoder.verified_segment_ranges", _fake_ranges):
            root = Path(temporary_directory)

            truncated_tail = build_assign_family("min-size", [(1, 7)])[:-1]
            truncated_path = root / "truncated.r"
            truncated_path.write_bytes(truncated_tail)
            direct_truncated = decode_assign_literals(truncated_tail)
            self.assertEqual(
                "file tail does not match the supported family (truncated or padded)", direct_truncated.reason
            )

            bad_variable_names = (
                "sampleVal01",
                "sampleVal02",
                "sampleVal03",
                "sampleVal04",
                "sampleVal05",
                "BADVAR",
                "sampleVal07",
                "sampleVal08",
                "sampleVal09",
                "sampleVal10",
                "sampleVal11",
                "sampleVal12",
            )
            bad_variable_data = build_assign_family("min-size", [(1, 7)], names=bad_variable_names)
            bad_variable_path = root / "badvar.r"
            bad_variable_path.write_bytes(bad_variable_data)
            direct_bad_variable = decode_assign_literals(bad_variable_data)
            self.assertEqual(
                "declared variable names do not match the supported family", direct_bad_variable.reason
            )

            reasons = {direct_matador.reason, direct_truncated.reason, direct_bad_variable.reason}
            self.assertEqual(3, len(reasons))

            for r_code, direct, report in (
                (matador, direct_matador, matador_report),
                (truncated_path, direct_truncated, build_inspection_report(truncated_path)),
                (bad_variable_path, direct_bad_variable, build_inspection_report(bad_variable_path)),
            ):
                decode = report["assign_family_decode"]
                self.assertEqual("unknown", decode["status"])
                self.assertEqual(direct.reason, decode["reason"])
                self.assertEqual(dict(direct.checks), decode["checks"])

                functional_reconstruction = report["reconstruction"]["functional_reconstruction"]
                self.assertEqual("partial-non-compilable", report["reconstruction"]["result_class"])
                self.assertEqual({"status": "refused", "reason": direct.reason}, functional_reconstruction)

                reconstructed = report["reconstructed_abl"]
                self.assertNotIn("ASSIGN ", reconstructed)
                self.assertNotIn("FAMILY-VALIDATED", reconstructed)
                self.assertIn(f"ASSIGN-literal family reconstruction refused: {direct.reason}", reconstructed)

                write_json_report(root / f"{r_code.stem}-report.json", report)

    def test_accepted_assign_family_report_has_no_checks_field(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory, patch(
            "progress_decompiler.assign_decoder.parse_segments_from_bytes", lambda data: data
        ), patch("progress_decompiler.assign_decoder.verified_segment_ranges", _fake_ranges):
            root = Path(temporary_directory)
            r_code = root / "family.r"
            r_code.write_bytes(build_assign_family("min-size", [(1, 7), (2, 2147483647)]))

            report = build_inspection_report(r_code)

        self.assertNotIn("checks", report["assign_family_decode"])

    def test_json_report_cannot_overwrite_reference_corpus(self) -> None:
        with self.assertRaises(ValueError):
            write_json_report(
                REPO_ROOT / "referencias" / "generated-report.json",
                {},
                corpus_directory=REPO_ROOT / "referencias",
            )
