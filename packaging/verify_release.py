"""Verify the explicit release manifest excludes internal workspace content."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


ALLOWED_SPEC_DATA = 'datas=[(str(ROOT / "src" / "progress_decompiler" / "profiles"), "progress_decompiler/profiles")]'
ALLOWED_INSTALLER_SOURCE = 'Source: "..\\dist\\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion'
FORBIDDEN_TERMS = ("referencias", "graphify-out", ".venv", "build", "installer-output")


def verify_release_manifest(root: Path) -> None:
    spec = (root / "packaging" / "progress_r_inspector.spec").read_text(encoding="utf-8")
    installer = (root / "packaging" / "installer.iss").read_text(encoding="utf-8")
    if ALLOWED_SPEC_DATA not in spec:
        raise ValueError("PyInstaller data manifest differs from the approved profile-only allowlist")
    source_lines = [line.strip() for line in installer.splitlines() if line.strip().startswith("Source:")]
    if source_lines != [ALLOWED_INSTALLER_SOURCE]:
        raise ValueError("Inno Setup file manifest differs from the approved executable-only allowlist")
    lowered = "\n".join(source_lines).casefold()
    forbidden = [term for term in FORBIDDEN_TERMS if term in lowered]
    if forbidden:
        raise ValueError(f"release manifest includes forbidden paths: {', '.join(forbidden)}")


def verify_release_artifact(path: Path) -> None:
    if not path.is_file():
        raise ValueError(f"release artifact missing: {path}")
    if path.stat().st_size == 0:
        raise ValueError(f"release artifact is empty: {path}")


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Verify release manifest and generated artifacts.")
    parser.add_argument("--artifact", action="append", type=Path, default=[])
    arguments = parser.parse_args()
    try:
        verify_release_manifest(root)
        for artifact in arguments.artifact:
            verify_release_artifact(artifact)
    except (OSError, ValueError) as error:
        print(f"Release manifest check failed: {error}", file=sys.stderr)
        return 1
    print("Release manifest verified: profile-only PyInstaller data; executable-only installer input.")
    for artifact in arguments.artifact:
        print(f"Release artifact verified: {artifact}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
