from pathlib import Path
from threading import Event
from hashlib import sha256
import tempfile
import unittest

from progress_decompiler.inspection_service import InspectionService
from progress_decompiler.models import InspectionRequest


class InspectionServiceTests(unittest.TestCase):
    def _fixture(self, root: Path) -> tuple[Path, Path, Path]:
        corpus = root / "corpus"
        corpus.mkdir()
        input_path = root / "sample.r"
        input_path.write_bytes(b"\x00PROC Sample 1,,\x00")
        return corpus, input_path, root / "out"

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
