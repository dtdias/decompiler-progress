"""Conservative R-code family and codepage detection."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path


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


def detect_r_code(path: Path, *, header_bytes: int = 64) -> DetectionResult:
    """Return only observed header evidence; never infer a universal profile."""
    if header_bytes < 1:
        raise ValueError("header_bytes must be positive")
    data = path.read_bytes()
    header = data[:header_bytes]
    return DetectionResult(
        family="unknown",
        version="unknown",
        codepage="unknown",
        confidence="unknown",
        rule="r_code_header_unclassified_v1",
        evidence=(
            {
                "offset": 0,
                "length": len(header),
                "header_sha256": sha256(header).hexdigest(),
                "header_hex": header.hex(),
                "rule": "raw_header_observation_v1",
                "confidence": "observed",
            },
        ),
    )
