from pathlib import Path
from threading import Event
from hashlib import sha256
import tempfile
import unittest
from unittest.mock import patch

import json

from progress_decompiler.inspection_service import InspectionService, validate_output_directory
from progress_decompiler.models import InspectionRequest
from progress_decompiler.openedge import OpenEdgeConfig

try:  # works under both `unittest discover -s tests` and `unittest tests.test_inspection_service`
    from assign_fixture import _fake_ranges, build as build_assign_family
except ImportError:  # pragma: no cover
    from tests.assign_fixture import _fake_ranges, build as build_assign_family


class InspectionServiceTests(unittest.TestCase):
    def test_output_probe_collision_preserves_preexisting_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            probe = root / ".progress-r-inspector-probe-fixed"
            probe.write_bytes(b"must survive")
            with patch("progress_decompiler.inspection_service.secrets.token_hex", return_value="fixed"):
                with self.assertRaisesRegex(OSError, "Falha ao testar gravação"):
                    validate_output_directory(root)
            self.assertEqual(b"must survive", probe.read_bytes())

    def test_unwritable_output_directory_fails_every_batch_item(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "input.r"
            source.write_bytes(b"R-code")
            events = []
            with patch("progress_decompiler.inspection_service.validate_output_directory", side_effect=PermissionError("Sem permissão para gravar em C:\\ — escolha outra pasta de saída")):
                collection, results = InspectionService().inspect_paths(
                    [source], output_directory=root / "unwritable", progress_callback=events.append
                )
            self.assertEqual(1, len(collection.files))
            self.assertEqual("failed", results[0].status)
            self.assertIn("C:\\", results[0].error or "")
            self.assertEqual("failed", events[-1].stage)

    def _fixture(self, root: Path) -> tuple[Path, Path, Path]:
        corpus = root / "corpus"
        corpus.mkdir()
        input_path = root / "sample.r"
        input_path.write_bytes(b"\x00PROC Sample 1,,\x00")
        return corpus, input_path, root / "out"

    def _config(self, root: Path) -> OpenEdgeConfig:
        executable = root / "fake_prowin.exe"
        executable.write_bytes(b"not a real compiler")
        dlc = root / "dlc"
        dlc.mkdir()
        wrkdir = root / "wrkdir"
        wrkdir.mkdir()
        return OpenEdgeConfig(executable=executable, dlc=dlc, wrkdir=wrkdir)

    @staticmethod
    def _fake_compiled(source: Path, driver: Path, config: OpenEdgeConfig, workdir: Path) -> dict:
        return {"status": "compiled", "return_code": 0, "stdout": "ok", "stderr": ""}

    @staticmethod
    def _fake_compiler_error(source: Path, driver: Path, config: OpenEdgeConfig, workdir: Path) -> dict:
        return {"status": "compiler_error", "return_code": 1, "stdout": "", "stderr": "boom"}

    def test_inspection_writes_metadata_report_and_cp850_source_output(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            corpus, input_path, output = self._fixture(Path(temporary_directory))
            result = InspectionService().inspect_one(
                InspectionRequest(input_path, corpus, output)
            )

            self.assertEqual("completed", result.status)
            self.assertEqual("metadata", result.result_class)
            self.assertIsNotNone(result.report_path)
            self.assertTrue(result.report_path.is_file())
            self.assertEqual(output.resolve() / "sample.p", result.source_path)
            source = (output / "sample.p").read_bytes().decode("cp850")
            self.assertIn("DOCUMENTARY RECONSTRUCTION", source)
        self.assertEqual("unknown", result.report["r_code_detection"]["family"])

    def test_opt_in_real_openedge_compilation_through_inspection_service(self) -> None:
        """Compile reconstructed source through the service used by the GUI worker."""
        import os

        dlc = Path(os.environ.get("PROGRESS_R_OPENEDGE_DLC", ""))
        if not os.environ.get("PROGRESS_R_OPENEDGE_DLC") or not dlc.is_dir():
            self.skipTest("PROGRESS_R_OPENEDGE_DLC is unset or not an existing directory")
        executable = dlc / "bin" / "_progres.exe"
        if not executable.is_file():
            self.skipTest(f"OpenEdge compiler not found: {executable}")
        try:
            from assign_fixture import EVIDENCE
        except ImportError:  # pragma: no cover
            from tests.assign_fixture import EVIDENCE
        candidates = sorted(EVIDENCE.glob("recon-holdout-*-v2/raw-artifacts/gate-n2-zero-one/original-*.r"))
        if not candidates:
            self.skipTest(f"no retained gate .r evidence under {EVIDENCE}")

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            wrkdir = root / "wrkdir"
            wrkdir.mkdir()
            result = InspectionService().inspect_one(
                InspectionRequest(
                    candidates[0],
                    output_directory=root / "out",
                    openedge_config=OpenEdgeConfig(
                        executable=executable, dlc=dlc, wrkdir=wrkdir
                    ),
                )
            )

            self.assertEqual("completed", result.status)
            reconstruction = result.report["reconstruction"]
            self.assertEqual("compilation-validated", reconstruction["result_class"])
            compilation = reconstruction["compilation"]
            self.assertEqual("compiled", compilation["status"])
            self.assertEqual(0, compilation["return_code"])
            self.assertTrue(compilation["compile_identity"]["compiler_sha256"])
            raw_source = result.source_path.read_bytes()
            self.assertEqual(raw_source, raw_source.decode("cp850").encode("cp850"))
            self.assertEqual(sha256(raw_source).hexdigest(), compilation["source_sha256"])

    def test_inspection_does_not_require_internal_corpus(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            _, input_path, output = self._fixture(Path(temporary_directory))
            result = InspectionService().inspect_one(
                InspectionRequest(input_path, output_directory=output, write_report=False)
            )
            self.assertEqual("completed", result.status)
            self.assertEqual("metadata", result.result_class)
            self.assertIsNone(result.report_path)
            self.assertEqual(output.resolve() / "sample.p", result.source_path)
            self.assertTrue(result.source_path.is_file())
            self.assertFalse((output / "sample.relatorio.json").exists())

        self.assertIsNone(result.report["corpus"])

    def test_inspect_one_writes_source_with_requested_line_ending(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            corpus, input_path, output = self._fixture(Path(temporary_directory))
            result = InspectionService().inspect_one(
                InspectionRequest(input_path, corpus, output, line_ending="lf")
            )

            self.assertEqual("completed", result.status)
            raw = (output / "sample.p").read_bytes()

        self.assertIn(b"\n", raw)
        self.assertNotIn(b"\r", raw)

    def test_inspect_one_declares_normalized_line_ending_and_output_encoding(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            corpus, input_path, output = self._fixture(Path(temporary_directory))
            result = InspectionService().inspect_one(
                InspectionRequest(input_path, corpus, output, line_ending="CRLF")
            )

            self.assertEqual("completed", result.status)
            raw = (output / "sample.p").read_bytes()

        self.assertEqual("crlf", result.report["reconstruction"]["line_ending"])
        self.assertEqual("cp850", result.report["reconstruction"]["output_encoding"])
        for index, byte in enumerate(raw):
            if byte == 0x0A:
                self.assertEqual(0x0D, raw[index - 1])

    def test_inspect_one_rejects_invalid_line_ending(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            corpus, input_path, output = self._fixture(Path(temporary_directory))
            result = InspectionService().inspect_one(
                InspectionRequest(input_path, corpus, output, line_ending="cr")
            )

        self.assertEqual("failed", result.status)
        self.assertIn("line_ending must be crlf or lf", result.error)

    def test_inspect_paths_propagates_line_ending_to_every_request(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            output = root / "out"
            input_path = root / "sample.r"
            input_path.write_bytes(b"\x00PROC Sample 1,,\x00")

            _, results = InspectionService().inspect_paths(
                [input_path], output_directory=output, line_ending="lf"
            )

            self.assertEqual(["completed"], [result.status for result in results])
            raw = (output / "sample.p").read_bytes()

        self.assertIn(b"\n", raw)
        self.assertNotIn(b"\r", raw)

    def test_without_openedge_config_report_has_no_compilation_key(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            corpus, input_path, output = self._fixture(Path(temporary_directory))
            result = InspectionService().inspect_one(
                InspectionRequest(input_path, corpus, output)
            )

            self.assertEqual("completed", result.status)
            self.assertNotIn("compilation", result.report["reconstruction"])
            self.assertEqual("partial-non-compilable", result.report["reconstruction"]["result_class"])
            report_on_disk = json.loads(result.report_path.read_text(encoding="utf-8"))
        self.assertNotIn("compilation", report_on_disk["reconstruction"])

    def test_inspect_one_promotes_to_compilation_validated_for_crlf_and_lf(self) -> None:
        for line_ending in ("crlf", "lf"):
            with self.subTest(line_ending=line_ending):
                with tempfile.TemporaryDirectory() as temporary_directory:
                    root = Path(temporary_directory)
                    corpus, input_path, output = self._fixture(root)
                    config = self._config(root)
                    input_path.write_bytes(build_assign_family("min-size", [(1, 3), (2, 4)]))
                    with patch("progress_decompiler.openedge._compile_one", self._fake_compiled), patch(
                        "progress_decompiler.assign_decoder.verified_segment_ranges", _fake_ranges
                    ), patch(
                        "progress_decompiler.assign_decoder.parse_segments_from_bytes", lambda data: data
                    ):
                        result = InspectionService().inspect_one(
                            InspectionRequest(
                                input_path,
                                corpus,
                                output,
                                line_ending=line_ending,
                                openedge_config=config,
                            )
                        )

                    self.assertEqual("completed", result.status)
                    reconstruction = result.report["reconstruction"]
                    self.assertEqual("compilation-validated", reconstruction["result_class"])
                    compilation = reconstruction["compilation"]
                    self.assertEqual("compiled", compilation["status"])
                    self.assertNotIn("reason", compilation)
                    written_bytes = result.source_path.read_bytes()
                    self.assertEqual(sha256(written_bytes).hexdigest(), compilation["source_sha256"])
                    self.assertNotIn("this specific file was not recompiled", written_bytes.decode("cp850"))
                    self.assertIn("reconstruction.compilation", written_bytes.decode("cp850"))
                    self.assertNotIn("this specific file was not recompiled", reconstruction["claim"])
                    self.assertIn("reconstruction.compilation", reconstruction["claim"])
                    report_on_disk = json.loads(result.report_path.read_text(encoding="utf-8"))
                self.assertEqual(
                    "compilation-validated", report_on_disk["reconstruction"]["result_class"]
                )

    def test_inspect_one_keeps_prior_result_class_on_compiler_error(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            corpus, input_path, output = self._fixture(root)
            config = self._config(root)
            with patch("progress_decompiler.openedge._compile_one", self._fake_compiler_error):
                result = InspectionService().inspect_one(
                    InspectionRequest(input_path, corpus, output, openedge_config=config)
                )

            self.assertEqual("completed", result.status)
            reconstruction = result.report["reconstruction"]
            self.assertEqual("partial-non-compilable", reconstruction["result_class"])
            self.assertIn("reason", reconstruction["compilation"])
            report_on_disk = json.loads(result.report_path.read_text(encoding="utf-8"))
        self.assertIn("reason", report_on_disk["reconstruction"]["compilation"])

    def test_write_source_false_with_config_skips_validation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            corpus, input_path, output = self._fixture(root)
            config = self._config(root)
            with patch(
                "progress_decompiler.inspection_service.validate_generated_source"
            ) as mock_validate:
                result = InspectionService().inspect_one(
                    InspectionRequest(
                        input_path, corpus, output, write_source=False, openedge_config=config
                    )
                )

            mock_validate.assert_not_called()
            self.assertIsNone(result.source_path)
            self.assertFalse((output / "sample.p").exists())
            self.assertNotIn("compilation", result.report["reconstruction"])

    def test_inspect_paths_propagates_openedge_config_to_every_request(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            output = root / "out"
            input_path = root / "sample.r"
            input_path.write_bytes(build_assign_family("min-size", [(1, 3), (2, 4)]))
            config = self._config(root)

            with patch("progress_decompiler.openedge._compile_one", self._fake_compiled), patch(
                "progress_decompiler.assign_decoder.verified_segment_ranges", _fake_ranges
            ), patch(
                "progress_decompiler.assign_decoder.parse_segments_from_bytes", lambda data: data
            ):
                _, results = InspectionService().inspect_paths(
                    [input_path], output_directory=output, openedge_config=config
                )

            self.assertEqual(["completed"], [result.status for result in results])
        self.assertEqual(
            "compilation-validated", results[0].report["reconstruction"]["result_class"]
        )

    def test_existing_report_fails_then_suffix_policy_preserves_both(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            corpus, input_path, output = self._fixture(Path(temporary_directory))
            service = InspectionService()
            request = InspectionRequest(input_path, corpus, output)
            first = service.inspect_one(request)
            conflict = service.inspect_one(request)
            suffixed = service.inspect_one(
                InspectionRequest(input_path, corpus, output, conflict_policy="suffix")
            )

        self.assertEqual("completed", first.status)
        self.assertEqual("failed", conflict.status)
        self.assertIn("report already exists", conflict.error)
        self.assertEqual("completed", suffixed.status)
        self.assertTrue(suffixed.report_path.name.endswith(".2.relatorio.json"))
        self.assertEqual(output.resolve() / "sample.2.p", suffixed.source_path)

    def test_source_conflict_blocks_report_creation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            corpus, input_path, output = self._fixture(Path(temporary_directory))
            output.mkdir()
            (output / "sample.p").write_bytes(b"existing")

            result = InspectionService().inspect_one(
                InspectionRequest(input_path, corpus, output)
            )

            self.assertEqual("failed", result.status)
            self.assertIn("source already exists", result.error)
            self.assertFalse((output / "sample.relatorio.json").exists())

    def test_batch_keeps_invalid_item_failure_local_and_emits_progress(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            corpus, input_path, _ = self._fixture(root)
            invalid = root / "invalid.txt"
            invalid.write_text("not r-code", encoding="utf-8")
            events = []

            results = InspectionService().inspect_many(
                [InspectionRequest(input_path, corpus, write_report=False), InspectionRequest(invalid, corpus)],
                progress_callback=events.append,
            )

        self.assertEqual(["completed", "failed"], [item.status for item in results])
        self.assertEqual(4, len(events))
        self.assertEqual("started", events[0].stage)
        self.assertEqual("completed", events[1].stage)
        self.assertEqual("failed", events[3].stage)

    def test_cancelled_batch_returns_cancelled_item(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            corpus, input_path, _ = self._fixture(Path(temporary_directory))
            cancel_event = Event()
            cancel_event.set()

            results = InspectionService().inspect_many(
                [InspectionRequest(input_path, corpus)],
                cancel_event=cancel_event,
            )

        self.assertEqual(["cancelled"], [item.status for item in results])

    def test_twenty_inputs_complete_without_modifying_originals(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            output = root / "out"
            paths = []
            before = {}
            for index in range(20):
                path = root / f"sample-{index:02}.r"
                path.write_bytes(f"\x00PROC Sample{index:02} 1,,\x00".encode("ascii"))
                paths.append(path)
                before[path] = sha256(path.read_bytes()).hexdigest()

            collection, results = InspectionService().inspect_paths(paths, output_directory=output)

            self.assertEqual(20, len(collection.files))
            self.assertEqual(["completed"] * 20, [result.status for result in results])
            self.assertEqual(20, len(list(output.glob("*.relatorio.json"))))
            self.assertEqual(before, {path: sha256(path.read_bytes()).hexdigest() for path in paths})

    def test_inspect_paths_mirrors_relative_subdirectories_from_scanned_root(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory) / "corpus_root"
            (root / "a").mkdir(parents=True)
            (root / "b" / "sub").mkdir(parents=True)
            first = root / "a" / "x.r"
            second = root / "b" / "sub" / "x.r"
            first.write_bytes(b"\x00PROC First 1,,\x00")
            second.write_bytes(b"\x00PROC Second 1,,\x00")
            output = Path(temporary_directory) / "out"

            collection, results = InspectionService().inspect_paths([root], output_directory=output)

            self.assertEqual(2, len(collection.files))
            self.assertEqual(["completed", "completed"], [result.status for result in results])
            self.assertTrue((output / "a" / "x.p").is_file())
            self.assertTrue((output / "a" / "x.relatorio.json").is_file())
            self.assertTrue((output / "b" / "sub" / "x.p").is_file())
            self.assertTrue((output / "b" / "sub" / "x.relatorio.json").is_file())
            self.assertEqual(first.read_bytes(), b"\x00PROC First 1,,\x00")
            self.assertEqual(second.read_bytes(), b"\x00PROC Second 1,,\x00")

    def test_inspect_paths_keeps_flat_layout_for_individually_passed_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "a").mkdir()
            input_path = root / "a" / "x.r"
            input_path.write_bytes(b"\x00PROC Sample 1,,\x00")
            output = root / "out"

            collection, results = InspectionService().inspect_paths([input_path], output_directory=output)

            self.assertEqual(["completed"], [result.status for result in results])
            self.assertTrue((output / "x.p").is_file())
            self.assertFalse((output / "a").exists())

    def test_inspect_paths_accepts_known_roots_for_individually_passed_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory) / "corpus_root"
            (root / "a").mkdir(parents=True)
            (root / "b" / "sub").mkdir(parents=True)
            first = root / "a" / "x.r"
            second = root / "b" / "sub" / "x.r"
            first.write_bytes(b"\x00PROC First 1,,\x00")
            second.write_bytes(b"\x00PROC Second 1,,\x00")
            output = Path(temporary_directory) / "out"

            collection, results = InspectionService().inspect_paths(
                [first, second],
                output_directory=output,
                roots=[root, root],
            )

            self.assertEqual(["completed", "completed"], [result.status for result in results])
            self.assertTrue((output / "a" / "x.p").is_file())
            self.assertTrue((output / "b" / "sub" / "x.p").is_file())

    def test_inspect_paths_roots_default_none_keeps_flat_layout(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "a").mkdir()
            input_path = root / "a" / "x.r"
            input_path.write_bytes(b"\x00PROC Sample 1,,\x00")
            output = root / "out"

            collection, results = InspectionService().inspect_paths(
                [input_path], output_directory=output, roots=[None]
            )

            self.assertEqual(["completed"], [result.status for result in results])
            self.assertTrue((output / "x.p").is_file())

    def test_inspect_paths_rejects_misaligned_roots(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            input_path = root / "x.r"
            input_path.write_bytes(b"\x00PROC Sample 1,,\x00")

            with self.assertRaises(ValueError):
                InspectionService().inspect_paths([input_path], roots=[])

    def test_inspect_one_p_content_differs_between_accepted_and_refused_assign_family(self) -> None:
        """ASSUMPTION: no versioned `.r` fixture of the ASSIGN-literal family exists, so this
        is synthetic R-code built from the frozen rules (`tests/assign_fixture.py`), same as
        `test_assign_decoder.py`. Same report path as every other input: no InspectionService
        branch exists for this family."""
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            corpus, refused_path, output = self._fixture(root)
            accepted_path = root / "family.r"
            with patch(
                "progress_decompiler.assign_decoder.parse_segments_from_bytes", lambda data: data
            ), patch("progress_decompiler.assign_decoder.verified_segment_ranges", _fake_ranges):
                accepted_path.write_bytes(build_assign_family("min-size", [(1, 3), (2, 4)]))
                accepted = InspectionService().inspect_one(
                    InspectionRequest(accepted_path, corpus, output / "accepted")
                )
            refused = InspectionService().inspect_one(
                InspectionRequest(refused_path, corpus, output / "refused")
            )

            accepted_source = accepted.source_path.read_bytes().decode("cp850")
            refused_source = refused.source_path.read_bytes().decode("cp850")

        self.assertEqual("completed", accepted.status)
        self.assertEqual("completed", refused.status)
        self.assertEqual("family-validated", accepted.report["reconstruction"]["result_class"])
        self.assertEqual("partial-non-compilable", refused.report["reconstruction"]["result_class"])
        self.assertNotEqual(accepted_source, refused_source)
        self.assertIn("FAMILY-VALIDATED", accepted_source)
        self.assertNotIn("FAMILY-VALIDATED", refused_source)
        self.assertIn("DOCUMENTARY RECONSTRUCTION", refused_source)

    def test_mirrored_subdirectory_conflict_respects_conflict_policy(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory) / "corpus_root"
            (root / "a").mkdir(parents=True)
            input_path = root / "a" / "x.r"
            input_path.write_bytes(b"\x00PROC First 1,,\x00")
            output = Path(temporary_directory) / "out"
            (output / "a").mkdir(parents=True)
            (output / "a" / "x.p").write_bytes(b"existing")

            _, fail_results = InspectionService().inspect_paths([root], output_directory=output)
            self.assertEqual(["failed"], [result.status for result in fail_results])
            self.assertIn("already exists", fail_results[0].error)

            _, suffix_results = InspectionService().inspect_paths(
                [root], output_directory=output, conflict_policy="suffix"
            )
            self.assertEqual(["completed"], [result.status for result in suffix_results])
            self.assertTrue((output / "a" / "x.2.p").is_file())
            self.assertTrue((output / "a" / "x.2.relatorio.json").is_file())

    def test_mirrored_subdirectory_still_respects_safe_output_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            corpus = Path(temporary_directory) / "corpus"
            (corpus / "a").mkdir(parents=True)
            input_path = corpus / "a" / "x.r"
            input_path.write_bytes(b"\x00PROC First 1,,\x00")

            _, results = InspectionService().inspect_paths(
                [corpus], corpus_directory=corpus, output_directory=corpus
            )

        self.assertEqual(["failed"], [result.status for result in results])
        self.assertIn("must not be inside referencias", results[0].error)
