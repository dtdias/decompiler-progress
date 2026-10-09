from pathlib import Path
import tempfile
import unittest

from progress_decompiler.binary_diff import diff_r_code


class BinaryDiffTests(unittest.TestCase):
    def test_identical_files_have_no_hunks(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            left = root / "left.r"
            right = root / "right.r"
            left.write_bytes(b"same")
            right.write_bytes(b"same")

            report = diff_r_code(left, right)

        self.assertEqual([], report["hunks"])
        self.assertFalse(report["hunks_truncated"])

    def test_hunk_preserves_offsets_context_and_proc_overlap(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            left = root / "left.r"
            right = root / "right.r"
            left.write_bytes(b"head\x00PROC Sample 1,,\x00tail")
            right.write_bytes(b"head\x00PROC SampleX 1,,\x00tail")

            report = diff_r_code(left, right, context_bytes=4)

        self.assertEqual(1, len(report["hunks"]))
        hunk = report["hunks"][0]
        self.assertEqual("insert", hunk["operation"])
        self.assertEqual(("Sample",), hunk["left_proc_names"])
        self.assertEqual(("SampleX",), hunk["right_proc_names"])
        self.assertTrue(hunk["left_context_hex"])
        self.assertTrue(hunk["right_context_hex"])

    def test_hunk_limit_and_file_size_guard_are_explicit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            left = root / "left.r"
            right = root / "right.r"
            left.write_bytes(b"a" * 5 + b"b" * 5 + b"c" * 5)
            right.write_bytes(b"x" * 5 + b"b" * 5 + b"y" * 5)

            limited = diff_r_code(left, right, max_hunks=1)
            self.assertTrue(limited["hunks_truncated"])
            with self.assertRaises(ValueError):
                diff_r_code(left, right, max_bytes=10)
