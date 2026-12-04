import os
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication
    from PySide6.QtTest import QTest
    from PySide6.QtCore import QTimer

    PYSIDE6_AVAILABLE = True
except ImportError:
    PYSIDE6_AVAILABLE = False

if PYSIDE6_AVAILABLE:
    from progress_decompiler.config import AppConfig, ConfigLoadResult
    from progress_decompiler.gui.main_window import MainWindow, _inspect_openedge_dlc
    from progress_decompiler.models import InputCollection, InspectionResult


@unittest.skipUnless(PYSIDE6_AVAILABLE, "PySide6 extra is not installed")
class GuiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])

    def _wait_for(self, predicate, timeout_ms: int = 1500) -> None:
        for _ in range(timeout_ms // 20):
            QApplication.processEvents()
            if predicate():
                return
            QTest.qWait(20)
        QApplication.processEvents()
        self.assertTrue(predicate(), "timed out waiting for GUI worker result")

    def test_window_accepts_r_code_and_exposes_metadata_only_actions(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "sample.r"
            path.write_bytes(b"r-code")
            config_path = Path(temporary_directory) / "config.json"
            config = ConfigLoadResult(
                AppConfig.defaults(Path(temporary_directory) / "install"),
                config_path,
            )
            window = MainWindow(config)
            window._add_candidates([path])

            self.assertEqual(1, window._model.rowCount())
            self.assertEqual("Analisar (metadata)", window.analyze_button.text())
            self.assertEqual(6, window._model.columnCount())
            self.assertEqual(7, window.details.count())
            expected_tabs = [
                "Metadados",
                "Hexdump",
                "Símbolos",
                "Código .p",
                "Evidências",
                "Diferenças",
                "Erros",
            ]
            self.assertEqual(expected_tabs, [window.details.tabText(i) for i in range(window.details.count())])
            self.assertEqual("C:\\", window.output_edit.text())
            self.assertEqual("unknown", window.profile_edit.text())
            self.assertEqual("", window.openedge_executable_edit.text())
            self.assertEqual("não detectada", window.openedge_version_edit.text())
            self.assertFalse(hasattr(window, "corpus_edit"))
            self.assertEqual("Ajuda", window.help_button.text())

            # Test details view before analysis
            window.input_table.selectRow(0)
            self.assertIn("Pendente de análise", window.metadata_view.toPlainText())

            # Test code tab honest disclaimer
            code_text = window._format_code_tab(path, None)
            self.assertIn("/* Selecione e analise um arquivo .r", code_text)

            # Test diff tab single file without result
            diff_text = window._format_diff_tab([path], {})
            self.assertIn("Selecione e analise um arquivo", diff_text)

            window.close()
            self.assertTrue(config_path.is_file())

    def test_configuration_browse_buttons_call_file_dialogs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config = ConfigLoadResult(AppConfig.defaults(root / "install"), root / "config.json")
            window = MainWindow(config)
            with patch("progress_decompiler.gui.main_window.QFileDialog.getExistingDirectory", return_value=str(root)) as folder, patch("progress_decompiler.gui.main_window.QFileDialog.getOpenFileName", return_value=(str(root / "progress.exe"), "")) as file:
                window.output_browse_button.click()
                window.dlc_browse_button.click()
                window.wrkdir_browse_button.click()
                window.executable_browse_button.click()
            self.assertEqual(3, folder.call_count)
            self.assertEqual(1, file.call_count)
            self.assertIn("*.exe", file.call_args.args[3])
            window.close()

    def test_output_permission_failure_is_visible_in_gui(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "sample.r"
            source.write_bytes(b"fake")
            window = MainWindow(ConfigLoadResult(AppConfig.defaults(root / "install"), root / "config.json"))
            window._add_candidates([source])
            message = "Sem permissão para gravar em C:\\ — escolha outra pasta de saída"
            result = InspectionResult(source, "failed", error=message)
            window._on_completed(InputCollection((source,), (), 0, (None,)), [result])
            window.input_table.selectRow(0)
            self.assertEqual("falhou", window._model.row(0).stage)
            self.assertIn(message, window.errors_view.toPlainText())
            window.close()

    def test_window_persists_runtime_configuration(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config_path = root / "config.json"
            dlc = root / "dlc"
            (dlc / "bin").mkdir(parents=True)
            (dlc / "version").write_text("OpenEdge Release 12.2.15 as of test\n", encoding="utf-8")
            (dlc / "bin" / "_progres.exe").write_bytes(b"fake")
            config = ConfigLoadResult(AppConfig.defaults(root / "install"), config_path)
            window = MainWindow(config)
            window.profile_edit.setText("openedge-12.2")
            window.openedge_dlc_edit.setText(str(dlc))
            self._wait_for(lambda: window.openedge_version_edit.text() == "12.2.15", 1500)
            window.openedge_wrkdir_edit.setText(str(root / "work"))
            window.line_ending_combo.setCurrentIndex(window.line_ending_combo.findData("lf"))

            self.assertTrue(window._save_settings())
            saved = AppConfig.from_dict(json.loads(config_path.read_text(encoding="utf-8")))

            self.assertEqual("openedge-12.2", saved.rcode_profile)
            self.assertEqual(root / "dlc" / "bin" / "_progres.exe", saved.openedge_executable)
            self.assertEqual("12.2.15", saved.openedge_version)
            self.assertEqual(root / "dlc", saved.openedge_dlc)
            self.assertEqual(root / "work", saved.openedge_wrkdir)
            self.assertEqual("lf", saved.line_ending)
            reopened = MainWindow(ConfigLoadResult(saved, config_path))
            self.assertEqual(str(root / "dlc"), reopened.openedge_dlc_edit.text())
            self.assertEqual(str(root / "work"), reopened.openedge_wrkdir_edit.text())
            self.assertEqual("lf", reopened.line_ending_combo.currentData())
            reopened.close()
            window.close()

    def test_version_parser_accepts_known_release_prefixes_only(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            cases = (
                ("OpenEdge Release 11.6.4 as of date 2024.01", "11.6.4"),
                ("Progress OpenEdge Release 11.7.10 as of 2021", "11.7.10"),
                ("Release 99.88.77; OpenEdge Release 12.2.15", "não detectada"),
                ("12.2.15 OpenEdge Release 20.0", "não detectada"),
                ("", "não detectada"),
            )
            for index, (contents, expected) in enumerate(cases):
                dlc = root / str(index)
                dlc.mkdir()
                (dlc / "version").write_text(contents, encoding="utf-8")
                self.assertEqual(expected, _inspect_openedge_dlc(str(dlc))[0])
            self.assertEqual(("não detectada", None), _inspect_openedge_dlc(""))
            self.assertEqual(("não detectada", None), _inspect_openedge_dlc(str(root / "absent")))

    def test_version_read_is_bounded_and_read_failure_is_not_detected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            dlc = Path(temporary_directory)
            (dlc / "version").write_bytes(b"OpenEdge Release 12.2.15\n" + b"x" * 100_000)
            stream = MagicMock()
            stream.__enter__.return_value = stream
            stream.__exit__.return_value = False
            stream.read.return_value = b"OpenEdge Release 12.2.15\n" + b"x" * 100_000
            with patch.object(Path, "open", return_value=stream):
                self.assertEqual("12.2.15", _inspect_openedge_dlc(str(dlc))[0])
                stream.read.assert_called_once_with(4096)
            with patch.object(Path, "open", side_effect=PermissionError("denied")):
                self.assertEqual("não detectada", _inspect_openedge_dlc(str(dlc))[0])

    def test_slow_dlc_lookup_does_not_block_ui_timer(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            window = MainWindow(ConfigLoadResult(AppConfig.defaults(root / "install"), root / "config.json"))
            def slow_lookup(_path: str) -> tuple[str, str | None]:
                time.sleep(0.45)
                return "12.2.15", None
            with patch("progress_decompiler.gui.main_window._inspect_openedge_dlc", side_effect=slow_lookup):
                timer_fired = []
                window.openedge_dlc_edit.setText(str(root))
                self.assertFalse(window.analyze_button.isEnabled())
                window._start_analysis()
                self.assertIsNone(window._thread)
                QTimer.singleShot(320, lambda: timer_fired.append(True))
                # The lookup sleeps 0.45 s from ~0.30 s (debounce). Wait 420 ms, not 330 ms: Windows timer
                # ticks (~16 ms) on loaded runners delivered the 320 ms timer after 330 ms (CI run 46869580593).
                QTest.qWait(420)
                QApplication.processEvents()
                self.assertTrue(timer_fired, "UI timer event did not run during background lookup")
                started = time.monotonic()
                QTest.qWait(40)
                elapsed = time.monotonic() - started
                self.assertLess(elapsed, 0.15)
                self._wait_for(lambda: window.openedge_version_edit.text() == "12.2.15", 1000)
                self.assertTrue(window.analyze_button.isEnabled())
            window.close()

    def test_stale_output_probe_result_is_discarded(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            window = MainWindow(ConfigLoadResult(AppConfig.defaults(root / "install"), root / "config.json"))
            window.output_edit.setText(str(root / "new-output"))
            window.status_label.setText("Estado atual")
            worker = object()
            window._config_jobs["stale"] = ("output", str(root / "old-output"), 0, worker)
            window._on_background_task_finished("stale", None, PermissionError("old path denied"))
            self.assertEqual("Estado atual", window.status_label.text())
            self.assertNotIn("old path denied", window.log_view.toPlainText())
            window.close()

    def test_dlc_old_a_to_b_to_a_result_does_not_clear_pending_detection(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            window = MainWindow(ConfigLoadResult(AppConfig.defaults(root / "install"), root / "config.json"))
            window.openedge_executable_edit.clear()
            with patch.object(window._config_pool, "start"):
                for name in ("A", "B", "A"):
                    window.openedge_dlc_edit.setText(str(root / name))
                    window._dlc_timer.stop()
                    window._start_dlc_detection()
            jobs = [(token, task) for token, task in window._config_jobs.items() if task[0] == "dlc"]
            old_token, (old_kind, old_value, _old_generation, old_worker) = jobs[0]
            current_token, (_kind, _value, _generation, _worker) = jobs[2]
            window._on_background_task_finished(old_token, ("old-A", str(root / "old-a.exe")), None)
            self.assertTrue(window._dlc_detection_pending)
            self.assertFalse(window.analyze_button.isEnabled())
            self.assertNotEqual("old-A", window.openedge_version_edit.text())
            window._on_background_task_finished(current_token, ("current-A", str(root / "a.exe")), None)
            self.assertFalse(window._dlc_detection_pending)
            self.assertTrue(window.analyze_button.isEnabled())
            self.assertEqual("current-A", window.openedge_version_edit.text())
            self.assertEqual("dlc", old_kind)
            self.assertEqual(str(root / "A"), old_value)
            window.close()

    def test_dlc_old_b_result_after_current_a_does_not_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            window = MainWindow(ConfigLoadResult(AppConfig.defaults(root / "install"), root / "config.json"))
            with patch.object(window._config_pool, "start"):
                for name in ("B", "A"):
                    window.openedge_dlc_edit.setText(str(root / name))
                    window._dlc_timer.stop()
                    window._start_dlc_detection()
            jobs = [(token, task) for token, task in window._config_jobs.items() if task[0] == "dlc"]
            old_token = jobs[0][0]
            current_token = jobs[1][0]
            window._on_background_task_finished(current_token, ("current-A", str(root / "a.exe")), None)
            window._on_background_task_finished(old_token, ("old-B", str(root / "b.exe")), None)
            self.assertEqual("current-A", window.openedge_version_edit.text())
            self.assertFalse(window._dlc_detection_pending)
            window.close()

    def test_undetected_version_persists_technical_unknown(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config_path = root / "config.json"
            window = MainWindow(ConfigLoadResult(AppConfig.defaults(root / "install"), config_path))
            window.openedge_version_edit.setText("não detectada")
            self.assertTrue(window._save_settings())
            saved = AppConfig.from_dict(json.loads(config_path.read_text(encoding="utf-8")))
            self.assertEqual("unknown", saved.openedge_version)
            window.close()

    def test_slow_output_probe_does_not_block_window_creation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            fired = []
            def slow_probe(_directory: Path) -> None:
                time.sleep(0.4)
                raise PermissionError("denied")
            started = time.monotonic()
            with patch("progress_decompiler.gui.main_window.validate_output_directory", side_effect=slow_probe):
                window = MainWindow(ConfigLoadResult(AppConfig.defaults(root / "install"), root / "config.json"))
                creation_time = time.monotonic() - started
                QTimer.singleShot(30, lambda: fired.append(True))
                QTest.qWait(60)
                QApplication.processEvents()
                self.assertLess(creation_time, 0.15)
                self.assertTrue(fired)
                self._wait_for(lambda: "denied" in window.status_label.text(), 1000)
            window.close()

    def test_worker_receives_complete_config_only(self) -> None:
        for complete in (False, True):
            with self.subTest(complete=complete), tempfile.TemporaryDirectory() as temporary_directory:
                root = Path(temporary_directory)
                source = root / "sample.r"
                source.write_bytes(b"r-code")
                window = MainWindow(ConfigLoadResult(AppConfig.defaults(root / "install"), root / "config.json"))
                window.output_edit.setText(str(root / "out"))
                window.openedge_executable_edit.setText(str(root / "compiler"))
                window.openedge_dlc_edit.setText(str(root / "dlc"))
                if complete:
                    window.openedge_wrkdir_edit.setText(str(root / "work"))
                window.line_ending_combo.setCurrentIndex(window.line_ending_combo.findData("lf"))
                window._add_candidates([source])
                self._wait_for(lambda: not window._dlc_detection_pending, 1500)
                with patch("progress_decompiler.gui.main_window.InspectionWorker") as worker, patch(
                    "progress_decompiler.gui.main_window.QThread"
                ):
                    window._start_analysis()
                    args, kwargs = worker.call_args
                    self.assertEqual("lf", args[5])
                    config = kwargs["openedge_config"]
                    if complete:
                        self.assertEqual(root / "compiler", config.executable)
                        self.assertEqual(root / "dlc", config.dlc)
                        self.assertEqual(root / "work", config.wrkdir)
                    else:
                        self.assertIsNone(config)
                window._thread = None
                window._worker = None
                window.close()

    def test_analysis_stops_if_settings_cannot_be_saved(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "sample.r"
            source.write_bytes(b"r-code")
            window = MainWindow(ConfigLoadResult(AppConfig.defaults(root / "install"), root / "config.json"))
            window._add_candidates([source])
            with patch.object(window, "_save_settings", return_value=False), patch(
                "progress_decompiler.gui.main_window.InspectionWorker"
            ) as worker:
                window._start_analysis()
                worker.assert_not_called()
            window.close()

    def test_two_files_binary_differential(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path_a = Path(temporary_directory) / "file_a.r"
            path_b = Path(temporary_directory) / "file_b.r"
            path_a.write_bytes(b"hello world progress binary a")
            path_b.write_bytes(b"hello earth progress binary b")

            config_path = Path(temporary_directory) / "config.json"
            config = ConfigLoadResult(
                AppConfig.defaults(Path(temporary_directory) / "install"),
                config_path,
            )
            window = MainWindow(config)
            window._add_candidates([path_a, path_b])
            self.assertEqual(2, window._model.rowCount())

            diff_output = window._format_diff_tab([path_a, path_b], {})
            self.assertIn("COMPARAÇÃO DIFERENCIAL DE BYTES", diff_output)
            self.assertIn("file_a.r", diff_output)
            self.assertIn("file_b.r", diff_output)
            self.assertIn("Hunk 1", diff_output)
            window.close()

    def test_inspected_file_populates_code_evidence_and_diff_tabs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            r_path = Path(temporary_directory) / "matador.r"
            r_path.write_bytes(b"\x00PROC TestProcedure \x00")

            config_path = Path(temporary_directory) / "config.json"
            config = ConfigLoadResult(
                AppConfig.defaults(Path(temporary_directory) / "install"),
                config_path,
            )
            window = MainWindow(config)
            window._add_candidates([r_path])

            mock_report = {
                "result_class": "metadata",
                "r_code_metadata": {
                    "size": 25,
                    "sha256": "abc123",
                    "hex_preview": {
                        "text": "00000000  09 d3 ce 56  |...V|",
                        "truncated": False,
                    },
                },
                "procedures": [
                    {
                        "name": "TestProcedure",
                        "offset": 5,
                        "rule": "nul_proc_marker_v1",
                        "confidence": "structural",
                    }
                ],
                "segments": {
                    "procedure_marker_count": 1,
                    "diagnostics": ["fixed_segment_header_v1 rejected: range outside file"],
                },
            }
            mock_result = InspectionResult(
                input_path=r_path,
                status="completed",
                result_class="metadata",
                report=mock_report,
                report_path=Path(temporary_directory) / "matador.relatorio.json",
            )
            window._results[r_path.resolve()] = mock_result
            window.input_table.selectRow(0)

            # Code tab verifies honest disclaimer and procedure signature
            code_text = window.code_view.toPlainText()
            self.assertIn("NÃO RECONSTRUÍDO (Metadata Only)", code_text)
            self.assertIn("PROCEDURE TestProcedure:", code_text)
            self.assertIn("Offset: 5", code_text)
            self.assertIn("nul_proc_marker_v1", code_text)

            self.assertIn("09 d3 ce 56", window.hexdump_view.toPlainText())

            # Evidence tab exposes only inspected-file facts.
            evidence_text = window.evidence_view.toPlainText()
            self.assertIn("EVIDÊNCIAS E LIMITAÇÕES", evidence_text)
            self.assertIn("corpus interno", evidence_text)
            self.assertIn("fixed_segment_header_v1 rejected", evidence_text)

            # Diff tab never compares against an internal source oracle.
            diff_text = window.diff_view.toPlainText()
            self.assertIn("Selecione dois arquivos .r", diff_text)

            window.close()

    def test_export_writes_companion_text_file_and_points_the_exported_report_at_it(self) -> None:
        report = {
            "r_code": "exp.r",
            "r_code_metadata": {
                "sha256": "1" * 64,
                "size": 1,
                "text_evidence": [
                    {"value": "Nome do cliente", "offset": 10, "end_offset": 25, "encoding": "ascii",
                     "confidence": "observed", "raw_hex": "4e6f6d6520646f20636c69656e7465"},
                ],
            },
            "procedures": [],
            "functions": {"items": []},
            "procedure_reconstruction": {"items": []},
            "reconstruction": {"line_ending": "crlf", "text_evidence_count": 1, "warnings": []},
        }
        from PySide6.QtWidgets import QFileDialog

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_path = root / "exp.r"
            r_path.write_bytes(b"r-code")
            window = MainWindow(ConfigLoadResult(AppConfig.defaults(root / "install"), root / "config.json"))
            result = InspectionResult(input_path=r_path, status="completed", result_class="metadata", report=report)
            target = root / "exported" / "relatorio.json"
            target.parent.mkdir()
            window._selected_result = lambda: result
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(target), "JSON (*.json)")):
                window._export_report()
            window.close()
            exported = json.loads(target.read_text(encoding="utf-8"))
            companion = target.with_name("relatorio.textos.txt")
            companion_bytes = companion.read_bytes()

        self.assertIn(b"Nome do cliente", companion_bytes)
        self.assertEqual("relatorio.textos.txt", exported["reconstruction"]["text_candidates_path"])
        self.assertEqual(1, exported["reconstruction"]["text_candidates_count"])

    def test_code_tab_shows_reconstructed_p_without_validation_notice(self) -> None:
        from progress_decompiler.reconstruction import build_documentary_reconstruction

        handle_item = {
            "name": "p_handle", "status": "decoded", "block_offset": 100,
            "abl": "PROCEDURE p_handle:\n  DEFINE INPUT PARAMETER p AS HANDLE NO-UNDO.\n  RETURN.\nEND PROCEDURE.",
            "type_provenance": [{"code": 10, "rendered": "HANDLE", "alternatives": ["WIDGET-HANDLE"],
                                 "status": "equivalent", "note": "x"}],
        }
        report = {
            "r_code": "hctrl.r",
            "r_code_metadata": {"sha256": "0" * 64, "size": 1, "text_evidence": []},
            "procedures": [],
            "functions": {"items": []},
            "procedure_reconstruction": {"rule_id": "function-decoder-v11", "rule_sha256": "ab", "items": [handle_item]},
        }
        documentary = build_documentary_reconstruction(report)
        self.assertIn("TYPE provenance", documentary.source)
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            r_path = root / "hctrl.r"
            r_path.write_bytes(b"r-code")
            window = MainWindow(ConfigLoadResult(AppConfig.defaults(root / "install"), root / "config.json"))
            result = InspectionResult(
                input_path=r_path,
                status="completed",
                result_class="partial-non-compilable",
                report={**report, "reconstructed_abl": documentary.source},
                report_path=root / "hctrl.relatorio.json",
            )
            code_text = window._format_code_tab(r_path, result)
            self.assertIn("PROCEDURE p_handle:", code_text)
            self.assertIn("TYPE provenance", code_text)
            self.assertNotIn("BEHAVIOUR", code_text)
            self.assertNotIn("validacao apenas de compilacao", code_text)
            window.close()
