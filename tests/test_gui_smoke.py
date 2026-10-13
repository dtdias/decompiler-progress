import os
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication

    PYSIDE6_AVAILABLE = True
except ImportError:
    PYSIDE6_AVAILABLE = False

if PYSIDE6_AVAILABLE:
    from progress_decompiler.config import AppConfig, ConfigLoadResult
    from progress_decompiler.gui.main_window import MainWindow
    from progress_decompiler.gui.settings_dialog import SettingsDialog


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
            self.assertEqual(4, window.details.count())
            self.assertEqual("C:\\", window.output_edit.text())
            self.assertFalse(hasattr(window, "corpus_edit"))
            self.assertEqual("Configurações...", window.settings_button.text())

            dialog = SettingsDialog(window._settings, window)
            self.assertEqual(window._settings.references_directory, Path(dialog.references_edit.text()))
            dialog.references_edit.setText(str(Path(temporary_directory) / "custom-references"))
            dialog._accept()
            self.assertEqual(
                Path(temporary_directory) / "custom-references",
                dialog.settings().references_directory,
            )
            dialog.close()
            window.close()
            self.assertTrue(config_path.is_file())
