"""Verify the explicit release manifest excludes internal workspace content.

Also checks that a built portable executable carries a Windows version resource whose
FileVersion and ProductVersion equal the single release version in pyproject.toml.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping
from pathlib import Path
import re
import sys

from version_info import read_project_version


ALLOWED_SPEC_DATA = (
    'datas=[(str(ROOT / "src" / "progress_decompiler" / "profiles"), "progress_decompiler/profiles"), '
    '(str(ROOT / "src" / "progress_decompiler" / "assets" / "progress-r-inspector.ico"), "progress_decompiler/assets")]'
)
ALLOWED_SPEC_ICON = 'icon=str(ROOT / "packaging" / "icon" / "progress-r-inspector.ico")'
ALLOWED_SPEC_VERSION = 'version=str(ROOT / "build" / "version-info.txt")'
ALLOWED_INSTALLER_SOURCE = 'Source: "..\\dist\\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion'
FORBIDDEN_TERMS = ("referencias", "graphify-out", ".venv", "build", "installer-output")
VERSION_KEYS = ("FileVersion", "ProductVersion", "ProductName", "CompanyName", "FileDescription")
INSTALLER_APP_VERSION = re.compile(r'^#define AppVersion "([^"]+)"', re.MULTILINE)


def check_installer_fallback_version(installer_text: str, expected: str) -> None:
    """Fail closed unless the Inno Setup AppVersion fallback equals the pyproject version."""
    match = INSTALLER_APP_VERSION.search(installer_text)
    if match is None:
        raise ValueError("installer.iss has no #define AppVersion fallback")
    if match.group(1) != expected:
        raise ValueError(f"installer.iss AppVersion {match.group(1)!r} differs from pyproject version {expected!r}")


def verify_release_manifest(root: Path) -> None:
    spec = (root / "packaging" / "progress_r_inspector.spec").read_text(encoding="utf-8")
    installer = (root / "packaging" / "installer.iss").read_text(encoding="utf-8")
    check_installer_fallback_version(installer, read_project_version(root / "pyproject.toml"))
    if ALLOWED_SPEC_DATA not in spec:
        raise ValueError("PyInstaller data manifest differs from the approved profile-only allowlist")
    if ALLOWED_SPEC_ICON not in spec:
        raise ValueError("PyInstaller spec does not embed the application icon")
    if ALLOWED_SPEC_VERSION not in spec:
        raise ValueError("PyInstaller spec does not embed the generated version resource")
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


def check_product_version(strings: Mapping[str, str], expected: str) -> None:
    """Fail unless FileVersion and ProductVersion both equal ``expected``."""
    for key in ("FileVersion", "ProductVersion"):
        actual = strings.get(key)
        if actual is None or actual == "":
            raise ValueError(f"executable has no {key} in its version resource")
        if actual != expected:
            raise ValueError(f"{key} {actual!r} differs from pyproject version {expected!r}")


def read_version_strings(path: Path) -> dict[str, str]:
    """Read the string table of the Windows version resource (read-only; the file is never run)."""
    if sys.platform != "win32":
        raise ValueError("reading the Windows version resource requires Windows")
    import ctypes
    from ctypes import wintypes

    version = ctypes.WinDLL("version")
    get_size = version.GetFileVersionInfoSizeW
    get_size.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
    get_size.restype = wintypes.DWORD
    get_info = version.GetFileVersionInfoW
    get_info.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    get_info.restype = wintypes.BOOL
    query = version.VerQueryValueW
    query.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.UINT)]
    query.restype = wintypes.BOOL

    unused = wintypes.DWORD(0)
    size = get_size(str(path), ctypes.byref(unused))
    if size == 0:
        raise ValueError(f"executable has no version resource: {path}")
    block = ctypes.create_string_buffer(size)
    if not get_info(str(path), 0, size, ctypes.cast(block, ctypes.c_void_p)):
        raise ValueError(f"cannot read version resource: {path}")
    pointer = ctypes.c_void_p()
    length = wintypes.UINT()
    if not query(ctypes.cast(block, ctypes.c_void_p), r"\VarFileInfo\Translation",
                 ctypes.byref(pointer), ctypes.byref(length)) or length.value < 4:
        raise ValueError("version resource has no translation table")
    language = ctypes.cast(pointer, ctypes.POINTER(ctypes.c_uint16 * 2)).contents
    table = f"{language[0]:04x}{language[1]:04x}"
    strings: dict[str, str] = {}
    for key in VERSION_KEYS:
        found = query(ctypes.cast(block, ctypes.c_void_p), rf"\StringFileInfo\{table}\{key}",
                      ctypes.byref(pointer), ctypes.byref(length))
        if found and length.value > 1:
            strings[key] = ctypes.wstring_at(pointer.value, length.value - 1)
    return strings


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Verify release manifest and generated artifacts.")
    parser.add_argument("--artifact", action="append", type=Path, default=[])
    parser.add_argument("--product-exe", action="append", type=Path, default=[],
                        help="executable whose version resource must match pyproject.toml")
    arguments = parser.parse_args()
    try:
        verify_release_manifest(root)
        for artifact in arguments.artifact:
            verify_release_artifact(artifact)
        version = read_project_version(root / "pyproject.toml") if arguments.product_exe else None
        for executable in arguments.product_exe:
            verify_release_artifact(executable)
            check_product_version(read_version_strings(executable), version)
    except (OSError, ValueError) as error:
        print(f"Release manifest check failed: {error}", file=sys.stderr)
        return 1
    print("Release manifest verified: profile-only PyInstaller data; executable-only installer input.")
    for artifact in arguments.artifact:
        print(f"Release artifact verified: {artifact}")
    for executable in arguments.product_exe:
        print(f"Product version verified: {executable} = {version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
