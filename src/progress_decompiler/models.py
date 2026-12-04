"""Small data contracts shared by batch inspection and desktop UI."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Literal

from .config import DEFAULT_LINE_ENDING
from .openedge import OpenEdgeConfig


ConflictPolicy = Literal["fail", "suffix"]
InspectionStatus = Literal["completed", "failed", "cancelled"]
ProgressStage = Literal["queued", "started", "completed", "failed", "cancelled"]


@dataclass(frozen=True)
class InputRejection:
    """An input ignored before analysis, with an actionable reason."""

    path: Path
    reason: str

    def as_dict(self) -> dict[str, str]:
        return {"path": str(self.path), "reason": self.reason}


@dataclass(frozen=True)
class InputCollection:
    """Validated R-code inputs plus non-fatal collection diagnostics."""

    files: tuple[Path, ...]
    rejected: tuple[InputRejection, ...] = ()
    duplicate_count: int = 0
    # Directory each file was discovered under during a directory scan, aligned with `files`;
    # None for files passed individually.
    roots: tuple[Path | None, ...] = ()

    def as_dict(self) -> dict[str, object]:
        return {
            "files": [str(path) for path in self.files],
            "rejected": [item.as_dict() for item in self.rejected],
            "duplicate_count": self.duplicate_count,
        }


@dataclass(frozen=True)
class InspectionRequest:
    """One read-only R-code inspection request."""

    input_path: Path
    corpus_directory: Path | None = None
    output_directory: Path | None = None
    write_report: bool = True
    conflict_policy: ConflictPolicy = "fail"
    write_source: bool = True
    line_ending: str = DEFAULT_LINE_ENDING
    # Directory input_path was discovered under, for mirroring its relative path into
    # output_directory; None keeps the current flat layout.
    input_root: Path | None = None
    # Compiler to validate the written .p against; None skips validation and promotion.
    openedge_config: OpenEdgeConfig | None = None


@dataclass(frozen=True)
class InspectionProgress:
    """Stable progress event for CLI, tests, and Qt adapters."""

    completed: int
    total: int
    current_path: Path | None
    stage: ProgressStage
    message: str

    def as_dict(self) -> dict[str, object]:
        value = asdict(self)
        value["current_path"] = str(self.current_path) if self.current_path else None
        return value


@dataclass(frozen=True)
class InspectionResult:
    """One independent item result; failed items never abort a batch."""

    input_path: Path
    status: InspectionStatus
    result_class: str | None = None
    report: dict[str, object] | None = None
    report_path: Path | None = None
    source_path: Path | None = None
    error: str | None = None
    text_path: Path | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "input_path": str(self.input_path),
            "status": self.status,
            "result_class": self.result_class,
            "report_path": str(self.report_path) if self.report_path else None,
            "source_path": str(self.source_path) if self.source_path else None,
            "text_path": str(self.text_path) if self.text_path else None,
            "error": self.error,
            "report": self.report,
        }


ProgressCallback = Callable[[InspectionProgress], None]
