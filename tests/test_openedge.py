import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

from progress_decompiler.openedge import (
    OpenEdgeConfig,
    OpenEdgeConfigurationError,
    _decode_process_output,
    _compile_with_retries,
    _observe_instruction_frames,
    _profile,
    _status_value,
    controlled_driver_source,
    run_opcode_count_aligned_derivation_experiments,
    run_opcode_count_aligned_holdout_experiments,
    run_opcode_count_path_matrix_experiments,
    validate_opcode_count_path_matrix,
    run_opcode_boundary_holdout_experiments,
    run_opcode_count_derivation_experiments,
    run_opcode_count_holdout_experiments,
    run_assign_instruction_experiments,
    run_assign_instruction_path_matrix_experiments,
    validate_assign_instruction_path_matrix,
    run_openedge_experiments,
    run_stability_experiments,
    run_literal_holdout,
)
from progress_decompiler.literal_hypothesis import profile_fingerprint, write_rule
from progress_decompiler.samples import write_stability_holdout
from progress_decompiler import cli


FAKE_COMPILER = (
    "import pathlib,sys; "
    "p=sys.argv[sys.argv.index('-param')+1].split('|'); "
    "source=pathlib.Path(p[0]).read_bytes(); out=pathlib.Path(p[1]); out.mkdir(); "
    "name=source.split(b'PROCEDURE ')[1].split(b':')[0]; "
    "(out/(pathlib.Path(p[0]).stem+'.r')).write_bytes(b'\\x00PROC '+name+b' 1,,\\x00'); "
    "pathlib.Path(p[2]).write_text('ERROR=NO\\n',encoding='cp850')"
)


