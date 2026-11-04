from pathlib import Path
from hashlib import sha256
import os
import tempfile
import unittest

from progress_decompiler.samples import (
    OPCODE_COUNT_ALIGNED_DERIVATION_EXPERIMENTS,
    OPCODE_COUNT_ALIGNED_HOLDOUT_EXPERIMENTS,
    OPCODE_BOUNDARY_HOLDOUT_EXPERIMENTS,
    OPCODE_COUNT_DERIVATION_EXPERIMENTS,
    OPCODE_COUNT_HOLDOUT_EXPERIMENTS,
    OPCODE_HOLDOUT_EXPERIMENTS,
    ASSIGN_INSTRUCTION_PATH_DERIVATION_CASES,
    ASSIGN_INSTRUCTION_PATH_DERIVATION_COMPARISONS,
    ASSIGN_INSTRUCTION_PATH_HOLDOUT_CASES,
    ASSIGN_INSTRUCTION_PATH_HOLDOUT_COMPARISONS,
    write_assign_instruction_experiments,
    write_assign_instruction_holdouts,
    write_assign_instruction_path_matrix,
    compare_compiled_samples,
    write_assign_operand_experiments,
    write_assign_operand_holdouts,
    write_controlled_samples,
    write_controlled_experiments,
    write_opcode_count_path_matrix,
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

    def test_opcode_experiments_prepend_fixed_control_procedure(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory) / "opcode"
            manifest = write_controlled_experiments(output)
            source = (output / "baseline" / "assign.p").read_text(encoding="cp850")

        self.assertEqual("FixedExperimentControl", manifest["fixed_control_procedure"])
        self.assertTrue(source.startswith("PROCEDURE FixedExperimentControl:"))
        self.assertIn("PROCEDURE ExperimentAssign:", source)

    def test_opcode_holdout_manifest_keeps_target_and_controls_disjoint(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory) / "holdout"
            manifest = write_controlled_experiments(
                output,
                experiments=OPCODE_HOLDOUT_EXPERIMENTS,
                manifest_format="controlled-abl-opcode-holdouts-v1",
            )

        self.assertEqual("controlled-abl-opcode-holdouts-v1", manifest["format"])
        self.assertEqual(
            {
                "repeat_loop_holdout",
                "comment_control_holdout",
                "procedure_name_control_holdout",
            },
            {item["identifier"] for item in manifest["experiments"]},
        )

    def test_opcode_holdout_target_keeps_derivation_name_width(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory) / "holdout"
            write_controlled_experiments(
                output,
                experiments=OPCODE_HOLDOUT_EXPERIMENTS,
                manifest_format="controlled-abl-opcode-holdouts-v1",
            )
            source = (output / "variant" / "repeat_loop.p").read_text(encoding="cp850")
            baseline_exists = (output / "baseline" / "repeat_loop.p").is_file()
            stale_name_exists = (output / "baseline" / "repeat_loop_holdout.p").exists()

        procedure_name = "ExperimentRepeatLoop"
        self.assertEqual(20, len(procedure_name))
        self.assertIn(f"PROCEDURE {procedure_name}:", source)
        self.assertIn("end procedure.", source)
        self.assertTrue(baseline_exists)
        self.assertFalse(stale_name_exists)

    def test_opcode_boundary_holdout_manifest_keeps_axes_explicit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory) / "boundary-holdout"
            manifest = write_controlled_experiments(
                output,
                experiments=OPCODE_BOUNDARY_HOLDOUT_EXPERIMENTS,
                manifest_format="controlled-abl-opcode-boundary-holdouts-v1",
            )

        self.assertEqual("controlled-abl-opcode-boundary-holdouts-v1", manifest["format"])
        self.assertEqual(
            {
                "repeat_count_holdout",
                "repeat_body_control_holdout",
                "repeat_count_step_holdout",
                "repeat_header_option_holdout",
                "repeat_comment_control_holdout",
                "repeat_name_control_holdout",
            },
            {item["identifier"] for item in manifest["experiments"]},
        )

    def test_opcode_boundary_name_control_keeps_name_width_equal(self) -> None:
        experiment = next(
            item for item in OPCODE_BOUNDARY_HOLDOUT_EXPERIMENTS
            if item.identifier == "repeat_name_control_holdout"
        )
        baseline_name = "BoundaryRepeatNameAlpha"
        variant_name = "BoundaryRepeatNameBravo"
        self.assertEqual(len(baseline_name), len(variant_name))
        self.assertIn(f"PROCEDURE {baseline_name}:", experiment.baseline_source)
        self.assertIn(f"PROCEDURE {variant_name}:", experiment.variant_source)

    def test_opcode_count_matrix_separates_axes_and_controls(self) -> None:
        derivation_ids = {item.identifier for item in OPCODE_COUNT_DERIVATION_EXPERIMENTS}
        holdout_ids = {item.identifier for item in OPCODE_COUNT_HOLDOUT_EXPERIMENTS}
        self.assertEqual(9, len(derivation_ids))
        self.assertEqual(6, len(holdout_ids))
        self.assertTrue(derivation_ids.isdisjoint(holdout_ids))
        self.assertTrue(any("nested" in item.construct for item in OPCODE_COUNT_DERIVATION_EXPERIMENTS))
        self.assertEqual(
            {
                "count_comment_control_holdout",
                "count_whitespace_control_holdout",
                "count_name_control_holdout",
            },
            {item.identifier for item in OPCODE_COUNT_HOLDOUT_EXPERIMENTS if "control" in item.identifier},
        )
        name_control = next(
            item for item in OPCODE_COUNT_HOLDOUT_EXPERIMENTS
            if item.identifier == "count_name_control_holdout"
        )
        self.assertEqual(
            len("CountNameHoldoutAlpha"),
            len("CountNameHoldoutBravo"),
        )
        self.assertIn("CountNameHoldoutAlpha", name_control.baseline_source)
        self.assertIn("CountNameHoldoutBravo", name_control.variant_source)

    def test_aligned_count_holdout_preserves_layout_identity_without_reusing_sources(self) -> None:
        derivation = OPCODE_COUNT_ALIGNED_DERIVATION_EXPERIMENTS[0]
        holdout = OPCODE_COUNT_ALIGNED_HOLDOUT_EXPERIMENTS[0]
        sources = {
            sha256(source.encode("cp850")).hexdigest()
            for experiment in (derivation, holdout)
            for source in (experiment.baseline_source, experiment.variant_source)
        }

        self.assertEqual("CountRepeatAligned", derivation.procedure_name)
        self.assertEqual(derivation.procedure_name, holdout.procedure_name)
        self.assertEqual("repeat_count_aligned", derivation.source_stem)
        self.assertEqual(derivation.source_stem, holdout.source_stem)
        self.assertEqual(4, len(sources))
        self.assertIn("REPEAT:\r\n    LEAVE.", holdout.baseline_source)
        self.assertEqual(3, holdout.baseline_source.count("REPEAT:"))
        self.assertEqual(4, holdout.variant_source.count("REPEAT:"))

    def test_count_path_matrix_reuses_compile_path_across_counts(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            output = Path(temporary_directory) / "matrix"
            manifest = write_opcode_count_path_matrix(output)

            cells = {item["cell_id"]: item for item in manifest["cells"]}
            source_a_one = (output / cells["path-a/count-one"]["source_snapshot"]).read_bytes()
            source_a_two = (output / cells["path-a/count-two"]["source_snapshot"]).read_bytes()

        self.assertEqual("controlled-abl-opcode-count-path-matrix-v1", manifest["format"])
        self.assertEqual(4, len(manifest["cells"]))
        self.assertEqual(
            cells["path-a/count-one"]["compile_source"],
            cells["path-a/count-two"]["compile_source"],
        )
        self.assertNotEqual(source_a_one, source_a_two)
        self.assertEqual(
            cells["path-a/count-one"]["source_sha256"],
            cells["path-b/count-one"]["source_sha256"],
        )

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

        self.assertEqual("controlled-abl-assign-instruction-frame-v4", manifest["format"])
        self.assertEqual(14, len(manifest["cases"]))
        self.assertEqual(12, len(manifest["comparisons"]))
        self.assertEqual(["normal", "min-size"], manifest["compile_modes"])
        self.assertIn("ASSIGN sampleA = 101", alpha_source)
        self.assertIn("ASSIGN sampleB = 257", alpha_source)
        self.assertNotEqual(alpha_source.split("PROCEDURE", 1)[0], reordered_source.split("PROCEDURE", 1)[0])
        self.assertNotIn("ASSIGN ", none_source)
        self.assertEqual(2, none_source.count("RETURN."))
        self.assertIn("ASSIGN sampleB = 101", target_swap_source)
        self.assertIn("ASSIGN sampleA = 257", target_swap_source)
        self.assertEqual("controlled-abl-assign-instruction-frame-holdout-v4", holdouts["format"])
        self.assertEqual(2, len(holdouts["cases"]))
        self.assertEqual(
            {item["case_id"] for item in holdouts["cases"]},
            {"assign_instruction_h1_one_beta", "assign_instruction_h2_three_bab"},
        )
        derivation_hashes = {item["source_sha256"] for item in manifest["cases"]}
        holdout_hashes = {item["source_sha256"] for item in holdouts["cases"]}
        self.assertTrue(holdout_hashes.isdisjoint(derivation_hashes))

    def test_assign_instruction_path_matrix_manifest_declares_same_path_pairs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            derivation = write_assign_instruction_path_matrix(
                root / "derivation",
                cases=ASSIGN_INSTRUCTION_PATH_DERIVATION_CASES,
                comparisons=ASSIGN_INSTRUCTION_PATH_DERIVATION_COMPARISONS,
                phase="derivation",
            )
            holdout = write_assign_instruction_path_matrix(
                root / "holdout",
                cases=ASSIGN_INSTRUCTION_PATH_HOLDOUT_CASES,
                comparisons=ASSIGN_INSTRUCTION_PATH_HOLDOUT_COMPARISONS,
                phase="holdout",
            )
            derivation_source = (
                root / "derivation" / derivation["cases"][0]["source_file"]
            ).read_text(encoding="cp850")

        self.assertEqual("controlled-abl-assign-instruction-path-matrix-v1", derivation["format"])
        self.assertEqual(6, len(derivation["cases"]))
        self.assertEqual(4, len(derivation["comparisons"]))
        self.assertEqual("program", derivation["source_stem"])
        self.assertEqual("source-snapshots", Path(derivation["cases"][0]["source_file"]).parts[0])
        self.assertIn("PROCEDURE FrameAlpha", derivation_source)
        self.assertEqual("holdout", holdout["phase"])
        self.assertEqual(6, len(holdout["cases"]))
        self.assertEqual(4, len(holdout["comparisons"]))
        self.assertTrue(
            {item["source_sha256"] for item in derivation["cases"]}.isdisjoint(
                {item["source_sha256"] for item in holdout["cases"]}
            )
        )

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
