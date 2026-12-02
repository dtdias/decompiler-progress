from pathlib import Path
from hashlib import sha256
import io
import json
import tempfile
import unittest
try:
    from reference_corpus import requires_reference
except ImportError:  # imported as tests.<module>
    from tests.reference_corpus import requires_reference
from unittest.mock import patch

from progress_decompiler.corpus import (
    extract_procedures,
    extract_source_procedures,
    index_corpus,
    inspect_corpus,
    load_pair_manifest,
    match_corpus,
    segment_layout_coverage,
)
from progress_decompiler import cli


REPO_ROOT = Path(__file__).resolve().parents[1]


class CorpusTests(unittest.TestCase):
    def test_manifest_pairs_ambiguous_sources_by_hash(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_code = root / "program.r"
            source_p = root / "program.p"
            source_w = root / "program.w"
            r_code.write_bytes(b"r-code")
            source_p.write_bytes(b"p-source")
            source_w.write_bytes(b"w-source")
            manifest = {
                "format": "progress-r-corpus-pairs-v1",
                "pairs": [
                    {
                        "r_code": "program.r",
                        "source": "program.w",
                        "r_code_sha256": sha256(r_code.read_bytes()).hexdigest(),
                        "source_sha256": sha256(source_w.read_bytes()).hexdigest(),
                    }
                ],
            }
            (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

            files = index_corpus(root)
            loaded = load_pair_manifest(root, files)
            matching = match_corpus(files, manifest_pairs=loaded["pairs"])

        self.assertEqual("validated", loaded["status"])
        self.assertEqual("program.w", matching["pairs"][0]["source"])
        self.assertEqual("manifest_v1", matching["pairs"][0]["matching_rule"])
        self.assertEqual(["program.p"], matching["orphans"])

    def test_manifest_rejects_hash_mismatch_and_path_escape(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "program.r").write_bytes(b"r-code")
            (root / "program.p").write_bytes(b"source")
            files = index_corpus(root)
            manifest = {
                "format": "progress-r-corpus-pairs-v1",
                "pairs": [
                    {
                        "r_code": "../program.r",
                        "source": "program.p",
                        "r_code_sha256": "0" * 64,
                        "source_sha256": "0" * 64,
                    }
                ],
            }
            (root / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

            with self.assertRaises(ValueError):
                load_pair_manifest(root, files)

    @requires_reference("matador.r")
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

    def test_index_rejects_missing_corpus_directory(self) -> None:
        missing = REPO_ROOT / "missing-corpus-directory"

        with self.assertRaisesRegex(ValueError, "corpus directory not found"):
            index_corpus(missing)

    def test_source_oracle_procedure_parser_uses_declarations_only(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            source = Path(temporary_directory) / "program.p"
            source.write_bytes(b"/* PROCEDURE Comment. */\nPROCEDURE First-Procedure:\n  MESSAGE 'ok'.\n")

            procedures = extract_source_procedures(source)

        self.assertEqual(["First-Procedure"], procedures)

    @requires_reference("matador.r")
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

    @requires_reference("matador.r")
    def test_inspection_exposes_honest_coverage_summary(self) -> None:
        report = inspect_corpus(REPO_ROOT / "referencias")
        files = index_corpus(REPO_ROOT / "referencias")
        matching = match_corpus(files)

        self.assertEqual("progress-r-corpus-inspection-v2", report["inspection"]["schema"])
        self.assertEqual("segment-layout-audit-v3", report["inspection"]["segment_layout_profile"])
        self.assertEqual(
            sum(file.kind == "r_code" for file in files),
            report["coverage"]["r_code_file_count"],
        )
        self.assertEqual(len(matching["pairs"]), report["coverage"]["matched_pair_count"])
        self.assertEqual(
            report["procedure_coverage"]["confirmed_name_count"],
            report["coverage"]["confirmed_procedure_name_count"],
        )
        self.assertEqual("not_identified", report["coverage"]["instruction_semantics"])
        self.assertEqual(
            report["coverage"]["r_code_file_count"],
            report["segment_layout"]["r_code_file_count"],
        )
        self.assertEqual(
            report["segment_layout"]["fixed_table_absent_count"],
            len(report["segment_layout"]["files_without_fixed_table"]),
        )
        self.assertEqual(
            report["segment_layout"]["fixed_table_admitted_count"],
            sum(report["segment_layout"]["fixed_table_rule_counts"].values()),
        )

    def test_layout_audit_isolates_invalid_r_code_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            invalid = root / "invalid.r"
            invalid.write_bytes(b"X" * 64)

            report = segment_layout_coverage(root, index_corpus(root))

        self.assertEqual(1, report["r_code_file_count"])
        self.assertEqual(0, report["fixed_table_admitted_count"])
        self.assertEqual(0, report["fixed_table_absent_count"])
        self.assertEqual(1, report["unavailable_count"])
        self.assertIn("Unrecognized R-code magic", report["unavailable_files"][0]["reason"])

    def test_cli_writes_corpus_coverage_as_metadata(self) -> None:
        expected = {
            "coverage": {
                "r_code_file_count": 1,
                "matched_pair_count": 1,
            }
        }
        with (
            patch("sys.argv", ["progress-decompiler", "--inspect-corpus"]),
            patch("progress_decompiler.cli.inspect_corpus", return_value=expected) as inspector,
            patch("progress_decompiler.cli.write_json_report") as writer,
        ):
            self.assertEqual(0, cli.main())

        inspector.assert_called_once_with(Path("referencias"))
        self.assertEqual("metadata", writer.call_args.args[1]["result_class"])
        self.assertEqual(expected, writer.call_args.args[1]["corpus"])
        self.assertEqual(Path("referencias"), writer.call_args.kwargs["corpus_directory"])

    def test_cli_rejects_missing_corpus_directory(self) -> None:
        error_output = io.StringIO()
        with (
            patch("sys.argv", ["progress-decompiler", "--inspect-corpus", "--corpus", "missing-corpus"]),
            patch("sys.stderr", error_output),
            self.assertRaises(SystemExit) as result,
        ):
            cli.main()

        self.assertEqual(2, result.exception.code)
        self.assertIn("corpus directory not found: missing-corpus", error_output.getvalue())
