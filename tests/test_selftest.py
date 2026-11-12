from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from progress_decompiler import app
from progress_decompiler.config import AppConfig, ConfigLoadResult
from progress_decompiler.selftest import (
    EXIT_FAILED,
    EXIT_PASS,
    EXIT_USAGE,
    RESULT_FILENAME,
    SCHEMA,
    run_self_test,
    self_test_main,
)

SYNTHETIC_R = b"\x00PROC Sample 1,,\x00"


class SelfTestTests(unittest.TestCase):
    def _fixture(self, root: Path) -> tuple[Path, Path]:
        input_path = root / "sample.r"
        input_path.write_bytes(SYNTHETIC_R)
        return input_path, root / "out"

    def test_pass_writes_artifacts_result_file_and_keeps_input(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            input_path, output = self._fixture(Path(temporary_directory))
            stdout = StringIO()
            code = run_self_test(input_path, output, stdout=stdout, stderr=StringIO())

            self.assertEqual(EXIT_PASS, code)
            self.assertEqual(SYNTHETIC_R, input_path.read_bytes())
            result = json.loads((output / RESULT_FILENAME).read_text(encoding="ascii"))
            self.assertEqual("pass", result["status"])
            self.assertEqual(SCHEMA, result["schema"])
            self.assertEqual("metadata", result["result_class"])
            self.assertEqual("cp850", result["source_encoding"])
            self.assertEqual(result, json.loads(stdout.getvalue()))
            self.assertTrue((output / "sample.relatorio.json").is_file())
            source = (output / "sample.p").read_bytes()
            self.assertEqual(source, source.decode("cp850").encode("cp850"))
            self.assertIn("DOCUMENTARY RECONSTRUCTION", source.decode("cp850"))
            self.assertEqual(
                "structural inspection with documentary source; functional reconstruction only for the proven subset, refused otherwise",
                result["claim"],
            )

    def test_windowed_process_without_standard_streams_still_passes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            input_path, output = self._fixture(Path(temporary_directory))
            code = run_self_test(input_path, output, stdout=None, stderr=None)

            self.assertEqual(EXIT_PASS, code)
            self.assertEqual(
                "pass", json.loads((output / RESULT_FILENAME).read_text(encoding="ascii"))["status"]
            )

    def test_invalid_input_fails_with_result_file_and_no_source(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            not_r = root / "sample.txt"
            not_r.write_bytes(SYNTHETIC_R)
            output = root / "out"
            output.mkdir()
            stderr = StringIO()
            code = run_self_test(not_r, output, stdout=StringIO(), stderr=stderr)

            self.assertEqual(EXIT_FAILED, code)
            self.assertIn("only .r files are supported", stderr.getvalue())
            result = json.loads((output / RESULT_FILENAME).read_text(encoding="ascii"))
            self.assertEqual("fail", result["status"])
            self.assertEqual("only .r files are supported", result["error"])
            self.assertEqual([RESULT_FILENAME], sorted(path.name for path in output.iterdir()))

    def test_missing_input_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            output = root / "out"
            output.mkdir()
            code = run_self_test(root / "absent.r", output, stderr=StringIO())

            self.assertEqual(EXIT_FAILED, code)
            result = json.loads((output / RESULT_FILENAME).read_text(encoding="ascii"))
            self.assertEqual("input path does not exist", result["error"])

    def test_existing_source_is_not_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            input_path, output = self._fixture(Path(temporary_directory))
            output.mkdir()
            existing = output / "sample.p"
            existing.write_bytes(b"/* keep */\n")
            code = run_self_test(input_path, output, stderr=StringIO())

            self.assertEqual(EXIT_FAILED, code)
            self.assertEqual(b"/* keep */\n", existing.read_bytes())
            self.assertFalse((output / "sample.relatorio.json").exists())
            result = json.loads((output / RESULT_FILENAME).read_text(encoding="ascii"))
            self.assertEqual("fail", result["status"])
            self.assertIn("already exists", result["error"])

    def test_existing_result_file_is_left_untouched(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            input_path, output = self._fixture(Path(temporary_directory))
            output.mkdir()
            marker = output / RESULT_FILENAME
            marker.write_bytes(b"old\n")
            code = run_self_test(input_path, output, stderr=StringIO())

            self.assertEqual(EXIT_FAILED, code)
            self.assertEqual(b"old\n", marker.read_bytes())
            self.assertFalse((output / "sample.p").exists())

    def test_source_without_documentary_marker_fails(self) -> None:
        def write_plain(path: Path, report: dict[str, object], *, line_ending: str = "crlf") -> None:
            path.write_bytes("/* plain */\n".encode("cp850"))

        with tempfile.TemporaryDirectory() as temporary_directory:
            input_path, output = self._fixture(Path(temporary_directory))
            with mock.patch(
                "progress_decompiler.inspection_service.write_documentary_reconstruction", write_plain
            ):
                code = run_self_test(input_path, output, stderr=StringIO())

            self.assertEqual(EXIT_FAILED, code)
            result = json.loads((output / RESULT_FILENAME).read_text(encoding="ascii"))
            self.assertEqual("source lacks the documentary marker", result["error"])

    def test_pass_writes_source_with_requested_line_ending(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            input_path, output = self._fixture(Path(temporary_directory))
            code = run_self_test(input_path, output, stderr=StringIO(), line_ending="lf")

            self.assertEqual(EXIT_PASS, code)
            raw = (output / "sample.p").read_bytes()

        self.assertIn(b"\n", raw)
        self.assertNotIn(b"\r", raw)

    def test_invalid_line_ending_fails_clearly(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            input_path, output = self._fixture(Path(temporary_directory))
            code = run_self_test(input_path, output, stderr=StringIO(), line_ending="cr")

            self.assertEqual(EXIT_FAILED, code)
            result = json.loads((output / RESULT_FILENAME).read_text(encoding="ascii"))
            self.assertIn("line_ending must be crlf or lf", result["error"])

    def test_wrong_argument_count_is_usage_error(self) -> None:
        stderr = StringIO()
        self.assertEqual(EXIT_USAGE, self_test_main([], stderr=stderr))
        self.assertEqual(EXIT_USAGE, self_test_main(["a.r"], stderr=stderr))
        self.assertEqual(EXIT_USAGE, self_test_main(["a.r", "out", "extra"], stderr=stderr))
        self.assertIn("usage: --self-test", stderr.getvalue())

    def test_app_main_routes_flag_without_importing_pyside(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            input_path, output = self._fixture(Path(temporary_directory))
            blocked = {"PySide6": None, "PySide6.QtWidgets": None}
            with mock.patch.dict(sys.modules, blocked), redirect_stdout(StringIO()):
                code = app.main(["progress-r-inspector", "--self-test", str(input_path), str(output)])

            self.assertEqual(EXIT_PASS, code)
            self.assertEqual(
                "pass", json.loads((output / RESULT_FILENAME).read_text(encoding="ascii"))["status"]
            )

    def test_app_main_self_test_uses_the_effective_configured_line_ending(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            input_path, output = self._fixture(Path(temporary_directory))
            settings = AppConfig(output_directory=Path(temporary_directory), line_ending="lf")
            config_result = ConfigLoadResult(settings, Path(temporary_directory) / "config.json")
            blocked = {"PySide6": None, "PySide6.QtWidgets": None}
            with (
                mock.patch.dict(sys.modules, blocked),
                mock.patch("progress_decompiler.app.load_config", return_value=config_result),
                redirect_stdout(StringIO()),
            ):
                code = app.main(["progress-r-inspector", "--self-test", str(input_path), str(output)])

            self.assertEqual(EXIT_PASS, code)
            raw = (output / "sample.p").read_bytes()

        self.assertIn(b"\n", raw)
        self.assertNotIn(b"\r", raw)


if __name__ == "__main__":
    unittest.main()
