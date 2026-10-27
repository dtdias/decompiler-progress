"""Read-only, batch-safe inspection service for CLI and desktop adapters."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from threading import Event

from .corpus import inspect_corpus
from .models import (
    ConflictPolicy,
    InputCollection,
    InputRejection,
    InspectionProgress,
    InspectionRequest,
    InspectionResult,
    ProgressCallback,
)
from .report import build_inspection_report, write_json_report
from .samples import assert_safe_output_directory


class InspectionCancelled(RuntimeError):
    """Raised internally when a request is cancelled before it starts."""


class OutputConflictError(ValueError):
    """Raised when report output exists and overwrite was not requested."""


def collect_r_code_inputs(paths: Iterable[Path], *, recursive: bool = True) -> InputCollection:
    """Collect unique `.r` files; retain invalid inputs as diagnostics."""
    files: list[Path] = []
    rejected: list[InputRejection] = []
    seen: set[Path] = set()
    duplicate_count = 0

    for raw_path in paths:
        path = Path(raw_path).expanduser()
        if not path.exists():
            rejected.append(InputRejection(path, "path does not exist"))
            continue
        if path.is_dir():
            candidates = path.rglob("*") if recursive else path.glob("*")
            found = False
            for candidate in sorted(candidates):
                if not candidate.is_file() or candidate.suffix.casefold() != ".r":
                    continue
                found = True
                duplicate_count = _add_input(candidate, files, seen, duplicate_count)
            if not found:
                rejected.append(InputRejection(path, "directory contains no .r files"))
            continue
        if not path.is_file():
            rejected.append(InputRejection(path, "path is not a regular file"))
            continue
        if path.suffix.casefold() != ".r":
            rejected.append(InputRejection(path, "only .r files are supported"))
            continue
        duplicate_count = _add_input(path, files, seen, duplicate_count)

    return InputCollection(tuple(files), tuple(rejected), duplicate_count)


def _add_input(path: Path, files: list[Path], seen: set[Path], duplicate_count: int) -> int:
    resolved = path.resolve()
    if resolved in seen:
        return duplicate_count + 1
    seen.add(resolved)
    files.append(resolved)
    return duplicate_count


class InspectionService:
    """Run independent structural inspections without importing OpenEdge experiments."""

    def __init__(self) -> None:
        self._corpus_cache: dict[Path, dict[str, object]] = {}

    def clear_cache(self) -> None:
        self._corpus_cache.clear()

    def inspect_one(
        self,
        request: InspectionRequest,
        *,
        cancel_event: Event | None = None,
    ) -> InspectionResult:
        """Inspect one item; validation or I/O errors become item-local results."""
        try:
            self._raise_if_cancelled(cancel_event)
            input_path = request.input_path.expanduser().resolve()
            self._validate_input(input_path)
            corpus_directory = (
                request.corpus_directory.expanduser().resolve()
                if request.corpus_directory is not None
                else None
            )
            corpus = None
            if corpus_directory is not None:
                self._raise_if_cancelled(cancel_event)
                corpus = self._corpus_cache.get(corpus_directory)
                if corpus is None:
                    corpus = inspect_corpus(corpus_directory)
                    self._corpus_cache[corpus_directory] = corpus
            self._raise_if_cancelled(cancel_event)
            report = build_inspection_report(
                input_path,
                corpus_root=corpus_directory,
                corpus_snapshot=corpus,
            )
            report_path = None
            if request.write_report and request.output_directory is not None:
                output_directory = request.output_directory.expanduser().resolve()
                if corpus_directory is not None:
                    assert_safe_output_directory(output_directory, corpus_directory)
                report_path = self._report_path(
                    output_directory,
                    input_path,
                    request.conflict_policy,
                )
                write_json_report(report_path, report, corpus_directory=corpus_directory)
            return InspectionResult(
                input_path=input_path,
                status="completed",
                result_class=str(report["result_class"]),
                report=report,
                report_path=report_path,
            )
        except InspectionCancelled:
            return InspectionResult(
                input_path=request.input_path,
                status="cancelled",
                error="inspection cancelled",
            )
        except (OSError, ValueError) as error:
            return InspectionResult(
                input_path=request.input_path,
                status="failed",
                error=str(error),
            )

    def inspect_many(
        self,
        requests: Iterable[InspectionRequest],
        *,
        cancel_event: Event | None = None,
        progress_callback: ProgressCallback | None = None,
    ) -> list[InspectionResult]:
        """Process requests in order; preserve one result per request."""
        items = list(requests)
        total = len(items)
        results: list[InspectionResult] = []
        for index, request in enumerate(items):
            if cancel_event is not None and cancel_event.is_set():
                result = InspectionResult(request.input_path, "cancelled", error="inspection cancelled")
                results.append(result)
                self._emit(
                    progress_callback,
                    InspectionProgress(index + 1, total, request.input_path, "cancelled", result.error or ""),
                )
                continue
            self._emit(
                progress_callback,
                InspectionProgress(index, total, request.input_path, "started", "inspection started"),
            )
            result = self.inspect_one(request, cancel_event=cancel_event)
            results.append(result)
            self._emit(
                progress_callback,
                InspectionProgress(
                    index + 1,
                    total,
                    request.input_path,
                    result.status,
                    result.error or result.result_class or result.status,
                ),
            )
        return results

    def inspect_paths(
        self,
        paths: Iterable[Path],
        *,
        corpus_directory: Path | None = None,
        output_directory: Path | None = None,
        recursive: bool = True,
        write_report: bool = True,
        conflict_policy: ConflictPolicy = "fail",
        cancel_event: Event | None = None,
        progress_callback: ProgressCallback | None = None,
    ) -> tuple[InputCollection, list[InspectionResult]]:
        """Collect paths, then inspect accepted files without aborting rejected ones."""
        collection = collect_r_code_inputs(paths, recursive=recursive)
        requests = [
            InspectionRequest(
                input_path=path,
                corpus_directory=corpus_directory,
                output_directory=output_directory,
                write_report=write_report,
                conflict_policy=conflict_policy,
            )
            for path in collection.files
        ]
        return collection, self.inspect_many(
            requests,
            cancel_event=cancel_event,
            progress_callback=progress_callback,
        )

    @staticmethod
    def _validate_input(path: Path) -> None:
        if not path.exists():
            raise ValueError("input path does not exist")
        if not path.is_file():
            raise ValueError("input path is not a regular file")
        if path.suffix.casefold() != ".r":
            raise ValueError("only .r files are supported")

    @staticmethod
    def _report_path(output_directory: Path, input_path: Path, policy: ConflictPolicy) -> Path:
        output_directory.mkdir(parents=True, exist_ok=True)
        base = output_directory / f"{input_path.stem}.relatorio.json"
        if not base.exists():
            return base
        if policy == "fail":
            raise OutputConflictError(f"report already exists: {base}")
        if policy != "suffix":
            raise ValueError(f"unsupported conflict policy: {policy}")
        index = 2
        while True:
            candidate = output_directory / f"{input_path.stem}.{index}.relatorio.json"
            if not candidate.exists():
                return candidate
            index += 1

    @staticmethod
    def _raise_if_cancelled(cancel_event: Event | None) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise InspectionCancelled

    @staticmethod
    def _emit(callback: ProgressCallback | None, progress: InspectionProgress) -> None:
        if callback is not None:
            callback(progress)
