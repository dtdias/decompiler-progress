import copy as copy_module
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

from progress_decompiler.generated_source_validation import (
    promote_result_class,
    validate_generated_source,
)
from progress_decompiler.openedge import OpenEdgeConfig, OpenEdgeConfigurationError, validate_openedge_config


class ValidateGeneratedSourceTests(unittest.TestCase):
    def _write_source(self, directory: Path) -> Path:
        path = directory / "program.p"
        path.write_bytes("ASSIGN x = 1.".encode("cp850"))
        return path

    def _make_config(self, directory: Path) -> OpenEdgeConfig:
        executable = directory / "fake_prowin.exe"
        executable.write_bytes(b"not a real compiler")
        dlc = directory / "dlc"
        dlc.mkdir()
        wrkdir = directory / "wrkdir"
        wrkdir.mkdir()
        return OpenEdgeConfig(executable=executable, dlc=dlc, wrkdir=wrkdir)

    def test_skipped_without_config(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            source = self._write_source(tmp_path)
            before = sha256(source.read_bytes()).hexdigest()

            result = validate_generated_source(source, None)

            self.assertEqual(result["status"], "skipped")
            self.assertIn("reason", result)
            self.assertEqual(sha256(source.read_bytes()).hexdigest(), before)

    def test_configuration_error_is_returned_not_raised(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            source = self._write_source(tmp_path)
            config = OpenEdgeConfig(
                executable=tmp_path / "missing.exe",
                dlc=tmp_path / "missing_dlc",
                wrkdir=tmp_path / "missing_wrkdir",
            )

            result = validate_generated_source(source, config)

            self.assertEqual(result["status"], "configuration_error")
            self.assertIn("reason", result)

    def test_configuration_error_message_matches_validator(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            config = OpenEdgeConfig(
                executable=tmp_path / "missing.exe",
                dlc=tmp_path / "dlc",
                wrkdir=tmp_path / "wrkdir",
            )
            with self.assertRaises(OpenEdgeConfigurationError) as context:
                validate_openedge_config(config)
            expected_reason = str(context.exception)

            source = self._write_source(tmp_path)
            result = validate_generated_source(source, config)
            self.assertEqual(result["reason"], expected_reason)

    def test_compiles_isolated_copy_and_cleans_up_on_success(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            source = self._write_source(tmp_path)
            before = sha256(source.read_bytes()).hexdigest()
            config = self._make_config(tmp_path)
            captured: dict[str, Path] = {}

            def fake_compiler(compiled_source: Path, driver: Path, cfg: OpenEdgeConfig, workdir: Path) -> dict:
                captured["workdir"] = workdir
                self.assertNotEqual(compiled_source, source)
                self.assertEqual(compiled_source.suffix, ".p")
                self.assertEqual(driver.suffix, ".p")
                self.assertEqual(compiled_source.read_bytes(), source.read_bytes())
                return {"status": "compiled", "return_code": 0, "stdout": "ok", "stderr": ""}

            result = validate_generated_source(source, config, compiler=fake_compiler)

            self.assertEqual(result["status"], "compiled")
            self.assertEqual(result["return_code"], 0)
            self.assertEqual(result["source_sha256"], before)
            self.assertEqual(result["compile_identity"]["compiler_path"], str(config.executable.resolve()))
            self.assertIn("compiler_sha256", result["compile_identity"])
            self.assertEqual(sha256(source.read_bytes()).hexdigest(), before)
            self.assertFalse(captured["workdir"].exists())

    def test_compiler_error_is_reported_without_fabricating_success(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            source = self._write_source(tmp_path)
            config = self._make_config(tmp_path)

            def fake_compiler(compiled_source: Path, driver: Path, cfg: OpenEdgeConfig, workdir: Path) -> dict:
                return {
                    "status": "compiler_error",
                    "return_code": 1,
                    "stdout": "",
                    "stderr": "compile failed",
                    "compiler_status": "ERROR=YES\nMESSAGE_COUNT=1\n",
                }

            result = validate_generated_source(source, config, compiler=fake_compiler)

            self.assertEqual(result["status"], "compiler_error")
            self.assertEqual(result["return_code"], 1)
            self.assertEqual(result["compiler_status"], "ERROR=YES\nMESSAGE_COUNT=1\n")

    def test_never_passes_an_r_file_to_the_compiler(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            tmp_path = Path(temporary_directory)
            source = self._write_source(tmp_path)
            config = self._make_config(tmp_path)

            def fake_compiler(compiled_source: Path, driver: Path, cfg: OpenEdgeConfig, workdir: Path) -> dict:
                self.assertNotEqual(compiled_source.suffix, ".r")
                self.assertNotEqual(driver.suffix, ".r")
                return {"status": "compiled", "return_code": 0, "stdout": "", "stderr": ""}

            validate_generated_source(source, config, compiler=fake_compiler)


class PromoteResultClassTests(unittest.TestCase):
    SOURCE = "ASSIGN x = 1.\r\n"
    ENCODING = "cp850"

    def _report(self, *, result_class: str = "family-validated", functional_status: str = "accepted") -> dict:
        return {
            "result_class": "metadata",
            "reconstructed_abl": self.SOURCE,
            "reconstruction": {
                "result_class": result_class,
                "output_encoding": self.ENCODING,
                "functional_reconstruction": {"status": functional_status},
            },
        }

    def _source_sha256(self) -> str:
        return sha256(self.SOURCE.encode(self.ENCODING)).hexdigest()

    def _compiled_validation(self, *, source_sha256: str | None = None, **identity_overrides: object) -> dict:
        identity = {
            "compiler_path": "C:/dlc/bin/prowin32.exe",
            "compiler_sha256": sha256(b"fake compiler bytes").hexdigest(),
        }
        identity.update(identity_overrides)
        return {
            "status": "compiled",
            "return_code": 0,
            "stdout": "ok",
            "stderr": "",
            "source_sha256": source_sha256 if source_sha256 is not None else self._source_sha256(),
            "compile_identity": identity,
        }

    def test_promotes_when_all_evidence_fields_match(self) -> None:
        report = self._report()
        validation = self._compiled_validation()

        promoted = promote_result_class(report, validation)

        self.assertEqual(promoted["reconstruction"]["result_class"], "compilation-validated")
        self.assertEqual(promoted["reconstruction"]["compilation"], validation)
        self.assertNotIn("reason", promoted["reconstruction"]["compilation"])

    def test_does_not_mutate_the_input_report_or_validation(self) -> None:
        report = self._report()
        validation = self._compiled_validation()
        report_before = copy_module.deepcopy(report)
        validation_before = copy_module.deepcopy(validation)

        promote_result_class(report, validation)

        self.assertEqual(report, report_before)
        self.assertEqual(validation, validation_before)

    def test_non_compiled_statuses_keep_the_original_result_class(self) -> None:
        for status in ("skipped", "configuration_error", "compiler_error", "something_unknown"):
            with self.subTest(status=status):
                report = self._report(result_class="partial-non-compilable", functional_status="not-attempted")
                validation = {"status": status, "reason": "n/a"}

                promoted = promote_result_class(report, validation)

                self.assertEqual(promoted["reconstruction"]["result_class"], "partial-non-compilable")
                self.assertIn("reason", promoted["reconstruction"]["compilation"])

    def test_missing_compile_identity_fields_block_promotion(self) -> None:
        report = self._report()
        validation = self._compiled_validation()
        del validation["compile_identity"]["compiler_sha256"]

        promoted = promote_result_class(report, validation)

        self.assertEqual(promoted["reconstruction"]["result_class"], "family-validated")
        self.assertIn("reason", promoted["reconstruction"]["compilation"])

    def test_mismatched_source_sha256_blocks_promotion_with_reason(self) -> None:
        report = self._report()
        validation = self._compiled_validation(source_sha256="0" * 64)

        promoted = promote_result_class(report, validation)

        self.assertEqual(promoted["reconstruction"]["result_class"], "family-validated")
        self.assertIn("reason", promoted["reconstruction"]["compilation"])
        self.assertIn("source_sha256", promoted["reconstruction"]["compilation"]["reason"])

    def test_refused_functional_reconstruction_is_never_promoted(self) -> None:
        report = self._report(result_class="partial-non-compilable", functional_status="refused")
        validation = self._compiled_validation()

        promoted = promote_result_class(report, validation)

        self.assertEqual(promoted["reconstruction"]["result_class"], "partial-non-compilable")
        self.assertIn("refused", promoted["reconstruction"]["compilation"]["reason"])


if __name__ == "__main__":
    unittest.main()
