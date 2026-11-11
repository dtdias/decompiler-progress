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
    from progress_decompiler.gui.input_model import InputListModel


@unittest.skipUnless(PYSIDE6_AVAILABLE, "PySide6 extra is not installed")
class InputModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])

    def test_model_deduplicates_and_updates_status(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "sample.r"
            path.write_bytes(b"r-code")
            model = InputListModel()

            self.assertEqual(1, model.add_paths([path, path]))
            self.assertEqual(1, model.rowCount())
            model.set_status(path, "concluído")
            model.set_inspection_result(path, version="12.2", codepage="cp850", result="metadata")

            self.assertEqual(
                ("Arquivo", "Tamanho", "Versão", "Codepage", "Etapa", "Resultado"),
                model.HEADERS,
            )
            self.assertEqual("12.2", model.data(model.index(0, 2)))
            self.assertEqual("cp850", model.data(model.index(0, 3)))
            self.assertEqual("concluído", model.data(model.index(0, 4)))
            self.assertEqual("metadata", model.data(model.index(0, 5)))
            self.assertEqual(path.resolve(), model.paths()[0])
