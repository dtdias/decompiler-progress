from pathlib import Path
import tempfile
import unittest

from progress_decompiler.samples import (
    compare_compiled_samples,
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
