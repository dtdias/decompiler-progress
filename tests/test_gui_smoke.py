import os
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication

    PYSIDE6_AVAILABLE = True
except ImportError:
    PYSIDE6_AVAILABLE = False

if PYSIDE6_AVAILABLE:
    from progress_decompiler.config import AppConfig, ConfigLoadResult
    from progress_decompiler.gui.main_window import MainWindow
    from progress_decompiler.models import InspectionResult


@unittest.skipUnless(PYSIDE6_AVAILABLE, "PySide6 extra is not installed")
class GuiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])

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
            self.assertEqual("unknown", window.openedge_version_edit.text())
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

    def test_window_persists_runtime_configuration(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config_path = root / "config.json"
            config = ConfigLoadResult(AppConfig.defaults(root / "install"), config_path)
            window = MainWindow(config)
            window.profile_edit.setText("openedge-12.2")
            window.openedge_executable_edit.setText(str(root / "dlc" / "bin" / "_progres.exe"))
            window.openedge_version_edit.setText("12.2")
            window.openedge_dlc_edit.setText(str(root / "dlc"))
            window.openedge_wrkdir_edit.setText(str(root / "work"))
            window.line_ending_combo.setCurrentIndex(window.line_ending_combo.findData("lf"))

            self.assertTrue(window._save_settings())
            saved = AppConfig.from_dict(json.loads(config_path.read_text(encoding="utf-8")))

            self.assertEqual("openedge-12.2", saved.rcode_profile)
            self.assertEqual(root / "dlc" / "bin" / "_progres.exe", saved.openedge_executable)
            self.assertEqual("12.2", saved.openedge_version)
            self.assertEqual(root / "dlc", saved.openedge_dlc)
            self.assertEqual(root / "work", saved.openedge_wrkdir)
            self.assertEqual("lf", saved.line_ending)
            reopened = MainWindow(ConfigLoadResult(saved, config_path))
            self.assertEqual(str(root / "dlc"), reopened.openedge_dlc_edit.text())
            self.assertEqual(str(root / "work"), reopened.openedge_wrkdir_edit.text())
            self.assertEqual("lf", reopened.line_ending_combo.currentData())
            reopened.close()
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
