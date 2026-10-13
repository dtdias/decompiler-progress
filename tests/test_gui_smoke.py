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
    from progress_decompiler.gui.main_window import MainWindow


@unittest.skipUnless(PYSIDE6_AVAILABLE, "PySide6 extra is not installed")
class GuiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])

    def test_window_accepts_r_code_and_exposes_metadata_only_actions(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "sample.r"
            path.write_bytes(b"r-code")
            window = MainWindow()
            window._add_candidates([path])

            self.assertEqual(1, window._model.rowCount())
            self.assertEqual("Analisar (metadata)", window.analyze_button.text())
            self.assertEqual(4, window.details.count())
            window.close()
