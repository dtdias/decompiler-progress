"""Read-only corpus indexing and structural R-code inspection."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
import re

from .binary_reader import DEFAULT_MAX_BINARY_BYTES, BoundedBinary
from .compiler_profile import classify_compiler_header
from .procedure_records import extract_proc_records, source_procedure_parameters
from .segments import segment_layout_summary


SOURCE_SUFFIXES = {".p", ".w"}
TRACKED_SUFFIXES = SOURCE_SUFFIXES | {".r"}
PROC_MARKER = re.compile(rb"\x00PROC\s+([A-Za-z][A-Za-z0-9_-]*)\s")
SOURCE_PROCEDURE = re.compile(rb"(?im)^[\t ]*PROCEDURE[\t ]+([A-Za-z][A-Za-z0-9_-]*)\b")
CORPUS_INSPECTION_SCHEMA = "progress-r-corpus-inspection-v2"
SEGMENT_LAYOUT_AUDIT_PROFILE = "segment-layout-audit-v3"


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
    if not root.is_dir():
        raise ValueError(f"corpus directory not found: {root}")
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


def load_pair_manifest(root: Path, files: list[CorpusFile]) -> dict[str, object]:
    """Load hash-pinned, explicit corpus pairs without choosing source candidates."""
    path = root / "manifest.json"
    if not path.is_file():
        return {"status": "not_present", "pairs": []}
    data = path.read_bytes()
    try:
        manifest = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"invalid corpus pair manifest: {error}") from error
    if not isinstance(manifest, dict) or manifest.get("format") != "progress-r-corpus-pairs-v1":
        raise ValueError("unsupported corpus pair manifest")
    entries = manifest.get("pairs")
    if not isinstance(entries, list):
        raise ValueError("corpus pair manifest pairs must be a list")
    by_path = {item.relative_path: item for item in files}
    pairs: list[dict[str, str]] = []
    selected: set[str] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"corpus pair manifest entry {index} must be an object")
        r_code = _manifest_relative_path(entry.get("r_code"), index, "r_code")
        source = _manifest_relative_path(entry.get("source"), index, "source")
        r_code_hash = _manifest_sha256(entry.get("r_code_sha256"), index, "r_code_sha256")
        source_hash = _manifest_sha256(entry.get("source_sha256"), index, "source_sha256")
        if r_code in selected or source in selected:
            raise ValueError(f"corpus pair manifest entry {index} reuses a file")
        binary = by_path.get(r_code)
        source_file = by_path.get(source)
        if binary is None or binary.kind != "r_code":
            raise ValueError(f"corpus pair manifest entry {index} has invalid r_code path")
        if source_file is None or source_file.kind != "source":
            raise ValueError(f"corpus pair manifest entry {index} has invalid source path")
        if binary.sha256 != r_code_hash or source_file.sha256 != source_hash:
            raise ValueError(f"corpus pair manifest entry {index} hash mismatch")
        selected.update((r_code, source))
        pairs.append({"r_code": r_code, "source": source, "matching_rule": "manifest_v1"})
    return {
        "status": "validated",
        "path": "manifest.json",
        "sha256": sha256(data).hexdigest(),
        "pairs": pairs,
    }


def _manifest_relative_path(value: object, index: int, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"corpus pair manifest entry {index} {field} must be a non-empty path")
    path = Path(value)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"corpus pair manifest entry {index} {field} must be a relative path")
    return path.as_posix()


def _manifest_sha256(value: object, index: int, field: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError(f"corpus pair manifest entry {index} {field} must be a lowercase SHA-256")
    return value


def match_corpus(
    files: list[CorpusFile],
    *,
    manifest_pairs: list[dict[str, str]] | None = None,
) -> dict[str, object]:
    """Pair manifest-pinned files first, then exact relative stems only."""
    manifest_pairs = manifest_pairs or []
    selected = {
        path
        for pair in manifest_pairs
        for path in (pair["r_code"], pair["source"])
    }
    grouped: dict[str, list[CorpusFile]] = {}
    for file in files:
        if file.relative_path in selected:
            continue
        stem = str(Path(file.relative_path).with_suffix("")).replace("\\", "/")
        grouped.setdefault(stem, []).append(file)

    pairs = list(manifest_pairs)
    ambiguous: list[dict[str, object]] = []
    orphans: list[str] = []
    for stem, group in sorted(grouped.items()):
        binaries = [file for file in group if file.kind == "r_code"]
        sources = [file for file in group if file.kind == "source"]
        if len(binaries) == 1 and len(sources) == 1:
            pairs.append(
                {
                    "r_code": binaries[0].relative_path,
                    "source": sources[0].relative_path,
                    "matching_rule": "relative_stem_v1",
                }
            )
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


def extract_procedures_from_bytes(data: bytes) -> list[ProcedureEvidence]:
    """Recover only names carrying the verified NUL+PROC structural marker."""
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


def extract_procedures(r_code: Path) -> list[ProcedureEvidence]:
    """Read one source file, then extract only structural procedure markers."""
    return extract_procedures_from_bytes(r_code.read_bytes())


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


def segment_layout_coverage(
    root: Path,
    files: list[CorpusFile],
    *,
    max_file_bytes: int = DEFAULT_MAX_BINARY_BYTES,
) -> dict[str, object]:
    """Audit every R-code layout; diagnostic candidates remain unadmitted."""
    reports: list[dict[str, object]] = []
    for file in files:
        if file.kind != "r_code":
            continue
        path = root / file.relative_path
        try:
            binary = BoundedBinary.read(path, max_bytes=max_file_bytes)
            observed_sha256 = sha256(binary.data).hexdigest()
            if observed_sha256 != file.sha256:
                raise ValueError("corpus file changed between indexing and layout audit")
            report = segment_layout_summary(binary.data)
        except (OSError, ValueError) as error:
            report = {
                "status": "unavailable",
                "reason": str(error),
                "total_file_size": file.size,
                "segment_directory_offset": None,
                "segment_count": 0,
                "text_marker": None,
                "fixed_table": None,
                "pre_directory_fixed_table_candidate": None,
                "candidate_policy": None,
                "definition_records": None,
                "ext_record_count": 0,
                "diagnostics": [],
            }
        reports.append({"r_code": file.relative_path, "sha256": file.sha256, **report})
    fixed_table_admitted = [
        report for report in reports if report["status"] == "fixed_table_admitted"
    ]
    fixed_table_absent = [
        report for report in reports if report["status"] == "fixed_table_absent"
    ]
    unavailable = [report for report in reports if report["status"] == "unavailable"]
    fixed_table_rule_counts = Counter(
        report["fixed_table"]["rule"] for report in fixed_table_admitted
    )
    return {
        "r_code_file_count": len(reports),
        "fixed_table_admitted_count": len(fixed_table_admitted),
        "fixed_table_absent_count": len(fixed_table_absent),
        "unavailable_count": len(unavailable),
        "fixed_table_rule_counts": dict(sorted(fixed_table_rule_counts.items())),
        "pre_directory_candidate_count": sum(
            report["pre_directory_fixed_table_candidate"] is not None
            for report in fixed_table_absent
        ),
        "ext_record_file_count": sum(report.get("ext_record_count", 0) > 0 for report in reports),
        "diagnostic_file_count": sum(bool(report["diagnostics"]) for report in reports),
        "files_without_fixed_table": fixed_table_absent,
        "unavailable_files": unavailable,
        "files": reports,
    }


def inspect_corpus(root: Path) -> dict[str, object]:
    files = index_corpus(root)
    pair_manifest = load_pair_manifest(root, files)
    matching = match_corpus(files, manifest_pairs=pair_manifest["pairs"])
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
    procedure_coverage_report = procedure_coverage(root, matching)
    segment_layout_report = segment_layout_coverage(root, files)
    signature_coverage = {
        "procedure_count": len(signature_pairs),
        "parameter_count": sum(item["r_code_parameter_count"] for item in signature_pairs),
        "pairs": signature_pairs,
    }
    r_code_count = sum(file.kind == "r_code" for file in files)
    source_count = sum(file.kind == "source" for file in files)
    compiler_profiles: Counter[str] = Counter()
    paired_profiles: Counter[str] = Counter()
    paired_paths = {pair["r_code"] for pair in matching["pairs"]}
    for file in files:
        if file.kind != "r_code":
            continue
        try:
            data = BoundedBinary.read(root / file.relative_path).data
            if sha256(data).hexdigest() != file.sha256:
                raise ValueError("corpus file changed after indexing")
            profile = str(classify_compiler_header(data)["profile"])
        except (OSError, ValueError):
            profile = "unknown"
        compiler_profiles[profile] += 1
        if file.relative_path in paired_paths:
            paired_profiles[profile] += 1
    return {
        "inspection": {
            "schema": CORPUS_INSPECTION_SCHEMA,
            "pairing_profile": "manifest-v1-or-relative-stem-v1",
            "segment_layout_profile": SEGMENT_LAYOUT_AUDIT_PROFILE,
        },
        "root": str(root.resolve()),
        "files": [asdict(file) for file in files],
        "matching": matching,
        "pair_manifest": {key: value for key, value in pair_manifest.items() if key != "pairs"},
        "procedure_coverage": procedure_coverage_report,
        "segment_layout": segment_layout_report,
        "signature_coverage": signature_coverage,
        "compiler_header_profiles": {
            "claim": "Header signature matches only; producer and compilation mode are not proven.",
            "counts": dict(sorted(compiler_profiles.items())),
            "paired_counts": dict(sorted(paired_profiles.items())),
        },
        "coverage": {
            "r_code_file_count": r_code_count,
            "source_file_count": source_count,
            "matched_pair_count": len(matching["pairs"]),
            "ambiguous_group_count": len(matching["ambiguous"]),
            "orphan_file_count": len(matching["orphans"]),
            "confirmed_procedure_name_count": procedure_coverage_report["confirmed_name_count"],
            "procedure_signature_count": signature_coverage["procedure_count"],
            "parameter_record_count": signature_coverage["parameter_count"],
            "instruction_semantics": "not_identified",
        },
        "r_code_count": r_code_count,
        "source_count": source_count,
    }
