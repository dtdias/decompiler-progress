"""Skip guard for tests that read the git-ignored reference corpus (``referencias/``).

``referencias/`` is never committed, so a clone (CI, a fresh checkout) does not have it.
Tests that need a specific corpus file skip with that reason; they run unchanged when the file exists.
"""

from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
REFERENCE_ROOT = REPO_ROOT / "referencias"


def requires_reference(*relative_paths: str):
    """Skip the decorated test or class unless every ``referencias/<relative_path>`` is a file."""
    missing = [name for name in relative_paths if not (REFERENCE_ROOT / name).is_file()]
    reason = (
        "reference corpus absent (referencias/ is git-ignored and not part of a clone): "
        + ", ".join(missing)
    )
    return unittest.skipIf(bool(missing), reason)
