from pathlib import Path
import tempfile
import unittest

from progress_decompiler.corpus import extract_procedures, index_corpus, match_corpus


REPO_ROOT = Path(__file__).resolve().parents[1]


class CorpusTests(unittest.TestCase):
    def test_matador_has_twelve_structural_procedure_names(self) -> None:
        procedures = extract_procedures(REPO_ROOT / "referencias" / "matador.r")

        self.assertEqual(12, len(procedures))
        self.assertIn("CarregarBancos", [procedure.name for procedure in procedures])
        self.assertTrue(all(procedure.confidence == "structural" for procedure in procedures))

    def test_index_is_recursive_and_marks_ambiguous_pairs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            nested = root / "nested"
            nested.mkdir()
            (nested / "program.r").write_bytes(b"binary")
            (nested / "program.p").write_bytes(b"MESSAGE 'ok'.")
            (nested / "program.w").write_bytes(b"MESSAGE 'ok'.")

            files = index_corpus(root)
            matching = match_corpus(files)

        self.assertEqual(3, len(files))
        self.assertEqual([], matching["pairs"])
        self.assertEqual(1, len(matching["ambiguous"]))
