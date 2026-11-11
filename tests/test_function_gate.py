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


if __name__ == "__main__":
    unittest.main()
