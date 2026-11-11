"""Unit and opt-in OpenEdge coverage for the restricted function gate."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from progress_decompiler.function_gate import (
    build_harness,
    extract_oracle_function,
    parameter_vectors,
    rename_function_calls,
)
from progress_decompiler.openedge import OpenEdgeConfig


REPO_ROOT = Path(__file__).resolve().parents[1]


class ParameterVectorTests(unittest.TestCase):
    def test_supported_parameter_types_have_deterministic_values(self):
        vectors = parameter_vectors(["INTEGER", "CHARACTER", "LOGICAL"])
        self.assertTrue(vectors)
        self.assertLessEqual(len(vectors), 64)
        self.assertTrue(all(len(vector) == 3 for vector in vectors))
        self.assertTrue(all(isinstance(value, str) for vector in vectors for value in vector))

    def test_vector_count_is_capped_at_64(self):
        self.assertEqual(64, len(parameter_vectors(["INTEGER"] * 8)))

    def test_single_parameter_vectors_include_required_values(self):
        self.assertEqual([(x,) for x in ("0", "1", "-1", "255", "65535", "2147483647", "?")], parameter_vectors(["INTEGER"]))
        self.assertEqual([(x,) for x in ("?", '""', '"  abc  "', '"x"', '"?"', '" a b "')], parameter_vectors(["CHARACTER"]))
        self.assertEqual([(x,) for x in ("TRUE", "FALSE", "?")], parameter_vectors(["LOGICAL"]))

    def test_decimal_and_date_vectors_are_deterministic(self):
        from progress_decompiler.function_gate import _parameter_types

        self.assertEqual([(x,) for x in ("0", "1.5", "-2.75", "1000.125", "?")], parameter_vectors(["DECIMAL"]))
        self.assertEqual([(x,) for x in ("1/1/2024", "2/29/2024", "12/31/1999", "?")], parameter_vectors(["DATE"]))
        self.assertEqual(["DECIMAL", "DATE"], _parameter_types("FUNCTION F RETURNS INTEGER (INPUT d AS DECIMAL, INPUT dt AS DATE): RETURN 1. END FUNCTION."))


class OracleExtractionTests(unittest.TestCase):
    def test_extracts_name_case_insensitively(self):
        source = "FUNCTION colorbgr RETURNS INTEGER (): RETURN 1. END FUNCTION."
        result = extract_oracle_function(source, "ColorBGR")
        self.assertIsNotNone(result)
        self.assertIn("colorbgr", result.lower())

    def test_refuses_multiple_matching_definitions(self):
        source = (
            "FUNCTION ColorBGR RETURNS INTEGER (): RETURN 1. END FUNCTION.\n"
            "FUNCTION colorbgr RETURNS INTEGER (): RETURN 2. END FUNCTION."
        )
        self.assertIsNone(extract_oracle_function(source, "ColorBGR"))


class HarnessTests(unittest.TestCase):
    def test_reconstructed_and_oracle_names_are_isolated(self):
        harness, vectors = build_harness(
            "ColorBGR",
            "FUNCTION ColorBGR RETURNS INTEGER (): RETURN 1. END FUNCTION.",
            "FUNCTION ColorBGR RETURNS INTEGER (): RETURN 2. END FUNCTION.",
            ["INTEGER", "CHARACTER", "LOGICAL"],
        )
        self.assertIn("Rec_ColorBGR", harness)
        self.assertIn("Ora_ColorBGR", harness)
        self.assertNotEqual([], vectors)
        self.assertLessEqual(len(vectors), 64)

    def test_renames_declarations_and_calls_but_not_strings(self):
        reconstructed = 'FUNCTION ColorBGR RETURNS INTEGER (): RETURN Helper(ColorBGR()). END FUNCTION. /* "ColorBGR" */'
        oracle = 'FUNCTION ColorBGR RETURNS INTEGER (): RETURN Helper(ColorBGR()). END FUNCTION.'
        rec_helper = "FUNCTION Helper RETURNS INTEGER (INPUT n AS INTEGER): RETURN n. END FUNCTION."
        ora_helper = "FUNCTION Helper RETURNS INTEGER (INPUT n AS INTEGER): RETURN n. END FUNCTION."
        harness, _ = build_harness("ColorBGR", reconstructed, oracle, [],
                                   reconstructed_functions=[rec_helper, reconstructed],
                                   oracle_functions=[ora_helper, oracle])
        self.assertIn("FUNCTION Rec_ColorBGR", harness)
        self.assertIn("RETURN Rec_Helper(Rec_ColorBGR())", harness)
        self.assertIn("RETURN Ora_Helper(Ora_ColorBGR())", harness)
        self.assertIn('"ColorBGR"', harness)

    def test_rename_function_calls_leaves_strings_unchanged(self):
        source = 'FUNCTION F RETURNS CHARACTER (): RETURN "Helper()" + Helper(). END FUNCTION. /* Helper() */'
        renamed = rename_function_calls(source, ["F", "Helper"], "Rec_")
        self.assertIn("FUNCTION Rec_F", renamed)
        self.assertIn("Rec_Helper()", renamed)
        self.assertIn('"Helper()"', renamed)
        self.assertIn("/* Helper() */", renamed)

    def test_missing_oracle_dependency_is_marked_not_decoded(self):
        from progress_decompiler.function_gate import run_function_gate

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            corpus = root / "corpus"
            corpus.mkdir()
            source = corpus / "plain.r"
            source.write_bytes(b"input")
            config = OpenEdgeConfig(root / "compiler", root, root)
            decoded = [{"name": "F", "status": "decoded", "block_offset": 0,
                        "abl": "FUNCTION F RETURNS INTEGER (): RETURN Helper(). END FUNCTION."}]
            oracle_path = corpus / "plain.p"
            oracle_path.write_text("FUNCTION F RETURNS INTEGER (): RETURN Helper(). END FUNCTION.\nFUNCTION Helper RETURNS INTEGER (): RETURN Deep(). END FUNCTION.\nFUNCTION Deep RETURNS INTEGER (): RETURN 1. END FUNCTION.", encoding="cp850")
            with patch("progress_decompiler.function_gate.openedge.validate_openedge_config"), \
                 patch("progress_decompiler.function_gate.function_decoder.decode_functions", return_value=decoded), \
                 patch("progress_decompiler.function_gate.openedge._compile_one", return_value={"status": "compiled"}), \
                 patch("progress_decompiler.function_gate.subprocess.run") as run:
                result = run_function_gate([source], corpus_root=corpus, output_dir=root / "out", config=config)
            self.assertEqual("dependency-not-decoded", result["files"][0]["functions"][0]["behaviour"])
            self.assertEqual({"helper", "deep"}, {name.casefold() for name in result["files"][0]["functions"][0]["dependencies"]})
            harness = (root / "out" / "plain" / "F-harness.p").read_bytes().decode("cp850")
            self.assertIn("FUNCTION Ora_Helper", harness)
            self.assertIn("FUNCTION Ora_Deep", harness)
            self.assertIn("RETURN Ora_Helper()", harness)
            run.assert_not_called()

    def test_missing_oracle_is_not_executed_or_approved(self):
        from progress_decompiler.function_gate import run_function_gate

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            corpus = root / "corpus"
            corpus.mkdir()
            source = corpus / "plain.r"
            source.write_bytes(b"input")
            config = OpenEdgeConfig(root / "compiler", root, root)
            decoded = [{"name": "F", "status": "decoded", "block_offset": 0,
                        "abl": "FUNCTION F RETURNS INTEGER (): RETURN 1. END FUNCTION."}]
            with patch("progress_decompiler.function_gate.openedge.validate_openedge_config"), \
                 patch("progress_decompiler.function_gate.function_decoder.decode_functions", return_value=decoded), \
                 patch("progress_decompiler.function_gate.openedge._compile_one", return_value={"status": "compiled"}), \
                 patch("progress_decompiler.function_gate.subprocess.run") as run:
                result = run_function_gate([source], corpus_root=corpus, output_dir=root / "out", config=config)
            self.assertEqual("no-oracle", result["files"][0]["functions"][0]["behaviour"])
            run.assert_not_called()


@unittest.skipUnless(
    os.environ.get("PROGRESS_R_OPENEDGE_DLC"),
    "set PROGRESS_R_OPENEDGE_DLC to enable the OpenEdge function gate",
)
class FunctionGateOpenEdgeTests(unittest.TestCase):
    def test_colorbgr_has_same_calls_and_no_diff(self):
        from progress_decompiler.function_gate import run_function_gate

        dlc = Path(os.environ["PROGRESS_R_OPENEDGE_DLC"])
        if not dlc.is_dir():
            self.skipTest(f"OpenEdge DLC is not an existing directory: {dlc}")
        executable = dlc / "bin" / "_progres.exe"
        if not executable.is_file():
            self.skipTest(f"OpenEdge compiler not found: {executable}")
        source = REPO_ROOT / "referencias" / "dvbb01.r"
        if not source.is_file():
            self.skipTest(f"reference evidence not present: {source}")

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            wrkdir = root / "wrkdir"
            wrkdir.mkdir()
            report = run_function_gate(
                [source],
                corpus_root=REPO_ROOT / "referencias",
                output_dir=root / "out",
                config=OpenEdgeConfig(executable=executable, dlc=dlc, wrkdir=wrkdir),
            )

        files = report["files"]
        functions = [function for file_report in files for function in file_report["functions"]]
        color = next(function for function in functions if function["name"].lower() == "colorbgr")
        calls = color["calls"]
        self.assertTrue(any(call["status"] == "SAME" for call in calls))
        self.assertFalse(any(call["status"] == "DIFF" for call in calls))
        self.assertEqual("same", color["behaviour"])

    def test_dvcs05b_approved_functions_have_no_diff(self):
        from progress_decompiler.function_gate import run_function_gate

        dlc = Path(os.environ["PROGRESS_R_OPENEDGE_DLC"])
        if not dlc.is_dir() or not (dlc / "bin" / "_progres.exe").is_file():
            self.skipTest("OpenEdge compiler unavailable")
        source = REPO_ROOT / "referencias" / "dvcs05b.r"
        if not source.is_file():
            self.skipTest(f"reference evidence not present: {source}")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            wrkdir = root / "wrkdir"
            wrkdir.mkdir()
            report = run_function_gate([source], corpus_root=REPO_ROOT / "referencias", output_dir=root / "out",
                                       config=OpenEdgeConfig(executable=dlc / "bin" / "_progres.exe", dlc=dlc, wrkdir=wrkdir))
        approved = {"fnisserienfe", "normalizaref", "nvlref"}
        functions = [f for file_report in report["files"] for f in file_report["functions"] if f["name"].lower() in approved]
        self.assertEqual(approved, {f["name"].lower() for f in functions})
        self.assertTrue(all(f["behaviour"] == "same" for f in functions))
        self.assertTrue(all(f["calls"] for f in functions))
        self.assertFalse(any(call["status"] == "DIFF" for f in functions for call in f.get("calls", [])))


if __name__ == "__main__":
    unittest.main()
