from pathlib import Path
import tempfile
import unittest
try:
    from reference_corpus import requires_reference
except ImportError:  # imported as tests.<module>
    from tests.reference_corpus import requires_reference

from progress_decompiler.binary_reader import BinaryBoundsError
from progress_decompiler.r_code import (
    extract_ascii_strings,
    extract_text_evidence,
    format_hex_dump,
    inspect_r_code,
)
from progress_decompiler.report import build_inspection_report


REPO_ROOT = Path(__file__).resolve().parents[1]


class RCodeEvidenceTests(unittest.TestCase):
    def test_string_extraction_preserves_byte_offsets_and_honors_limit(self) -> None:
        strings, truncated = extract_ascii_strings(b"\x00alpha\x01bravo\x02charlie", limit=2)

        self.assertEqual(["alpha", "bravo"], [item.value for item in strings])
        self.assertEqual([1, 7], [item.offset for item in strings])
        self.assertTrue(truncated)

    def test_text_extraction_preserves_cp850_bytes_and_offsets(self) -> None:
        data = b"\x00caf" + bytes([0x82]) + b"\x00"

        evidence, truncated = extract_text_evidence(data)

        self.assertFalse(truncated)
        self.assertEqual(1, len(evidence))
        self.assertEqual(1, evidence[0].offset)
        self.assertEqual(5, evidence[0].end_offset)
        self.assertEqual("cp850", evidence[0].encoding)
        self.assertEqual("63616682", evidence[0].raw_hex)
        self.assertEqual(bytes.fromhex(evidence[0].raw_hex), evidence[0].value.encode("cp850"))

    def test_text_extraction_detects_utf16_ascii_runs(self) -> None:
        evidence, truncated = extract_text_evidence("ABCD".encode("utf-16-le"))

        self.assertFalse(truncated)
        self.assertEqual("ABCD", evidence[0].value)
        self.assertEqual("utf-16-le", evidence[0].encoding)
        self.assertEqual(0, evidence[0].offset)
        self.assertEqual(8, evidence[0].end_offset)

    def test_text_extraction_detects_utf8_and_utf16_be_runs(self) -> None:
        utf8_evidence, utf8_truncated = extract_text_evidence("café".encode("utf-8"))
        utf16_be_evidence, utf16_be_truncated = extract_text_evidence("ABCD".encode("utf-16-be"))

        self.assertFalse(utf8_truncated)
        self.assertFalse(utf16_be_truncated)
        utf8_item = next(item for item in utf8_evidence if item.encoding == "utf-8")
        self.assertEqual("café", utf8_item.value)
        self.assertEqual("636166c3a9", utf8_item.raw_hex)
        self.assertEqual(bytes.fromhex(utf8_item.raw_hex), utf8_item.value.encode("utf-8"))
        utf16_be_item = next(item for item in utf16_be_evidence if item.encoding == "utf-16-be")
        self.assertEqual("ABCD", utf16_be_item.value)
        self.assertEqual("0041004200430044", utf16_be_item.raw_hex)

    def test_text_extraction_reports_explicit_limit_truncation(self) -> None:
        evidence, truncated = extract_text_evidence(b"AAAA\x00BBBB", limit=1)

        self.assertTrue(truncated)
        self.assertEqual(1, len(evidence))
        self.assertEqual("AAAA", evidence[0].value)

    def test_hex_dump_is_bounded_and_preserves_offsets(self) -> None:
        dump = format_hex_dump(b"AB\x00C", limit=3, bytes_per_line=2)

        self.assertEqual("00000000  41 42  |AB|\n00000002  00     |.|", dump)

    def test_inspection_emits_hash_header_and_does_not_assume_text_encoding(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            r_code = Path(temporary_directory) / "sample.r"
            r_code.write_bytes(b"\x10\x11ABCD\x00")

            report = inspect_r_code(r_code, header_bytes=4)

        self.assertEqual(7, report["size"])
        self.assertEqual("10114142", report["header_hex"])
        self.assertEqual("not_assumed", report["text_encoding"])
        self.assertEqual("ABCD", report["ascii_strings"][0]["value"])
        self.assertEqual("ABCD", report["text_evidence"][0]["value"])
        self.assertFalse(report["text_evidence_truncated"])
        self.assertEqual(7, report["hex_preview"]["byte_count"])
        self.assertFalse(report["hex_preview"]["truncated"])

    def test_hex_preview_limits_report_size(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            r_code = Path(temporary_directory) / "sample.r"
            r_code.write_bytes(b"X" * 257)

            report = inspect_r_code(r_code)

        self.assertEqual(256, report["hex_preview"]["byte_count"])
        self.assertTrue(report["hex_preview"]["truncated"])

    @requires_reference("matador.r")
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