class OpenEdgeExperimentTests(unittest.TestCase):
    @staticmethod
    def _segmented_r_code() -> bytes:
        data = bytearray(160)
        data[:4] = bytes.fromhex("09d3ce56")
        struct.pack_into("<I", data, 0x38, 64)
        struct.pack_into("<8I", data, 64, 96, 112, 128, 0, 16, 16, 16, 0)
        data[96:112] = b"TEXT-SEGMENT-000"
        data[112:128] = b"DEBUG-SEGMENT-00"
        data[128:144] = b"INIT-SEGMENT-000"
        return bytes(data)

    def test_assign_instruction_cli_uses_internal_corpus_default(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            arguments = [
                "progress-decompiler",
                "--config",
                str(root / "config.json"),
                "--run-openedge-assign-instruction-frame",
                str(root / "samples"),
                "--openedge-executable",
                str(root / "progres.exe"),
                "--openedge-dlc",
                str(root),
                "--openedge-wrkdir",
                str(root),
                "--output",
                str(root / "report.json"),
            ]
            report = {"instruction_evidence": {"status": "inconclusive"}}
            with (
                patch.object(sys, "argv", arguments),
                patch("progress_decompiler.cli.run_assign_instruction_experiments", return_value=report) as runner,
                patch("progress_decompiler.cli.write_json_report") as writer,
            ):
                self.assertEqual(0, cli.main())

        self.assertEqual(Path("referencias"), runner.call_args.kwargs["corpus_directory"])
        writer.assert_called_once()
        self.assertEqual(Path("referencias"), writer.call_args.kwargs["corpus_directory"])

    def test_assign_instruction_path_cli_selects_derivation_runner(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            arguments = [
                "progress-decompiler",
                "--config",
                str(root / "config.json"),
                "--run-openedge-assign-instruction-path-derivation",
                str(root / "samples"),
                "--openedge-executable",
                str(root / "progres.exe"),
                "--openedge-dlc",
                str(root),
                "--openedge-wrkdir",
                str(root),
                "--output",
                str(root / "report.json"),
            ]
            report = {"manifest": {"comparisons": [{"comparison_id": "test"}]}}
            with (
                patch.object(sys, "argv", arguments),
                patch(
                    "progress_decompiler.cli.run_assign_instruction_path_matrix_experiments",
                    return_value=report,
                ) as runner,
                patch("progress_decompiler.cli.write_json_report"),
            ):
                self.assertEqual(0, cli.main())

        self.assertEqual(Path("referencias"), runner.call_args.kwargs["corpus_directory"])

    def test_assign_operand_holdout_cli_uses_internal_corpus_default(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            arguments = [
                "progress-decompiler",
                "--config",
                str(root / "config.json"),
                "--write-assign-operand-holdouts",
                str(root / "holdouts"),
            ]
            manifest = {"cases": []}
            with (
                patch.object(sys, "argv", arguments),
                patch("progress_decompiler.samples.write_assign_operand_holdouts", return_value=manifest) as writer,
            ):
                self.assertEqual(0, cli.main())

        self.assertEqual(Path("referencias"), writer.call_args.kwargs["corpus_directory"])

    def test_opcode_boundary_runner_uses_boundary_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config = OpenEdgeConfig(root / "progres.exe", root, root)
            with patch(
                "progress_decompiler.openedge.run_openedge_experiments",
                return_value={"experiments": []},
            ) as runner:
                result = run_opcode_boundary_holdout_experiments(root / "output", config)

        self.assertEqual([], result["experiments"])
        self.assertEqual(
            "controlled-abl-opcode-boundary-holdouts-v1",
            runner.call_args.kwargs["manifest_format"],
        )

    def test_opcode_count_runners_keep_phases_and_compile_mode_explicit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config = OpenEdgeConfig(root / "progres.exe", root, root)
            with patch(
                "progress_decompiler.openedge.run_openedge_experiments",
                return_value={"experiments": []},
            ) as runner:
                self.assertEqual(
                    [],
                    run_opcode_count_derivation_experiments(
                        root / "derivation", config, compile_mode="min-size"
                    )["experiments"],
                )
                self.assertEqual(
                    [],
                    run_opcode_count_holdout_experiments(
                        root / "holdout", config, compile_mode="normal"
                    )["experiments"],
                )

        calls = runner.call_args_list
        self.assertEqual(2, len(calls))
        self.assertEqual("controlled-abl-opcode-count-derivation-v1", calls[0].kwargs["manifest_format"])
        self.assertEqual("min-size", calls[0].kwargs["compile_mode"])
        self.assertEqual("controlled-abl-opcode-count-holdout-v1", calls[1].kwargs["manifest_format"])
        self.assertEqual("normal", calls[1].kwargs["compile_mode"])

    def test_aligned_opcode_count_runners_keep_layout_phase_explicit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config = OpenEdgeConfig(root / "progres.exe", root, root)
            with patch(
                "progress_decompiler.openedge.run_openedge_experiments",
                return_value={"experiments": []},
            ) as runner:
                self.assertEqual(
                    [],
                    run_opcode_count_aligned_derivation_experiments(
                        root / "derivation", config, compile_mode="normal"
                    )["experiments"],
                )
                self.assertEqual(
                    [],
                    run_opcode_count_aligned_holdout_experiments(
                        root / "holdout", config, compile_mode="normal"
                    )["experiments"],
                )

        calls = runner.call_args_list
        self.assertEqual(2, len(calls))
        self.assertEqual(
            "controlled-abl-opcode-count-aligned-derivation-v1",
            calls[0].kwargs["manifest_format"],
        )
        self.assertEqual(
            "controlled-abl-opcode-count-aligned-holdout-v1",
            calls[1].kwargs["manifest_format"],
        )

    def test_controlled_driver_source_selects_min_size(self) -> None:
        self.assertIn("SAVE INTO VALUE(outputDirectory) NO-ERROR.", controlled_driver_source("normal"))
        self.assertIn(
            "SAVE INTO VALUE(outputDirectory) MIN-SIZE = TRUE NO-ERROR.",
            controlled_driver_source("min-size"),
        )

    def test_opcode_count_cli_selects_phase_and_mode(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            arguments = [
                "progress-decompiler",
                "--config",
                str(root / "config.json"),
                "--run-openedge-opcode-count-holdout",
                str(root / "holdout"),
                "--opcode-count-compile-mode",
                "min-size",
                "--openedge-executable",
                str(root / "progres.exe"),
                "--openedge-dlc",
                str(root),
                "--openedge-wrkdir",
                str(root),
                "--output",
                str(root / "report.json"),
            ]
            with (
                patch.object(sys, "argv", arguments),
                patch.object(cli, "run_opcode_count_holdout_experiments", return_value={"experiments": []}) as runner,
                patch.object(cli, "write_json_report"),
            ):
                self.assertEqual(0, cli.main())

        self.assertEqual("min-size", runner.call_args.kwargs["compile_mode"])

    def test_aligned_opcode_count_cli_selects_aligned_holdout(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            arguments = [
                "progress-decompiler",
                "--config",
                str(root / "config.json"),
                "--run-openedge-opcode-count-aligned-holdout",
                str(root / "holdout"),
                "--openedge-executable",
                str(root / "progres.exe"),
                "--openedge-dlc",
                str(root),
                "--openedge-wrkdir",
                str(root),
                "--output",
                str(root / "report.json"),
            ]
            with (
                patch.object(sys, "argv", arguments),
                patch.object(
                    cli,
                    "run_opcode_count_aligned_holdout_experiments",
                    return_value={"experiments": []},
                ) as runner,
                patch.object(cli, "write_json_report"),
            ):
                self.assertEqual(0, cli.main())

        self.assertEqual(Path(temporary_directory) / "holdout", runner.call_args.args[0])

    def test_count_path_matrix_cli_selects_controlled_runner(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            arguments = [
                "progress-decompiler",
                "--config",
                str(root / "config.json"),
                "--run-openedge-opcode-count-path-matrix",
                str(root / "matrix"),
                "--opcode-count-compile-mode",
                "min-size",
                "--openedge-executable",
                str(root / "progres.exe"),
                "--openedge-dlc",
                str(root),
                "--openedge-wrkdir",
                str(root),
                "--output",
                str(root / "report.json"),
            ]
            with (
                patch.object(sys, "argv", arguments),
                patch.object(
                    cli,
                    "run_opcode_count_path_matrix_experiments",
                    return_value={"manifest": {"cells": []}},
                ) as runner,
                patch.object(cli, "write_json_report"),
            ):
                self.assertEqual(0, cli.main())

        self.assertEqual(Path(temporary_directory) / "matrix", runner.call_args.args[0])
        self.assertEqual("min-size", runner.call_args.kwargs["compile_mode"])

    def test_count_path_matrix_validation_cli_selects_validator(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            arguments = [
                "progress-decompiler",
                "--config",
                str(root / "config.json"),
                "--validate-opcode-count-path-matrix",
                str(root / "matrix-report.json"),
                "--retained-artifacts-root",
                str(root / "matrix"),
                "--output",
                str(root / "validation.json"),
            ]
            with (
                patch.object(sys, "argv", arguments),
                patch.object(cli, "validate_opcode_count_path_matrix", return_value={"status": "pass"}) as validator,
                patch.object(cli, "write_json_report"),
            ):
                self.assertEqual(0, cli.main())

        self.assertEqual(Path(temporary_directory) / "matrix-report.json", validator.call_args.args[0])
        self.assertEqual(
            Path(temporary_directory) / "matrix",
            validator.call_args.kwargs["artifact_root"],
        )

    def test_default_corpus_blocks_cli_report_output_inside_references(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            left = root / "left.r"
            right = root / "right.r"
            left.write_bytes(b"left")
            right.write_bytes(b"right")
            arguments = [
                "progress-decompiler",
                "--diff-r-code",
                str(left),
                str(right),
                "--output",
                "referencias/blocked-report.json",
            ]
            with patch.object(sys, "argv", arguments):
                with self.assertRaisesRegex(ValueError, "output directory must not be inside referencias"):
                    cli.main()

        self.assertFalse((Path("referencias") / "blocked-report.json").exists())

    def test_instruction_holdout_records_bytes_without_claiming_semantics(self) -> None:
        observation = _observe_instruction_frames(
            b"HEAD\x01\x02TAIL",
            [
                {
                    "locator": {
                        "before_hex": "48454144",
                        "after_hex": "5441494c",
                        "gap_length_bytes": 2,
                    }
                }
            ],
        )

        self.assertEqual("inconclusive_semantics_not_declared", observation["outcome"])
        self.assertEqual([1], observation["locator_counts"])
        self.assertEqual(
            [{"offset": 4, "hex": "0102"}],
            observation["frame_observations"][0]["matches"],
        )

    def test_compiler_status_fields_are_parsed_independently(self) -> None:
        status = "ERROR=NO\nORACLE_ERROR=YES\n"

        self.assertEqual("NO", _status_value(status, "ERROR"))
        self.assertEqual("YES", _status_value(status, "ORACLE_ERROR"))
        self.assertIn("ação", _decode_process_output("ação".encode("cp850")))

    def test_retry_uses_fresh_attempt_directory_and_accepts_one_observation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config = OpenEdgeConfig(root / "progres.exe", root, root, timeout_seconds=10)
            calls: list[Path] = []

            def compiler(source, driver, config, workdir):
                calls.append(workdir)
                if len(calls) == 1:
                    return {"status": "runtime_failed", "return_code": 2, "source": source.name}
                output = workdir / "rcode"
                output.mkdir()
                r_code = output / "program.r"
                r_code.write_bytes(b"stable")
                return {"status": "compiled", "return_code": 0, "source": source.name, "r_code": r_code}

            result = _compile_with_retries(
                root / "program.p",
                root / "driver.p",
                config,
                root / "slot",
                compiler=compiler,
            )

        self.assertTrue(result["accepted"])
        self.assertEqual(2, result["attempt_count"])
        self.assertEqual(2, len(result["attempts"]))
        self.assertEqual("infrastructure", result["attempts"][0]["outcome"])
        self.assertEqual("accepted", result["attempts"][1]["outcome"])
        self.assertNotEqual(calls[0], calls[1])
        self.assertEqual(str(calls[1].resolve()), result["process_cwd"])

    def test_compiler_error_is_not_retried(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config = OpenEdgeConfig(root / "progres.exe", root, root, timeout_seconds=10)
            calls: list[Path] = []

            def compiler(source, driver, config, workdir):
                calls.append(workdir)
                return {
                    "status": "compiler_error",
                    "compiler_error_value": "YES",
                    "return_code": 0,
                    "source": source.name,
                }

            result = _compile_with_retries(
                root / "program.p",
                root / "driver.p",
                config,
                root / "slot",
                compiler=compiler,
            )

        self.assertFalse(result["accepted"])
        self.assertEqual(1, result["attempt_count"])
        self.assertEqual(["compiler_error"], [item["outcome"] for item in result["attempts"]])
        self.assertEqual(1, len(calls))

    def test_config_rejects_missing_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            with self.assertRaises(OpenEdgeConfigurationError):
                run_openedge_experiments(
                    root / "samples",
                    OpenEdgeConfig(root / "missing.exe", root, root),
                )

    def test_frame_profile_changes_when_toolchain_dependency_changes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            executable = root / "progres.exe"
            executable.write_bytes(b"compiler")
            dlc = root / "dlc"
            (dlc / "bin").mkdir(parents=True)
            (dlc / "bin" / "dependency.dll").write_bytes(b"v1")
            wrkdir = root / "wrkdir"
            wrkdir.mkdir()
            driver = root / "driver.p"
            driver.write_bytes(b"driver")
            config = OpenEdgeConfig(executable, dlc, wrkdir, version="test")
            manifest = {"format": "test", "cases": []}

            first = _profile(config, driver, manifest, compile_mode="normal")
            (dlc / "bin" / "dependency.dll").write_bytes(b"v2")
            second = _profile(config, driver, manifest, compile_mode="normal")

        self.assertNotEqual(
            first["toolchain"]["dlc_bin_content_sha256"],
            second["toolchain"]["dlc_bin_content_sha256"],
        )
        self.assertNotEqual(first["profile_fingerprint_sha256"], second["profile_fingerprint_sha256"])

    def test_fake_compiler_runs_pairs_twice_and_keeps_metadata_claim(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            fake = root / "fake.exe"
            fake.write_bytes(b"fake")
            config = OpenEdgeConfig(Path(sys.executable), root, root, timeout_seconds=10)
            config_file = root / "fake-config.json"
            config_file.write_text(json.dumps({"args": FAKE_COMPILER}), encoding="utf-8")

            original = __import__("progress_decompiler.openedge", fromlist=["_compile_one"])._compile_one
            def fake_compile(source, driver, config, workdir):
                output = workdir / "rcode"
                output.mkdir(exist_ok=True)
                r_code = output / f"{source.stem}.r"
                name = source.read_bytes().split(b"PROCEDURE ", 1)[1].split(b":", 1)[0]
                r_code.write_bytes(b"\x00PROC " + name + b" 1,,\x00")
                return {
                    "status": "compiled",
                    "return_code": 0,
                    "stdout": "",
                    "stderr": "",
                    "source": source.name,
                    "r_code": r_code,
                    "r_code_size": r_code.stat().st_size,
                    "r_code_sha256": __import__("hashlib").sha256(r_code.read_bytes()).hexdigest(),
                    "procedures": [name.decode("ascii")],
                }
            module = __import__("progress_decompiler.openedge", fromlist=["_compile_one"])
            module._compile_one = fake_compile
            try:
                report = run_openedge_experiments(
                    root / "samples",
                    config,
                    retain_artifacts=True,
                )
                retained = report["experiments"][0]["runs"]["baseline"][0]["artifacts"]["r_code"]["path"]
                retained_exists = (root / "samples" / Path(retained)).is_file()
            finally:
                module._compile_one = original

        self.assertEqual("metadata", report["result_class"])
        self.assertEqual(11, len(report["experiments"]))
        self.assertTrue(all(item["baseline_repeatability"]["deterministic"] for item in report["experiments"]))
        self.assertEqual("enabled", report["artifact_retention"]["status"])
        self.assertTrue(retained_exists)
        identity = report["experiments"][0]["runs"]["baseline"][0]["compile_identity"]
        self.assertTrue(Path(identity["source_path"]).is_absolute())
        self.assertEqual(str((root / "samples" / "baseline").resolve()), identity["propath"])
        self.assertTrue(Path(identity["process_cwd"]).name.startswith("attempt-"))
        self.assertEqual("normal", identity["compile_mode"])
        self.assertEqual(["-b", "-cpinternal", "IBM850", "-cpstream", "IBM850"], identity["flags"])

    def test_count_path_matrix_reuses_path_within_count_axis(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config = OpenEdgeConfig(Path(sys.executable), root, root, timeout_seconds=10)
            module = __import__("progress_decompiler.openedge", fromlist=["_compile_one"])
            original = module._compile_one

            def fake_compile(source, driver, config, workdir):
                output = workdir / "rcode"
                output.mkdir(exist_ok=True)
                r_code = output / f"{source.stem}.r"
                count = source.read_bytes().count(b"REPEAT:")
                data = b"\x00PROC CountRepeatAligned " + str(count).encode("ascii") + b",,\x00"
                r_code.write_bytes(data)
                return {
                    "status": "compiled",
                    "return_code": 0,
                    "source": source.name,
                    "r_code": r_code,
                }

            module._compile_one = fake_compile
            try:
                report = run_opcode_count_path_matrix_experiments(
                    root / "matrix",
                    config,
                    compile_mode="min-size",
                )
            finally:
                module._compile_one = original

        self.assertEqual("metadata", report["result_class"])
        self.assertEqual("min-size", report["openedge"]["compile_mode"])
        self.assertEqual(4, len(report["manifest"]["cells"]))
        self.assertEqual(8, report["execution"]["scheduled_slots"])
        self.assertEqual(8, report["execution"]["accepted_observations"])
        self.assertTrue(all(item["deterministic"] for item in report["repeatability"].values()))
        identities = {
            cell_id: [run["compile_identity"]["source_path"] for run in runs]
            for cell_id, runs in report["cells"].items()
        }
        self.assertEqual(identities["path-a/count-one"][0], identities["path-a/count-two"][0])
        self.assertEqual(identities["path-b/count-one"][0], identities["path-b/count-two"][0])
        self.assertNotEqual(identities["path-a/count-one"][0], identities["path-b/count-one"][0])
        self.assertEqual({"count", "path"}, {item["axis"] for item in report["comparisons"]})

    def test_count_path_matrix_validator_rejects_identity_tampering(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config = OpenEdgeConfig(Path(sys.executable), root, root, timeout_seconds=10)
            module = __import__("progress_decompiler.openedge", fromlist=["_compile_one"])
            original = module._compile_one

            def fake_compile(source, driver, config, workdir):
                output = workdir / "rcode"
                output.mkdir(exist_ok=True)
                r_code = output / f"{source.stem}.r"
                r_code.write_bytes(b"\x00PROC CountRepeatAligned 1,,\x00")
                return {"status": "compiled", "return_code": 0, "source": source.name, "r_code": r_code}

            module._compile_one = fake_compile
            try:
                matrix_root = root / "matrix"
                report = run_opcode_count_path_matrix_experiments(matrix_root, config)
            finally:
                module._compile_one = original

            report_path = root / "matrix-report.json"
            report_path.write_text(json.dumps(report), encoding="utf-8")
            valid = validate_opcode_count_path_matrix(report_path, artifact_root=matrix_root)
            baseline = json.loads(json.dumps(report))

            identity_tampered = json.loads(json.dumps(baseline))
            identity_tampered["cells"]["path-a/count-one"][0]["compile_identity"]["propath"] = "tampered"
            report_path.write_text(json.dumps(identity_tampered), encoding="utf-8")
            invalid_identity = validate_opcode_count_path_matrix(report_path, artifact_root=matrix_root)

            repeat_tampered = json.loads(json.dumps(baseline))
            repeat_tampered["cells"]["path-a/count-one"][1]["repeat"] = 1
            report_path.write_text(json.dumps(repeat_tampered), encoding="utf-8")
            invalid_repeats = validate_opcode_count_path_matrix(report_path, artifact_root=matrix_root)

            cell_metadata_tampered = json.loads(json.dumps(baseline))
            cell_metadata_tampered["cells"]["path-a/count-one"][0]["path_label"] = "path-b"
            report_path.write_text(json.dumps(cell_metadata_tampered), encoding="utf-8")
            invalid_cell_metadata = validate_opcode_count_path_matrix(
                report_path,
                artifact_root=matrix_root,
            )

            key_tampered = json.loads(json.dumps(baseline))
            key_tampered["cells"]["unexpected"] = []
            report_path.write_text(json.dumps(key_tampered), encoding="utf-8")
            invalid_keys = validate_opcode_count_path_matrix(report_path, artifact_root=matrix_root)

            artifact_tampered = json.loads(json.dumps(baseline))
            artifact_tampered["cells"]["path-a/count-one"][0]["artifacts"]["r_code"]["path"] = "../../escape.r"
            report_path.write_text(json.dumps(artifact_tampered), encoding="utf-8")
            invalid_path = validate_opcode_count_path_matrix(report_path, artifact_root=matrix_root)

            artifact = baseline["cells"]["path-a/count-one"][0]["artifacts"]["r_code"]
            artifact_path = matrix_root / "raw-artifacts" / Path(artifact["path"]).relative_to("raw-artifacts")
            artifact_path.write_bytes(b"tampered")
            report_path.write_text(json.dumps(baseline), encoding="utf-8")
            invalid_artifact = validate_opcode_count_path_matrix(report_path, artifact_root=matrix_root)

        self.assertEqual("pass", valid["status"])
        self.assertEqual("inconclusive", invalid_identity["status"])
        self.assertIn("propath-source-parent-mismatch", {item["reason"] for item in invalid_identity["errors"]})
        self.assertIn("matrix-repeat-identities-invalid", {item["reason"] for item in invalid_repeats["errors"]})
        self.assertIn(
            "matrix-run-cell-metadata-mismatch",
            {item["reason"] for item in invalid_cell_metadata["errors"]},
        )
        self.assertIn("matrix-cell-key-mismatch", {item["reason"] for item in invalid_keys["errors"]})
        self.assertIn("retained-r-code-path-invalid", {item["reason"] for item in invalid_path["errors"]})
        self.assertIn("retained-r-code-hash-mismatch", {item["reason"] for item in invalid_artifact["errors"]})

    def test_stability_runner_records_batches_without_opcode_claim(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            fake = root / "fake.exe"
            fake.write_bytes(b"fake")
            config = OpenEdgeConfig(Path(sys.executable), root, root, timeout_seconds=10)

            module = __import__("progress_decompiler.openedge", fromlist=["_compile_one"])
            original = module._compile_one

            def fake_compile(source, driver, config, workdir):
                output = workdir / "rcode"
                output.mkdir(exist_ok=True)
                r_code = output / "program.r"
                source_bytes = source.read_bytes()
                value = b"102" if b"102" in source_bytes else b"101"
                data = b"HEAD" + value + b"\x00PROC StabilityProbe 1,,\x00TAIL"
                r_code.write_bytes(data)
                return {
                    "status": "compiled",
                    "return_code": 0,
                    "stdout": "",
                    "stderr": "",
                    "source": source.name,
                    "r_code": r_code,
                    "r_code_size": len(data),
                    "r_code_sha256": __import__("hashlib").sha256(data).hexdigest(),
                    "procedures": ["StabilityProbe"],
                }

            module._compile_one = fake_compile
            try:
                report = run_stability_experiments(root / "samples", config, repeats=3, batches=1)
            finally:
                module._compile_one = original

        self.assertEqual("metadata", report["result_class"])
        self.assertEqual(12, len(report["runs"]))
        self.assertIn("no opcode", report["claim"])
        self.assertEqual("no-observations", report["cases"]["assign_b_513"]["status"])
        self.assertTrue(all(item["source"] == "program.p" for item in report["runs"]))
        self.assertTrue(all(item["role"] != "holdout" for item in report["case_deltas"]))

    def test_instruction_frame_runner_records_both_modes_without_claim(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config = OpenEdgeConfig(Path(sys.executable), root, root, timeout_seconds=10, version="test")
            module = __import__("progress_decompiler.openedge", fromlist=["_compile_one_with_oracles"])
            original = module._compile_one_with_oracles

            def fake_compile(source, driver, config, workdir):
                output = workdir / "rcode"
                output.mkdir(exist_ok=True)
                r_code = output / "program.r"
                data = self._segmented_r_code()
                r_code.write_bytes(data)
                oracles = workdir / "oracles"
                oracles.mkdir(exist_ok=True)
                (oracles / "program.listing").write_bytes(b"LISTING")
                return {
                    "status": "compiled",
                    "return_code": 0,
                    "source": source.name,
                    "r_code": r_code,
                    "r_code_size": len(data),
                    "r_code_sha256": __import__("hashlib").sha256(data).hexdigest(),
                    "oracle_files": {"listing": {"file": "program.listing"}},
                }

            module._compile_one_with_oracles = fake_compile
            try:
                report = run_assign_instruction_experiments(root / "samples", config)
                first_artifacts = report["runs"][0]["artifacts"]
                samples_root = root / "samples"
                self.assertEqual("retained", first_artifacts["status"])
                self.assertTrue(
                    (samples_root / first_artifacts["r_code"]["path"]).is_file(),
                    str(first_artifacts),
                )
                self.assertTrue(
                    (samples_root / first_artifacts["sidecars"]["listing"]["path"]).is_file(),
                    str(first_artifacts),
                )
            finally:
                module._compile_one_with_oracles = original

        self.assertEqual("metadata", report["result_class"])
        self.assertEqual(280, len(report["runs"]))
        self.assertEqual(280, report["scheduled_slots"])
        self.assertEqual(280, report["accepted_observations"])
        self.assertTrue(report["complete"])
        self.assertEqual({"normal", "min-size"}, set(report["profiles"]))
        self.assertEqual("min-size", report["profiles"]["min-size"]["compile_mode"])
        self.assertEqual("inconclusive", report["instruction_evidence"]["status"])
        self.assertTrue(all(item["status"] == "compiled" for item in report["runs"]))
        self.assertEqual("enabled", report["artifact_retention"]["status"])
        first_artifacts = report["runs"][0]["artifacts"]
        self.assertEqual("observed", first_artifacts["segment_evidence"]["status"])
        self.assertTrue(report["mode_reports"]["normal"]["segment_case_deltas"])

    def test_instruction_path_matrix_keeps_pair_source_path_and_validates_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config = OpenEdgeConfig(Path(sys.executable), root, root, timeout_seconds=10, version="test")
            module = __import__("progress_decompiler.openedge", fromlist=["_compile_one_with_oracles"])
            original = module._compile_one_with_oracles

            def fake_compile(source, driver, config, workdir):
                output = workdir / "rcode"
                output.mkdir(exist_ok=True)
                r_code = output / "program.r"
                data = self._segmented_r_code()
                r_code.write_bytes(data)
                oracles = workdir / "oracles"
                oracles.mkdir(exist_ok=True)
                oracle_files = {}
                for kind, filename in (
                    ("rcode_info", "rcode-info.txt"),
                    ("listing", "program.listing"),
                    ("xref", "program.xref"),
                    ("debug_list", "program.debug-list"),
                ):
                    (oracles / filename).write_bytes(kind.encode("ascii"))
                    oracle_files[kind] = {"file": filename}
                return {
                    "status": "compiled",
                    "return_code": 0,
                    "source": source.name,
                    "r_code": r_code,
                    "r_code_size": len(data),
                    "r_code_sha256": __import__("hashlib").sha256(data).hexdigest(),
                    "oracle_files": oracle_files,
                }

            module._compile_one_with_oracles = fake_compile
            try:
                report = run_assign_instruction_path_matrix_experiments(root / "samples", config)
            finally:
                module._compile_one_with_oracles = original

            (root / "samples" / "report.json").write_text(
                json.dumps(report),
                encoding="utf-8",
            )
            validation = validate_assign_instruction_path_matrix(
                root / "samples" / "report.json",
                artifact_root=root / "samples" / "raw-artifacts",
            )
            listing = report["runs"][0]["artifacts"]["sidecars"]["listing"]
            listing_path = root / "samples" / "raw-artifacts" / Path(listing["path"]).relative_to("raw-artifacts")
            listing_path.write_bytes(b"tampered")
            invalid_sidecar = validate_assign_instruction_path_matrix(
                root / "samples" / "report.json",
                artifact_root=root / "samples" / "raw-artifacts",
            )

        self.assertEqual("metadata", report["result_class"])
        self.assertEqual(160, len(report["runs"]))
        self.assertTrue(report["execution"]["complete"])
        self.assertTrue(
            all(
                item["status"] == "observed"
                and item["path_control"]["same_source_path"]
                and item["path_control"]["same_propath"]
                and item["path_control"]["distinct_process_cwd"]
                for mode in report["mode_reports"].values()
                for item in mode["comparisons"]
            )
        )
        self.assertEqual("pass", validation["status"], validation["errors"])
        self.assertEqual("inconclusive", invalid_sidecar["status"])
        self.assertIn("sidecar-hash-mismatch", {item["reason"] for item in invalid_sidecar["errors"]})

    def test_holdout_runner_uses_frozen_rule_without_fitting(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config = OpenEdgeConfig(Path(sys.executable), root, root, timeout_seconds=10, version="test")
            holdout = write_stability_holdout(root / "holdout")
            profile = {
                "openedge_version": "test",
                "executable_sha256": "a" * 64,
                "driver_sha256": "b" * 64,
                "flags": ["-b", "-cpinternal", "IBM850", "-cpstream", "IBM850"],
                "platform": "test",
                "profile_fingerprint_sha256": "",
            }
            profile["profile_fingerprint_sha256"] = profile_fingerprint(profile)
            rule = {
                "format": "progress-r-frozen-literal-hypothesis-v1",
                "rule_id": "test-rule",
                "freeze_state": "frozen-pre-holdout",
                "profile": profile,
                "locator": {"before_hex": "48454144", "after_hex": "5441494c", "gap_length_bytes": 2},
                "preregistered_holdout": {"case_id": "assign_b_513", "source_sha256": holdout["source_sha256"], "expected_hex": "0102"},
            }
            rule_path = root / "rule.json"
            rule_sha = write_rule(rule_path, rule)
            module = __import__("progress_decompiler.openedge", fromlist=["_compile_one"])
            original_compile, original_profile = module._compile_one, module._profile

            def fake_compile(source, driver, config, workdir):
                output = workdir / "rcode"
                output.mkdir(exist_ok=True)
                r_code = output / "program.r"
                r_code.write_bytes(b"HEAD\x01\x02TAIL")
                return {"status": "compiled", "return_code": 0, "source": source.name, "r_code": r_code}

            module._compile_one = fake_compile
            module._profile = lambda config, driver, manifest: profile
            try:
                report = run_literal_holdout(rule_path, rule_sha, root / "run", config)
            finally:
                module._compile_one, module._profile = original_compile, original_profile

        self.assertEqual("holdout_prediction_supported", report["summary"]["status"])
        self.assertEqual(10, report["summary"]["matched_observations"])
