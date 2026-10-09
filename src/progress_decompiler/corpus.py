"""Read-only corpus indexing and structural R-code inspection."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
import re

from .procedure_records import extract_proc_records, source_procedure_parameters


SOURCE_SUFFIXES = {".p", ".w"}
TRACKED_SUFFIXES = SOURCE_SUFFIXES | {".r"}
PROC_MARKER = re.compile(rb"\x00PROC\s+([A-Za-z][A-Za-z0-9_-]*)\s")
SOURCE_PROCEDURE = re.compile(rb"(?im)^[\t ]*PROCEDURE[\t ]+([A-Za-z][A-Za-z0-9_-]*)\b")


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


def extract_source_procedures(source: Path) -> list[str]:
    """Read only ASCII procedure declarations from a source validation oracle."""
    found: dict[str, str] = {}
    for match in SOURCE_PROCEDURE.finditer(source.read_bytes()):
        name = match.group(1).decode("ascii")
        found.setdefault(name.casefold(), name)
    return list(found.values())


def procedure_coverage(root: Path, matching: dict[str, object]) -> dict[str, object]:
    """Compare source declarations with independently extracted R-code markers."""
    pair_reports: list[dict[str, object]] = []
    for pair in matching["pairs"]:
        r_code = root / pair["r_code"]
        source = root / pair["source"]
        source_names = extract_source_procedures(source)
        r_code_names = [item.name for item in extract_procedures(r_code)]
        source_by_key = {name.casefold(): name for name in source_names}
        r_code_by_key = {name.casefold(): name for name in r_code_names}
        pair_reports.append(
            {
                "r_code": pair["r_code"],
                "source_oracle": pair["source"],
                "source_procedure_count": len(source_names),
                "r_code_marker_count": len(r_code_names),
                "confirmed_names": sorted(
                    source_by_key[key] for key in source_by_key.keys() & r_code_by_key.keys()
                ),
                "source_names_without_marker": sorted(
                    source_by_key[key] for key in source_by_key.keys() - r_code_by_key.keys()
                ),
                "marker_names_without_source": sorted(
                    r_code_by_key[key] for key in r_code_by_key.keys() - source_by_key.keys()
                ),
            }
        )
    return {
        "pairs": pair_reports,
        "source_procedure_count": sum(item["source_procedure_count"] for item in pair_reports),
        "r_code_marker_count": sum(item["r_code_marker_count"] for item in pair_reports),
        "confirmed_name_count": sum(len(item["confirmed_names"]) for item in pair_reports),
    }


def inspect_corpus(root: Path) -> dict[str, object]:
    files = index_corpus(root)
    matching = match_corpus(files)
    signature_pairs: list[dict[str, object]] = []
    for pair in matching["pairs"]:
        records = extract_proc_records(root / pair["r_code"])
        source_signatures = source_procedure_parameters(root / pair["source"])
        by_name = {record.name.casefold(): record for record in records}
        for name, parameters in source_signatures.items():
            record = by_name.get(name)
            if record is None:
                continue
            signature_pairs.append(
                {
                    "r_code": pair["r_code"],
                    "source_oracle": pair["source"],
                    "procedure": record.name,
                    "source_parameter_count": len(parameters),
                    "r_code_parameter_count": len(record.parameters),
                    "matched_parameter_count": len(
                        {
                            parameter.name.casefold()
                            for parameter in record.parameters
                        }
                        & {parameter["name"].casefold() for parameter in parameters}
                    ),
                    "malformed_fields": list(record.malformed_fields),
                    "r_code_offset": record.offset,
                }
            )
    return {
        "root": str(root.resolve()),
        "files": [asdict(file) for file in files],
        "matching": matching,
        "procedure_coverage": procedure_coverage(root, matching),
        "signature_coverage": {
            "procedure_count": len(signature_pairs),
            "parameter_count": sum(item["r_code_parameter_count"] for item in signature_pairs),
            "pairs": signature_pairs,
        },
        "r_code_count": sum(file.kind == "r_code" for file in files),
        "source_count": sum(file.kind == "source" for file in files),
    }
