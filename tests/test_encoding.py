from pathlib import Path
import tempfile
import unittest

from progress_decompiler.encoding import Cp850EncodingError, write_reconstructed_source


class EncodingTests(unittest.TestCase):
    def test_writer_preserves_cp850_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory) / "reconstructed.p"
            write_reconstructed_source(output, "DEFINE VARIABLE ação AS CHARACTER.\r\n")

            self.assertEqual("DEFINE VARIABLE ação AS CHARACTER.\r\n", output.read_bytes().decode("cp850"))

    def test_writer_reports_unrepresentable_character(self) -> None:
        with self.assertRaises(Cp850EncodingError) as raised:
            write_reconstructed_source(Path("unused.p"), "Euro: €")

        self.assertEqual(6, raised.exception.position)
