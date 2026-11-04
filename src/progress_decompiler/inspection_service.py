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
from .reconstruction import write_documentary_reconstruction
from .samples import assert_safe_output_directory


class InspectionCancelled(RuntimeError):
    """Raised internally when a request is cancelled before it starts."""


class OutputConflictError(ValueError):
    """Raised when an output exists and overwrite was not requested."""


def _suffix_output_path(path: Path, index: int) -> Path:
    if path.name.endswith(".relatorio.json"):
        stem = path.name[: -len(".relatorio.json")]
        return path.with_name(f"{stem}.{index}.relatorio.json")
    return path.with_name(f"{path.stem}.{index}{path.suffix}")


def plan_output_paths(paths: Iterable[Path], policy: ConflictPolicy) -> tuple[Path, ...]:
    """Reserve matching output names without overwriting an existing artifact."""
    requested = tuple(Path(path).expanduser().resolve() for path in paths)
    if len(set(requested)) != len(requested):
        raise ValueError("output paths must be distinct")
    if policy not in {"fail", "suffix"}:
        raise ValueError(f"unsupported conflict policy: {policy}")
    existing = next((path for path in requested if path.exists()), None)
    if existing is None:
        return requested
    if policy == "fail":
        label = "report" if existing.name.endswith(".relatorio.json") else "source"
        raise OutputConflictError(f"{label} already exists: {existing}")
    index = 2
    while True:
        candidates = tuple(_suffix_output_path(path, index) for path in requested)
        if not any(path.exists() for path in candidates):
            return candidates
        index += 1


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
        report_path = None
        source_path = None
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
            if request.output_directory is not None and (request.write_report or request.write_source):
                output_directory = request.output_directory.expanduser().resolve()
                if corpus_directory is not None:
                    assert_safe_output_directory(output_directory, corpus_directory)
                output_directory.mkdir(parents=True, exist_ok=True)
                requested_paths: list[Path] = []
                if request.write_report:
                    requested_paths.append(output_directory / f"{input_path.stem}.relatorio.json")
                if request.write_source:
                    requested_paths.append(output_directory / f"{input_path.stem}.p")
                planned_paths = plan_output_paths(requested_paths, request.conflict_policy)
                if request.write_report:
                    report_path = planned_paths[0]
                if request.write_source:
                    source_path = planned_paths[-1]
                if report_path is not None:
                    write_json_report(report_path, report, corpus_directory=corpus_directory)
                if source_path is not None:
                    write_documentary_reconstruction(source_path, report)
            return InspectionResult(
                input_path=input_path,
                status="completed",
                result_class=str(report["result_class"]),
                report=report,
                report_path=report_path,
                source_path=source_path,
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
                report_path=report_path,
                source_path=source_path,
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
    def _raise_if_cancelled(cancel_event: Event | None) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise InspectionCancelled

    @staticmethod
    def _emit(callback: ProgressCallback | None, progress: InspectionProgress) -> None:
        if callback is not None:
            callback(progress)
