import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QCoreApplication

    PYSIDE6_AVAILABLE = True
except ImportError:
    PYSIDE6_AVAILABLE = False

if PYSIDE6_AVAILABLE:
    from progress_decompiler.gui.workers import InspectionWorker
    from progress_decompiler.openedge import OpenEdgeConfig
    try:
        from assign_fixture import _fake_ranges, build as build_assign_family
    except ImportError:
        from tests.assign_fixture import _fake_ranges, build as build_assign_family


@unittest.skipUnless(PYSIDE6_AVAILABLE, "PySide6 extra is not installed")
class WorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QCoreApplication.instance() or QCoreApplication([])

    def test_worker_optional_compilation_and_lf(self) -> None:
        for enabled in (False, True):
            with self.subTest(enabled=enabled), tempfile.TemporaryDirectory() as temporary_directory:
                root = Path(temporary_directory)
                source = root / "sample.r"
                source.write_bytes(build_assign_family("min-size", [(1, 3), (2, 4)]))
                executable = root / "fake.exe"
                executable.write_bytes(b"fake compiler")
                dlc, wrkdir = root / "dlc", root / "work"
                dlc.mkdir()
                wrkdir.mkdir()
                config = OpenEdgeConfig(executable=executable, dlc=dlc, wrkdir=wrkdir) if enabled else None
                worker = InspectionWorker((source,), None, root / "out", True, "fail", "lf", openedge_config=config)
                completed = []
                worker.completed.connect(lambda collection, results: completed.extend(results))
                fake = lambda *args: {"status": "compiled", "return_code": 0, "stdout": "", "stderr": ""}
                with patch("progress_decompiler.openedge._compile_one", fake), patch(
                    "progress_decompiler.assign_decoder.verified_segment_ranges", _fake_ranges
                ), patch("progress_decompiler.assign_decoder.parse_segments_from_bytes", lambda data: data):
                    worker.run()
                self.assertEqual(1, len(completed))
                reconstruction = completed[0].report["reconstruction"]
                self.assertEqual(enabled, "compilation" in reconstruction)
                if enabled:
                    self.assertEqual("compilation-validated", reconstruction["result_class"])
                self.assertNotIn(b"\r", completed[0].source_path.read_bytes())

    def test_worker_emits_progress_and_independent_completion(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            input_path = root / "sample.r"
            input_path.write_bytes(b"\x00PROC Sample 1,,\x00")
            corpus = root / "corpus"
            corpus.mkdir()
            output = root / "out"
            worker = InspectionWorker((input_path,), corpus, output, True, "fail", "crlf")
            progress = []
            completed = []
            worker.progress.connect(progress.append)
            worker.completed.connect(lambda collection, results: completed.append((collection, results)))

            worker.run()

        self.assertTrue(progress)
        self.assertEqual(1, len(completed))
        self.assertEqual("completed", completed[0][1][0].status)

    def test_worker_mirrors_subdirectories_when_roots_are_passed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory) / "corpus_root"
            (root / "a").mkdir(parents=True)
            (root / "b" / "sub").mkdir(parents=True)
            first = root / "a" / "x.r"
            second = root / "b" / "sub" / "x.r"
            first.write_bytes(b"\x00PROC First 1,,\x00")
            second.write_bytes(b"\x00PROC Second 1,,\x00")
            output = Path(temporary_directory) / "out"

            worker = InspectionWorker(
                (first, second),
                None,
                output,
                True,
                "fail",
                "crlf",
                roots=(root, root),
            )
            completed = []
            worker.completed.connect(lambda collection, results: completed.append((collection, results)))

            worker.run()

            self.assertEqual(1, len(completed))
            results = completed[0][1]
            self.assertEqual(["completed", "completed"], [result.status for result in results])
            self.assertTrue((output / "a" / "x.p").is_file())
            self.assertTrue((output / "b" / "sub" / "x.p").is_file())

    def test_worker_keeps_flat_layout_for_individually_queued_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory) / "corpus_root" / "a"
            root.mkdir(parents=True)
            input_path = root / "x.r"
            input_path.write_bytes(b"\x00PROC Sample 1,,\x00")
            output = Path(temporary_directory) / "out"

            worker = InspectionWorker(
                (input_path,),
                None,
                output,
                True,
                "fail",
                "crlf",
                roots=(None,),
            )
            completed = []
            worker.completed.connect(lambda collection, results: completed.append((collection, results)))

            worker.run()

            self.assertEqual(1, len(completed))
            results = completed[0][1]
            self.assertEqual(["completed"], [result.status for result in results])
            self.assertTrue((output / "x.p").is_file())
            self.assertFalse((output / "a").exists())
