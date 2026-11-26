from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import time

from progress_decompiler.encoding import Cp850EncodingError, write_bytes_atomically, write_reconstructed_source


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

    def test_permission_error_fails_fast_with_output_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            target = Path(temporary_directory) / "out.p"
            started = time.monotonic()
            with patch("progress_decompiler.encoding.os.open", side_effect=PermissionError("denied")):
                with self.assertRaisesRegex(OSError, "Sem permissão.*escolha outra pasta"):
                    write_bytes_atomically(target, b"data")
            self.assertLess(time.monotonic() - started, 2)

    def test_non_permission_io_errors_keep_cause_and_clean_temporary_file(self) -> None:
        for operation, message in (("os.fsync", "disk full"), ("os.replace", "replace blocked")):
            with self.subTest(operation=operation), tempfile.TemporaryDirectory() as temporary_directory:
                target = Path(temporary_directory) / "output.p"
                with patch(f"progress_decompiler.encoding.{operation}", side_effect=OSError(message)):
                    with self.assertRaisesRegex(OSError, f"Falha de I/O.*{message}"):
                        write_bytes_atomically(target, b"payload")
                self.assertEqual([], list(Path(temporary_directory).iterdir()))

    def test_collision_exhaustion_keeps_existing_temporary_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            existing = root / ".output.p.fixed.tmp"
            existing.write_bytes(b"keep")
            with patch("progress_decompiler.encoding.secrets.token_hex", return_value="fixed"):
                with self.assertRaisesRegex(OSError, "Falha de I/O.*não foi possível reservar"):
                    write_bytes_atomically(root / "output.p", b"new")
            self.assertEqual(b"keep", existing.read_bytes())
