from pathlib import Path
import tempfile
import unittest

from progress_decompiler.corpus import (
    extract_procedures,
    extract_source_procedures,
    index_corpus,
    inspect_corpus,
    match_corpus,
)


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

    def test_source_oracle_procedure_parser_uses_declarations_only(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            source = Path(temporary_directory) / "program.p"
            source.write_bytes(b"/* PROCEDURE Comment. */\nPROCEDURE First-Procedure:\n  MESSAGE 'ok'.\n")

            procedures = extract_source_procedures(source)

        self.assertEqual(["First-Procedure"], procedures)

    def test_matador_source_oracle_confirms_all_r_code_markers(self) -> None:
        report = inspect_corpus(REPO_ROOT / "referencias")
        matador = next(
            pair
            for pair in report["procedure_coverage"]["pairs"]
            if pair["r_code"] == "matador.r"
        )

        self.assertEqual(12, matador["source_procedure_count"])
        self.assertEqual(12, matador["r_code_marker_count"])
        self.assertEqual(12, len(matador["confirmed_names"]))
        self.assertEqual([], matador["source_names_without_marker"])
        self.assertEqual([], matador["marker_names_without_source"])
