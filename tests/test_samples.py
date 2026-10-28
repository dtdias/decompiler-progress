from pathlib import Path
import os
import tempfile
import unittest

from progress_decompiler.samples import (
    write_assign_instruction_experiments,
    write_assign_instruction_holdouts,
    compare_compiled_samples,
    write_assign_operand_experiments,
    write_assign_operand_holdouts,
    write_controlled_samples,
    write_stability_experiments,
)


class ControlledSampleTests(unittest.TestCase):
    def test_samples_are_cp850_and_manifested(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory) / "samples"
            manifest = write_controlled_samples(output)

            assign_source = (output / "02_assign.p").read_bytes().decode("cp850")

        self.assertEqual("cp850", manifest["source_encoding"])
        self.assertEqual(4, len(manifest["samples"]))
        self.assertIn("ação", assign_source)
        self.assertTrue(all(item["source_sha256"] for item in manifest["samples"]))

    def test_comparison_requires_compiled_input_and_keeps_structural_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source_directory = root / "sources"
            r_code_directory = root / "r-code"
            write_controlled_samples(source_directory)
            r_code_directory.mkdir()
            (r_code_directory / "01_procedure_marker.r").write_bytes(
                b"\x00PROC SampleProcedureMarker \x00"
            )

            results = compare_compiled_samples(source_directory, r_code_directory)

        self.assertEqual("structural_marker_verified", results[0]["status"])
        self.assertEqual("nul_proc_marker_v1", results[0]["evidence"]["rule"])
        self.assertEqual("missing_r_code", results[1]["status"])

    def test_stability_matrix_uses_single_axis_cases(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            manifest = write_stability_experiments(Path(temporary_directory) / "stability")

        self.assertEqual("controlled-abl-stability-v2", manifest["format"])
        self.assertEqual(5, len(manifest["cases"]))
        self.assertEqual({"literal", "target", "holdout"}, {
            item["changed_axis"] for item in manifest["cases"]
        })
        self.assertEqual(6, len(manifest["comparisons"]))
        self.assertEqual("sampleA", next(item for item in manifest["cases"] if item["case_id"] == "assign_a_101")["target"])
        self.assertEqual(101, next(item for item in manifest["cases"] if item["case_id"] == "assign_a_101")["literal_value"])
        self.assertEqual("derivation", next(item for item in manifest["comparisons"] if item["comparison_id"] == "literal_low_step")["role"])
        self.assertNotIn("assign_b_513", {
            item["left_case"] for item in manifest["comparisons"]
        } | {
            item["right_case"] for item in manifest["comparisons"]
        })

    def test_assign_operand_matrix_keeps_seed_and_holdouts_separate(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            manifest = write_assign_operand_experiments(root / "derivation")
            holdouts = write_assign_operand_holdouts(root / "holdout")

            derivation_source = (root / "derivation" / "assign_operand_d1_a101.p").read_text(encoding="cp850")

        self.assertEqual("controlled-abl-assign-operand-v1", manifest["format"])
        self.assertEqual(8, len(manifest["cases"]))
        self.assertEqual(9, len(manifest["comparisons"]))
        self.assertEqual("audit-only", manifest["oracle_policy"]["use"])
        self.assertEqual("r-code-only", manifest["oracle_policy"]["parser_input"])
        self.assertIn("seedA = 101", derivation_source)
        self.assertIn("ASSIGN sampleA = 101", derivation_source)
        self.assertEqual("controlled-abl-assign-operand-holdout-v1", holdouts["format"])
        self.assertEqual(2, len(holdouts["cases"]))
        self.assertEqual(
            set(item["case_id"] for item in holdouts["cases"]),
            {"assign_operand_h1_c513", "assign_operand_h2_d769"},
        )

    def test_assign_instruction_matrix_keeps_controls_and_holdouts_separate(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            manifest = write_assign_instruction_experiments(root / "derivation")
            holdouts = write_assign_instruction_holdouts(root / "holdout")

            alpha_source = (root / "derivation" / "assign_instruction_two_ab.p").read_text(encoding="cp850")
            reordered_source = (root / "derivation" / "assign_instruction_two_decl_reordered.p").read_text(
                encoding="cp850"
            )
            none_source = (root / "derivation" / "assign_instruction_none.p").read_text(encoding="cp850")
            target_swap_source = (root / "derivation" / "assign_instruction_two_target_swap.p").read_text(
                encoding="cp850"
            )

        self.assertEqual("controlled-abl-assign-instruction-frame-v3", manifest["format"])
        self.assertEqual(12, len(manifest["cases"]))
        self.assertEqual(10, len(manifest["comparisons"]))
        self.assertEqual(["normal", "min-size"], manifest["compile_modes"])
        self.assertIn("ASSIGN sampleA = 101", alpha_source)
        self.assertIn("ASSIGN sampleB = 257", alpha_source)
        self.assertNotEqual(alpha_source.split("PROCEDURE", 1)[0], reordered_source.split("PROCEDURE", 1)[0])
        self.assertNotIn("ASSIGN ", none_source)
        self.assertEqual(2, none_source.count("RETURN."))
        self.assertIn("ASSIGN sampleB = 101", target_swap_source)
        self.assertIn("ASSIGN sampleA = 257", target_swap_source)
        self.assertEqual("controlled-abl-assign-instruction-frame-holdout-v3", holdouts["format"])
        self.assertEqual(2, len(holdouts["cases"]))
        self.assertEqual(
            {item["case_id"] for item in holdouts["cases"]},
            {"assign_instruction_h1_one_beta", "assign_instruction_h2_three_bab"},
        )
        derivation_hashes = {item["source_sha256"] for item in manifest["cases"]}
        holdout_hashes = {item["source_sha256"] for item in holdouts["cases"]}
        self.assertTrue(holdout_hashes.isdisjoint(derivation_hashes))

    def test_generated_output_cannot_enter_reference_corpus(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            corpus = Path("referencias")
            try:
                corpus.mkdir(exist_ok=True)
                with self.assertRaises(ValueError):
                    write_assign_operand_experiments(corpus / "generated-by-test")
            finally:
                if corpus.exists() and not any(corpus.iterdir()):
                    corpus.rmdir()

    def test_output_guard_uses_selected_corpus_root(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            corpus = root / "selected-corpus"

            with self.assertRaises(ValueError):
                write_assign_operand_experiments(
                    corpus / "generated",
                    corpus_directory=corpus,
                )

    def test_manifest_guard_rejects_hardlinked_destination(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            output = root / "output"
            output.mkdir()
            sentinel = root / "sentinel.json"
            sentinel.write_text("sentinel", encoding="utf-8")
            os.link(sentinel, output / "manifest.json")

            with self.assertRaises(ValueError):
                write_assign_instruction_experiments(output)

            self.assertEqual("sentinel", sentinel.read_text(encoding="utf-8"))
