import os
from pathlib import Path
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QCoreApplication

    PYSIDE6_AVAILABLE = True
except ImportError:
    PYSIDE6_AVAILABLE = False

if PYSIDE6_AVAILABLE:
    from progress_decompiler.gui.workers import InspectionWorker


@unittest.skipUnless(PYSIDE6_AVAILABLE, "PySide6 extra is not installed")
class WorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QCoreApplication.instance() or QCoreApplication([])

    def test_worker_emits_progress_and_independent_completion(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            input_path = root / "sample.r"
            input_path.write_bytes(b"\x00PROC Sample 1,,\x00")
            corpus = root / "corpus"
            corpus.mkdir()
            output = root / "out"
            worker = InspectionWorker((input_path,), corpus, output, True, "fail")
            progress = []
            completed = []
            worker.progress.connect(progress.append)
            worker.completed.connect(lambda collection, results: completed.append((collection, results)))

            worker.run()

        self.assertTrue(progress)
        self.assertEqual(1, len(completed))
        self.assertEqual("completed", completed[0][1][0].status)
