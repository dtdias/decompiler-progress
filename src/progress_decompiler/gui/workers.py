"""Qt worker bridge around the non-Qt inspection service."""

from __future__ import annotations

from pathlib import Path
from threading import Event

from PySide6.QtCore import QObject, Signal, Slot

from ..inspection_service import InspectionService
from ..models import ConflictPolicy, InspectionProgress
from ..openedge import OpenEdgeConfig


class InspectionWorker(QObject):
    """Run a batch outside the GUI thread and forward plain data objects."""

    progress = Signal(object)
    completed = Signal(object, object)
    failed = Signal(str)

    def __init__(
        self,
        paths: tuple[Path, ...],
        corpus_directory: Path | None,
        output_directory: Path,
        recursive: bool,
        conflict_policy: ConflictPolicy,
        line_ending: str,
        roots: tuple[Path | None, ...] | None = None,
        openedge_config: OpenEdgeConfig | None = None,
    ) -> None:
        super().__init__()
        self._paths = paths
        self._corpus_directory = corpus_directory
        self._output_directory = output_directory
        self._recursive = recursive
        self._conflict_policy = conflict_policy
        self._line_ending = line_ending
        self._roots = roots
        self._openedge_config = openedge_config
        self._cancel_event = Event()
        self._service = InspectionService()

    @Slot()
    def run(self) -> None:
        try:
            collection, results = self._service.inspect_paths(
                self._paths,
                corpus_directory=self._corpus_directory,
                output_directory=self._output_directory,
                recursive=self._recursive,
                conflict_policy=self._conflict_policy,
                line_ending=self._line_ending,
                roots=self._roots,
                openedge_config=self._openedge_config,
                cancel_event=self._cancel_event,
                progress_callback=self._emit_progress,
            )
            self.completed.emit(collection, results)
        except Exception as error:  # noqa: BLE001 - boundary reports worker failure to UI.
            self.failed.emit(str(error))

    @Slot()
    def cancel(self) -> None:
        self._cancel_event.set()

    def _emit_progress(self, progress: InspectionProgress) -> None:
        self.progress.emit(progress)
