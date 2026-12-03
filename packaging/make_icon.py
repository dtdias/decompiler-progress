"""Build the multi-resolution Windows icon from the committed PNG renditions (stdlib only).

The ``.ico`` is a deterministic container: same PNG bytes in, same ICO bytes out. Each
image is embedded as PNG (allowed by the ICO format for Vista+ and used by PyInstaller and
Inno Setup). Width/height byte is 0 for 256 px, as the format requires.

Outputs (both regenerated together, so the packaged copy can never drift):
  packaging/icon/progress-r-inspector.ico                 (PyInstaller + Inno Setup input)
  src/progress_decompiler/assets/progress-r-inspector.ico (shipped inside the app for QIcon)

``--check`` regenerates in memory and fails unless every output already matches byte-for-byte.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import struct
import sys


ROOT = Path(__file__).resolve().parent.parent
ICON_DIR = ROOT / "packaging" / "icon"
SIZES = (16, 24, 32, 48, 64, 128, 256)
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
DEFAULT_OUTPUTS = (
    ICON_DIR / "progress-r-inspector.ico",
    ROOT / "src" / "progress_decompiler" / "assets" / "progress-r-inspector.ico",
)


def png_path(size: int, directory: Path = ICON_DIR) -> Path:
    return directory / f"icon-{size}.png"


def read_png_size(data: bytes) -> tuple[int, int]:
    """Return (width, height) from the IHDR chunk; reject anything that is not 8-bit RGBA PNG."""
    if len(data) < 33 or data[:8] != PNG_SIGNATURE or data[12:16] != b"IHDR":
        raise ValueError("not a PNG file (missing signature or IHDR)")
    width, height = struct.unpack(">II", data[16:24])
    bit_depth, color_type = data[24], data[25]
    if bit_depth != 8 or color_type != 6:
        raise ValueError(f"PNG must be 8-bit RGBA, got bit depth {bit_depth} colour type {color_type}")
    return width, height


def build_ico(images: list[tuple[int, bytes]]) -> bytes:
    """Pack ``(size, png_bytes)`` pairs, in the given order, into an ICO with PNG payloads."""
    if not images:
        raise ValueError("at least one image is required")
    header = struct.pack("<HHH", 0, 1, len(images))
    entries = bytearray()
    payload = bytearray()
    offset = 6 + 16 * len(images)
    for size, data in images:
        width, height = read_png_size(data)
        if width != size or height != size:
            raise ValueError(f"PNG for size {size} is {width}x{height}")
        dimension = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dimension, dimension, 0, 0, 1, 32, len(data), offset)
        payload += data
        offset += len(data)
    return header + bytes(entries) + bytes(payload)


def generate(directory: Path = ICON_DIR) -> bytes:
    images = []
    for size in SIZES:
        path = png_path(size, directory)
        images.append((size, path.read_bytes()))
    return build_ico(images)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build or check progress-r-inspector.ico from the PNG renditions.")
    parser.add_argument("--check", action="store_true", help="fail unless every output already matches")
    parser.add_argument("--source", type=Path, default=ICON_DIR, help="directory with icon-<size>.png files")
    arguments = parser.parse_args(argv)
    try:
        data = generate(arguments.source)
        for output in DEFAULT_OUTPUTS:
            if arguments.check:
                if not output.is_file() or output.read_bytes() != data:
                    print(f"icon out of date: {output}", file=sys.stderr)
                    return 1
                print(f"icon up to date: {output}")
            else:
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(data)
                print(f"wrote {output} ({len(data)} bytes)")
    except (OSError, ValueError) as error:
        print(f"make_icon failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
