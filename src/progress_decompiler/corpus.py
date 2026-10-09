"""Read-only corpus indexing and structural R-code inspection."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
import re


SOURCE_SUFFIXES = {".p", ".w"}
TRACKED_SUFFIXES = SOURCE_SUFFIXES | {".r"}
PROC_MARKER = re.compile(rb"\x00PROC\s+([A-Za-z][A-Za-z0-9_-]*)\s")


@dataclass(frozen=True)
class CorpusFile:
    relative_path: str
    kind: str
    size: int
    sha256: str
    detected_encoding: str | None


@dataclass(frozen=True)
class ProcedureEvidence:
    name: str
    offset: int
    rule: str
    confidence: str


def _kind(path: Path) -> str:
    if path.suffix.lower() == ".r":
        return "r_code"
    return "source"


def _detect_source_encoding(data: bytes) -> str:
    """Avoid claiming a codepage before a format-specific detector exists."""
    del data
    return "unknown"


def index_corpus(root: Path) -> list[CorpusFile]:
    """Index all supported corpus files recursively without mutating them."""
    files: list[CorpusFile] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in TRACKED_SUFFIXES:
            continue
        data = path.read_bytes()
        files.append(
            CorpusFile(
                relative_path=path.relative_to(root).as_posix(),
                kind=_kind(path),
                size=len(data),
                sha256=sha256(data).hexdigest(),
                detected_encoding=(
                    _detect_source_encoding(data)
                    if path.suffix.lower() in SOURCE_SUFFIXES
                    else None
                ),
            )
        )
    return files


def match_corpus(files: list[CorpusFile]) -> dict[str, object]:
    """Pair only exact relative stems; leave multiple source candidates ambiguous."""
    grouped: dict[str, list[CorpusFile]] = {}
    for file in files:
        stem = str(Path(file.relative_path).with_suffix("")).replace("\\", "/")
        grouped.setdefault(stem, []).append(file)

    pairs: list[dict[str, str]] = []
    ambiguous: list[dict[str, object]] = []
    orphans: list[str] = []
    for stem, group in sorted(grouped.items()):
        binaries = [file for file in group if file.kind == "r_code"]
        sources = [file for file in group if file.kind == "source"]
        if len(binaries) == 1 and len(sources) == 1:
            pairs.append({"r_code": binaries[0].relative_path, "source": sources[0].relative_path})
        elif binaries and sources:
            ambiguous.append(
                {
                    "stem": stem,
                    "r_code": [file.relative_path for file in binaries],
                    "sources": [file.relative_path for file in sources],
                }
            )
        else:
            orphans.extend(file.relative_path for file in group)
    return {"pairs": pairs, "ambiguous": ambiguous, "orphans": sorted(orphans)}


def extract_procedures(r_code: Path) -> list[ProcedureEvidence]:
    """Recover only names carrying the verified NUL+PROC structural marker."""
    data = r_code.read_bytes()
    found: dict[str, ProcedureEvidence] = {}
    for match in PROC_MARKER.finditer(data):
        name = match.group(1).decode("ascii")
        found.setdefault(
            name.casefold(),
            ProcedureEvidence(
                name=name,
                offset=match.start(1),
                rule="nul_proc_marker_v1",
                confidence="structural",
            ),
        )
    return sorted(found.values(), key=lambda item: item.offset)


def inspect_corpus(root: Path) -> dict[str, object]:
    files = index_corpus(root)
    return {
        "root": str(root.resolve()),
        "files": [asdict(file) for file in files],
        "matching": match_corpus(files),
        "r_code_count": sum(file.kind == "r_code" for file in files),
        "source_count": sum(file.kind == "source" for file in files),
    }
