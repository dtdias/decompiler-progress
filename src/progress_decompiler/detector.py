"""Conservative R-code family and codepage detection."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
import re

from .binary_reader import DEFAULT_MAX_BINARY_BYTES, BoundedBinary


PACKAGED_PROFILE_REGISTRY = (
    Path(__file__).with_name("profiles") / "r_code_detection_profiles_v1.json"
)


@dataclass(frozen=True)
class DetectionResult:
    """Detection output; unknown is valid when no rule is verified."""

    family: str
    version: str
    codepage: str
    confidence: str
    rule: str
    evidence: tuple[dict[str, object], ...]

    def as_dict(self) -> dict[str, object]:
        value = asdict(self)
        value["evidence"] = list(self.evidence)
        return value


@dataclass(frozen=True)
class DetectionProfile:
    """One evidence-backed byte signature for a known R-code family."""

    profile_id: str
    family: str
    version: str
    codepage: str
    offset: int
    signature: bytes
    evidence_id: str


def load_detection_profiles(path: Path) -> tuple[DetectionProfile, ...]:
    """Load explicit profiles; malformed or unverified declarations fail closed."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"invalid detection profile registry: {error}") from error
    if not isinstance(document, dict) or document.get("format") != "progress-r-detection-profiles-v1":
        raise ValueError("unsupported detection profile registry")
    entries = document.get("profiles")
    if not isinstance(entries, list):
        raise ValueError("detection profile registry profiles must be a list")
    profiles: list[DetectionProfile] = []
    identifiers: set[str] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f"detection profile {index} must be an object")
        profile_id = _required_text(entry, "profile_id", index)
        if profile_id in identifiers:
            raise ValueError(f"duplicate detection profile_id: {profile_id}")
        identifiers.add(profile_id)
        offset = entry.get("offset")
        if not isinstance(offset, int) or offset < 0:
            raise ValueError(f"detection profile {index} offset must be non-negative")
        signature_hex = _required_text(entry, "signature_hex", index)
        if len(signature_hex) % 2 or not re.fullmatch(r"[0-9a-f]+", signature_hex):
            raise ValueError(f"detection profile {index} signature_hex must be lowercase hex")
        signature = bytes.fromhex(signature_hex)
        if not signature:
            raise ValueError(f"detection profile {index} signature_hex must not be empty")
        profiles.append(
            DetectionProfile(
                profile_id=profile_id,
                family=_required_text(entry, "family", index),
                version=_required_text(entry, "version", index),
                codepage=_required_text(entry, "codepage", index),
                offset=offset,
                signature=signature,
                evidence_id=_required_text(entry, "evidence_id", index),
            )
        )
    return tuple(profiles)


def _required_text(entry: dict[str, object], field: str, index: int) -> str:
    value = entry.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"detection profile {index} {field} must be non-empty text")
    return value


DEFAULT_DETECTION_PROFILES = load_detection_profiles(PACKAGED_PROFILE_REGISTRY)


def detect_r_code(
    path: Path,
    *,
    header_bytes: int = 64,
    profiles: tuple[DetectionProfile, ...] | None = None,
    max_file_bytes: int = DEFAULT_MAX_BINARY_BYTES,
) -> DetectionResult:
    """Match only supplied evidence-backed profiles; otherwise report unknown."""
    binary = BoundedBinary.read(path, max_bytes=max_file_bytes)
    return detect_r_code_bytes(binary.data, header_bytes=header_bytes, profiles=profiles)


def detect_r_code_bytes(
    data: bytes,
    *,
    header_bytes: int = 64,
    profiles: tuple[DetectionProfile, ...] | None = None,
) -> DetectionResult:
    """Match profiles against one already-admitted byte snapshot."""
    if header_bytes < 1:
        raise ValueError("header_bytes must be positive")
    profiles = DEFAULT_DETECTION_PROFILES if profiles is None else profiles
    header = data[:header_bytes]
    observed = {
        "offset": 0,
        "length": len(header),
        "header_sha256": sha256(header).hexdigest(),
        "header_hex": header.hex(),
        "rule": "raw_header_observation_v1",
        "confidence": "observed",
    }
    matches: list[DetectionProfile] = []
    for profile in profiles:
        end = profile.offset + len(profile.signature)
        if profile.offset < 0 or end > len(data):
            continue
        candidate = data[profile.offset:end]
        if candidate == profile.signature:
            matches.append(profile)
    if len(matches) == 1:
        profile = matches[0]
        return DetectionResult(
            family=profile.family,
            version=profile.version,
            codepage=profile.codepage,
            confidence="verified_profile",
            rule="evidence_backed_profile_v1",
            evidence=(
                observed,
                {
                    "offset": profile.offset,
                    "length": len(profile.signature),
                    "signature_hex": profile.signature.hex(),
                    "profile_id": profile.profile_id,
                    "evidence_id": profile.evidence_id,
                    "rule": "evidence_backed_profile_v1",
                    "confidence": "observed",
                },
            ),
        )
    if len(matches) > 1:
        return DetectionResult(
            family="unknown",
            version="unknown",
            codepage="unknown",
            confidence="unknown",
            rule="r_code_profile_ambiguous_v1",
            evidence=(
                observed,
                {
                    "profile_ids": [profile.profile_id for profile in matches],
                    "rule": "evidence_backed_profile_v1",
                    "confidence": "ambiguous",
                },
            ),
        )
    return DetectionResult(
        family="unknown",
        version="unknown",
        codepage="unknown",
        confidence="unknown",
        rule="r_code_header_unclassified_v1",
        evidence=(observed,),
    )
