"""Verify the explicit release manifest excludes internal workspace content."""

from __future__ import annotations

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


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    try:
        verify_release_manifest(root)
    except (OSError, ValueError) as error:
        print(f"Release manifest check failed: {error}", file=sys.stderr)
        return 1
    print("Release manifest verified: profile-only PyInstaller data; executable-only installer input.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
