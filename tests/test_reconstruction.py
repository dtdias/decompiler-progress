from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from progress_decompiler import cli
from progress_decompiler.report import build_inspection_report
from progress_decompiler.reconstruction import write_documentary_reconstruction


class ReconstructionTests(unittest.TestCase):
    def test_cli_writes_documentary_source_in_cp850(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            report_path = root / "report.json"
            source_path = root / "sample.p"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00caf" + bytes([0x82]) + b"\x00")

            with patch.object(
                sys,
                "argv",
                [
                    "progress-decompiler",
                    "--r-code",
                    str(r_code),
                    "--output",
                    str(report_path),
                    "--source-output",
                    str(source_path),
                ],
            ):
                self.assertEqual(0, cli.main())

            source = source_path.read_bytes().decode("cp850")

        self.assertIn("PROCEDURE Sample:", source)
        self.assertIn("raw_hex=63616682", source)

    def test_cli_suffixes_json_and_source_as_one_output_pair(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            report_path = root / "sample.relatorio.json"
            source_path = root / "sample.p"
            r_code.write_bytes(b"\x00PROC Sample 1,,\x00")
            report_path.write_text("existing", encoding="utf-8")

            with patch.object(
                sys,
                "argv",
                [
                    "progress-decompiler",
                    "--r-code",
                    str(r_code),
                    "--output",
                    str(report_path),
                    "--source-output",
                    str(source_path),
                    "--conflict-policy",
                    "suffix",
                ],
            ):
                self.assertEqual(0, cli.main())

            self.assertTrue((root / "sample.2.relatorio.json").is_file())
            self.assertTrue((root / "sample.2.p").is_file())
            self.assertEqual("existing", report_path.read_text(encoding="utf-8"))

    def test_documentary_source_preserves_text_bytes_and_procedure_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "sample.r"
            r_code.write_bytes(b"\x00PROC MinhaRotina 1,,\x00caf" + bytes([0x82]) + b"\x00")
            report = build_inspection_report(r_code)
            output = root / "sample.p"

            reconstruction = write_documentary_reconstruction(output, report)
            source = output.read_bytes().decode("cp850")

        self.assertEqual("partial-non-compilable", reconstruction.metadata["result_class"])
        self.assertIn("PROCEDURE MinhaRotina:", source)
        self.assertIn("raw_hex=63616682", source)
        self.assertIn("caf", source)
        self.assertEqual([], reconstruction.metadata["warnings"])

    def test_documentary_source_escapes_unrepresentable_display_and_keeps_raw_hex(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "euro.r"
            r_code.write_bytes(b"Euro \xe2\x82\xac")
            report = build_inspection_report(r_code)
            output = root / "euro.p"

            reconstruction = write_documentary_reconstruction(output, report)
            source = output.read_bytes().decode("cp850")

        self.assertIn("raw_hex=4575726f20e282ac", source)
        self.assertIn(r"\u20ac", source)
        self.assertTrue(reconstruction.metadata["warnings"])
