from pathlib import Path
import tempfile
import unittest

from progress_decompiler.inspection_service import collect_r_code_inputs


class ModelTests(unittest.TestCase):
    def test_input_collection_is_recursive_unique_and_diagnostic(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            nested = root / "nested"
            nested.mkdir()
            r_code = nested / "sample.r"
            r_code.write_bytes(b"r-code")
            text = root / "ignored.txt"
            text.write_text("ignored", encoding="utf-8")

            collection = collect_r_code_inputs([root, r_code, text, root / "missing.r"])

        self.assertEqual((r_code.resolve(),), collection.files)
        self.assertEqual(1, collection.duplicate_count)
        self.assertEqual(
            {"only .r files are supported", "path does not exist"},
            {item.reason for item in collection.rejected},
        )

    def test_non_recursive_collection_does_not_enter_subdirectories(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            nested = root / "nested"
            nested.mkdir()
            (nested / "sample.r").write_bytes(b"r-code")

            collection = collect_r_code_inputs([root], recursive=False)

        self.assertEqual((), collection.files)
        self.assertEqual("directory contains no .r files", collection.rejected[0].reason)
