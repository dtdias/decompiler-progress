from pathlib import Path
import tempfile
import unittest

from progress_decompiler.binary_reader import BinaryBoundsError
from progress_decompiler.r_code import extract_ascii_strings, inspect_r_code
from progress_decompiler.report import build_inspection_report


REPO_ROOT = Path(__file__).resolve().parents[1]


class RCodeEvidenceTests(unittest.TestCase):
    def test_string_extraction_preserves_byte_offsets_and_honors_limit(self) -> None:
        strings, truncated = extract_ascii_strings(b"\x00alpha\x01bravo\x02charlie", limit=2)

        self.assertEqual(["alpha", "bravo"], [item.value for item in strings])
        self.assertEqual([1, 7], [item.offset for item in strings])
        self.assertTrue(truncated)

    def test_inspection_emits_hash_header_and_does_not_assume_text_encoding(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            r_code = Path(temporary_directory) / "sample.r"
            r_code.write_bytes(b"\x10\x11ABCD\x00")

            report = inspect_r_code(r_code, header_bytes=4)

        self.assertEqual(7, report["size"])
        self.assertEqual("10114142", report["header_hex"])
        self.assertEqual("not_assumed", report["text_encoding"])
        self.assertEqual("ABCD", report["ascii_strings"][0]["value"])

    def test_matador_report_contains_bounded_binary_evidence(self) -> None:
        report = build_inspection_report(REPO_ROOT / "referencias" / "matador.r")
        metadata = report["r_code_metadata"]

        self.assertGreater(metadata["size"], 64)
        self.assertEqual(64, len(metadata["header_hex"]) // 2)
        self.assertEqual(64, len(metadata["sha256"]))
        self.assertTrue(metadata["ascii_strings"])
        self.assertIsNone(report["corpus"])

    def test_inspection_rejects_file_above_configured_limit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            r_code = Path(temporary_directory) / "sample.r"
            r_code.write_bytes(b"ABCDE")

            with self.assertRaises(BinaryBoundsError):
                inspect_r_code(r_code, max_file_bytes=4)
