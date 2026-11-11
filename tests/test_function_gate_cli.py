"""CLI contract tests for the function behaviour gate; never invoke OpenEdge."""
from __future__ import annotations

import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from progress_decompiler import cli


class FunctionGateCliTests(unittest.TestCase):
    def invoke(self, *arguments):
        with patch("sys.argv", ["progress-decompiler", *map(str, arguments)]):
            return cli.main()

    def test_repeated_r_code_paths_are_passed_to_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first, second = root / "a.r", root / "b.r"
            for path in (first, second):
                path.touch()
            corpus = root / "corpus"
            corpus.mkdir()
            output = root / "output"
            with patch("progress_decompiler.function_gate.run_function_gate") as run:
                self.invoke("--function-behaviour-gate", output, "--corpus", corpus,
                            "--r-code", first, "--r-code", second,
                            "--openedge-executable", "fake", "--openedge-dlc", "fake-dlc",
                            "--openedge-wrkdir", "fake-work")
            self.assertEqual([first, second], run.call_args.args[0])

    def test_default_corpus_scan_is_recursive(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "referencias"
            nested = root / "sub" / "deep"
            nested.mkdir(parents=True)
            binary = nested / "sample.r"
            binary.touch()
            with patch("progress_decompiler.cli.Path", wraps=Path):
                # Explicit corpus stands in for the default referencias directory.
                output = root.parent / "out"
                with patch("progress_decompiler.function_gate.run_function_gate") as run:
                    self.invoke("--function-behaviour-gate", output, "--corpus", root,
                                "--openedge-executable", "fake", "--openedge-dlc", "fake-dlc",
                                "--openedge-wrkdir", "fake-work")
            self.assertEqual([binary], run.call_args.args[0])

    def test_requires_all_three_openedge_settings(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            error = io.StringIO()
            with contextlib.redirect_stderr(error), self.assertRaises(SystemExit) as raised:
                self.invoke("--function-behaviour-gate", root / "out", "--corpus", root)
            self.assertEqual(2, raised.exception.code)
            self.assertIn("--openedge-executable, --openedge-dlc, and --openedge-wrkdir are required", error.getvalue())

    def test_rejects_output_directory_inside_corpus(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "sample.r").touch()
            error = io.StringIO()
            with contextlib.redirect_stderr(error), self.assertRaises(SystemExit) as raised:
                self.invoke("--function-behaviour-gate", root / "nested-out", "--corpus", root,
                            "--r-code", root / "sample.r", "--openedge-executable", "fake",
                            "--openedge-dlc", "fake-dlc", "--openedge-wrkdir", "fake-work")
            self.assertEqual(2, raised.exception.code)
            self.assertIn("inside", error.getvalue().lower())


if __name__ == "__main__":
    unittest.main()
