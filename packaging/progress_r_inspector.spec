# PyInstaller build specification for the metadata-only desktop MVP.

from pathlib import Path

ROOT = Path(SPECPATH).parent

a = Analysis(
    [str(ROOT / "packaging" / "desktop_entry.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[(str(ROOT / "src" / "progress_decompiler" / "profiles"), "progress_decompiler/profiles"), (str(ROOT / "src" / "progress_decompiler" / "assets" / "progress-r-inspector.ico"), "progress_decompiler/assets")],
    hiddenimports=["PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="progress-r-inspector",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon=str(ROOT / "packaging" / "icon" / "progress-r-inspector.ico"),
    version=str(ROOT / "build" / "version-info.txt"),
)
