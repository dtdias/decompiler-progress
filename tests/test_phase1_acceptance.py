"""Phase 1 acceptance tests that close gaps found while mapping RF-01..08 and RF-16.

Each test name starts with its requirement id; docs/phase-1-verification.md maps every
requirement to the tests that cover it.
"""

import os
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
    from PySide6.QtGui import QDragEnterEvent, QDropEvent
    from PySide6.QtWidgets import QApplication

    PYSIDE6_AVAILABLE = True
except ImportError:
    PYSIDE6_AVAILABLE = False

from progress_decompiler.inspection_service import InspectionService
from progress_decompiler.models import (
    InputCollection,
    InspectionProgress,
    InspectionRequest,
    InspectionResult,
)

if PYSIDE6_AVAILABLE:
    from progress_decompiler.config import AppConfig, ConfigLoadResult, load_config
    from progress_decompiler.gui.main_window import MainWindow


def _window(root: Path) -> "MainWindow":
    config = ConfigLoadResult(AppConfig.defaults(root / "install"), root / "config.json")
    return MainWindow(config)


@unittest.skipUnless(PYSIDE6_AVAILABLE, "PySide6 extra is not installed")
class DesktopAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])

    def test_rf01_queue_shows_path_size_and_status(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            path = root / "sample.r"
            path.write_bytes(b"\x00" * 2048)
            window = _window(root)
            window._add_candidates([path])

            model = window._model
            self.assertEqual(str(path.resolve()), model.data(model.index(0, 0)))
            self.assertEqual("2,048 bytes", model.data(model.index(0, 1)))
            self.assertEqual("na fila", model.data(model.index(0, 4)))
            self.assertEqual("1 arquivo(s) na fila", window.status_label.text())
            window.close()

    def test_rf01_remove_and_clear_buttons_update_the_queue(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            first, second = root / "a.r", root / "b.r"
            first.write_bytes(b"a")
            second.write_bytes(b"b")
            window = _window(root)
            window._add_candidates([first, second])
            self.assertEqual(2, window._model.rowCount())

            window.input_table.selectRow(0)
            window.remove_button.click()
            self.assertEqual((second.resolve(),), window._model.paths())
            self.assertEqual("1 arquivo(s) na fila", window.status_label.text())

            window.clear_button.click()
            self.assertEqual(0, window._model.rowCount())
            self.assertEqual("Fila vazia", window.status_label.text())
            window.close()

    def test_rf01_invalid_entries_are_ignored_with_a_clear_message(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            not_r = root / "notes.txt"
            not_r.write_text("x", encoding="utf-8")
            empty = root / "empty"
            empty.mkdir()
            missing = root / "missing.r"
            window = _window(root)
            window._add_candidates([not_r, empty, missing])

            self.assertEqual(0, window._model.rowCount())
            log = window.log_view.toPlainText()
            self.assertIn(f"Ignorado: {not_r} — only .r files are supported", log)
            self.assertIn(f"Ignorado: {empty} — directory contains no .r files", log)
            self.assertIn(f"Ignorado: {missing} — path does not exist", log)
            window.close()

    def test_rf01_drop_adds_files_and_folders_recursively(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            loose = root / "loose.r"
            loose.write_bytes(b"x")
            nested = root / "tree" / "deep"
            nested.mkdir(parents=True)
            (nested / "inner.r").write_bytes(b"y")
            (nested / "skip.txt").write_bytes(b"z")
            window = _window(root)
            window.recursive_check.setChecked(True)

            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(str(loose)), QUrl.fromLocalFile(str(root / "tree"))])
            event = QDropEvent(
                QPointF(0, 0), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
            )
            window.dropEvent(event)

            self.assertEqual({loose.resolve(), (nested / "inner.r").resolve()}, set(window._model.paths()))
            window.close()

    def test_rf01_drag_accepts_urls_and_rejects_other_data(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            window = _window(Path(temporary_directory))

            def drag(mime: QMimeData) -> bool:
                event = QDragEnterEvent(
                    QPoint(0, 0), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
                )
                window.dragEnterEvent(event)
                return event.isAccepted()

            urls = QMimeData()
            urls.setUrls([QUrl.fromLocalFile(temporary_directory)])
            text = QMimeData()
            text.setText("not a file")
            self.assertTrue(drag(urls))
            self.assertFalse(drag(text))
            window.close()

    def test_rf05_failed_item_is_local_and_logged_without_hiding_successes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            good, bad = root / "good.r", root / "bad.r"
            good.write_bytes(b"\x00PROC Good 1,,\x00")
            bad.write_bytes(b"bad")
            window = _window(root)
            window._add_candidates([good, bad])

            window._on_progress(InspectionProgress(1, 2, good, "completed", "metadata"))
            window._on_progress(InspectionProgress(2, 2, bad, "failed", "boom"))
            window._on_completed(
                InputCollection((good.resolve(), bad.resolve())),
                [
                    InspectionResult(good.resolve(), "completed", result_class="metadata", report={}),
                    InspectionResult(bad.resolve(), "failed", error="boom"),
                ],
            )

            model = window._model
            self.assertEqual("concluído", model.data(model.index(0, 4)))
            self.assertEqual("falhou", model.data(model.index(1, 4)))
            self.assertEqual("boom", model.data(model.index(1, 0), Qt.ItemDataRole.ToolTipRole))
            log = window.log_view.toPlainText()
            self.assertIn(f"{bad}: boom", log)
            self.assertIn("Lote finalizado: 1 concluído(s), 1 falha(s), 0 cancelado(s).", log)
            window.close()

    def test_rf16_settings_survive_a_restart(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config_path = root / "config.json"
            first = MainWindow(ConfigLoadResult(AppConfig.defaults(root / "install"), config_path))
            self.assertEqual("C:\\", first.output_edit.text())
            first.output_edit.setText(str(root / "saida"))
            first.profile_edit.setText("openedge-12.2")
            first.recursive_check.setChecked(False)
            first.close()

            restarted = MainWindow(load_config(config_path, installation_directory=root / "install"))
            self.assertEqual(str(root / "saida"), restarted.output_edit.text())
            self.assertEqual("openedge-12.2", restarted.profile_edit.text())
            self.assertFalse(restarted.recursive_check.isChecked())
            restarted.close()


class OutputAcceptanceTests(unittest.TestCase):
    def test_mvp_reports_are_reproducible(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            input_path = Path(__file__).resolve().parents[1] / "referencias" / "matador.r"
            if not input_path.is_file():
                self.skipTest(f"required read-only corpus fixture missing: {input_path}")

            reports = []
            sources = []
            texts = []
            for output_name, hash_seed in (("first", "1"), ("second", "2")):
                output = root / output_name
                output.mkdir()
                env = os.environ.copy()
                env.update(
                    PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"),
                    PYTHONHASHSEED=hash_seed,
                    QT_QPA_PLATFORM="offscreen",
                )
                completed = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "progress_decompiler.cli",
                        "--r-code",
                        str(input_path),
                        "--output",
                        str(output / "report.json"),
                        "--source-output",
                        str(output / "source.p"),
                    ],
                    cwd=Path(__file__).resolve().parents[1],
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(0, completed.returncode, completed.stdout + completed.stderr)
                reports.append((output / "report.json").read_bytes())
                sources.append((output / "source.p").read_bytes())
                texts.append((output / "source.textos.txt").read_bytes())

            # No fields normalized: both processes inspect same immutable input path;
            # output paths are not serialized. Compare all JSON values and bytes.
            self.assertEqual(12, len(json.loads(reports[0])["procedures"]))
            self.assertEqual(json.loads(reports[0]), json.loads(reports[1]))
            self.assertEqual(reports[0], reports[1])
            self.assertEqual(sources[0], sources[1])
            self.assertEqual(texts[0], texts[1])
            self.assertEqual(hashlib.sha256(sources[0]).hexdigest(), hashlib.sha256(sources[1]).hexdigest())

    def test_rf06_emitted_source_keeps_accented_characters_as_cp850_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            input_path = root / "acento.r"
            # 0x82 is "é" in CP850; the surrounding text must reach the .p unchanged.
            input_path.write_bytes(b"\x00PROC Rotina 1,,\x00caf" + bytes([0x82]) + b"\x00")
            result = InspectionService().inspect_one(
                InspectionRequest(input_path, output_directory=root / "out", write_report=False)
            )

            self.assertEqual("completed", result.status)
            source_bytes = result.source_path.read_bytes()
            emitted = result.text_path.read_bytes()
            self.assertNotIn(b"caf" + bytes([0x82]), source_bytes)
            self.assertIn(b"caf" + bytes([0x82]), emitted)
            self.assertNotIn(b"caf?", emitted)
            self.assertIn("café", emitted.decode("cp850"))
            self.assertEqual(emitted, emitted.decode("cp850").encode("cp850"))
            self.assertEqual(source_bytes, source_bytes.decode("cp850").encode("cp850"))


if __name__ == "__main__":
    unittest.main()
