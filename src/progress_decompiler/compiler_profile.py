"""Header-signature matches to controlled compiler experiments, not producer proof."""

from hashlib import sha256
import json
from pathlib import Path

_RULE_PATH = Path(__file__).with_name("profiles") / "compiler_header_v1.json"
_RULE_BYTES = _RULE_PATH.read_bytes()
RULE_SHA256 = sha256(_RULE_BYTES).hexdigest()
_RULE = json.loads(_RULE_BYTES)


def classify_compiler_header(data: bytes) -> dict[str, object]:
    """Match observed header bytes; do not infer compilation options or identity."""
    offset = _RULE["field"]["offset"]
    width = _RULE["field"]["width"]
    signature = data[offset:offset + width]
    profile = next(
        (name for name, value in _RULE["signatures"].items()
         if len(signature) == width and signature.hex() == value),
        "unknown",
    )
    return {
        "profile": profile,
        "claim": "Header signature match only; producer and compilation mode are not proven.",
        "provenance": {
            "offset": offset, "length": width, "observed_hex": signature.hex(),
            "rule": "compiler_header_v1", "rule_sha256": RULE_SHA256,
            "confidence": "observed" if profile != "unknown" else "unknown",
        },
    }
