from pathlib import Path
import tempfile
import unittest

from progress_decompiler.binary_reader import BinaryBoundsError, BoundedBinary


class BinaryReaderTests(unittest.TestCase):
    def test_reader_rejects_oversized_input_before_reading(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "sample.r"
            path.write_bytes(b"12345")

            with self.assertRaises(BinaryBoundsError):
                BoundedBinary.read(path, max_bytes=4)

    def test_reader_rejects_negative_and_outside_ranges(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "sample.r"
            path.write_bytes(b"ABCDE")
            binary = BoundedBinary.read(path)

            with self.assertRaises(BinaryBoundsError):
                binary.read_at(-1, 1)
            with self.assertRaises(BinaryBoundsError):
                binary.read_at(4, 2)

        self.assertEqual(b"BCD", binary.read_at(1, 3))
