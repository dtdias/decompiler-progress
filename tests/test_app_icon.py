"""Application icon: ICO container structure, generator determinism, packaging wiring, window icon."""

import importlib.util
import os
from pathlib import Path
import struct
import subprocess
import sys
import unittest


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
ICON_DIR = ROOT / "packaging" / "icon"
SIZES = (16, 24, 32, 48, 64, 128, 256)
PACKAGED_ICO = ROOT / "src" / "progress_decompiler" / "assets" / "progress-r-inspector.ico"
BUILD_ICO = ICON_DIR / "progress-r-inspector.ico"

try:
    from PySide6.QtWidgets import QApplication

    PYSIDE6_AVAILABLE = True
except ImportError:
    PYSIDE6_AVAILABLE = False


def _load_make_icon():
    spec = importlib.util.spec_from_file_location("make_icon", ROOT / "packaging" / "make_icon.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def parse_ico(data: bytes) -> list[dict]:
    """Parse ICONDIR and every ICONDIRENTRY; return one dict per embedded image."""
    reserved, kind, count = struct.unpack("<HHH", data[:6])
    if (reserved, kind) != (0, 1):
        raise AssertionError(f"not an icon: reserved={reserved} type={kind}")
    images = []
    for index in range(count):
        entry = data[6 + 16 * index: 6 + 16 * (index + 1)]
        width, height, colors, reserved_byte, planes, bits, size, offset = struct.unpack("<BBBBHHII", entry)
        images.append({
            "width": width or 256,
            "height": height or 256,
            "width_byte": width,
            "height_byte": height,
            "colors": colors,
            "reserved": reserved_byte,
            "planes": planes,
            "bits": bits,
            "size": size,
            "offset": offset,
            "payload": data[offset: offset + size],
        })
    return images


class IconGeneratorTests(unittest.TestCase):
    def test_ico_structure_matches_pngs_byte_for_byte(self) -> None:
        make_icon = _load_make_icon()
        data = BUILD_ICO.read_bytes()
        images = parse_ico(data)

        self.assertEqual(len(SIZES), len(images))
        self.assertEqual([s for s in SIZES], [img["width"] for img in images])
        self.assertEqual([s for s in SIZES], [img["height"] for img in images])
        expected_offset = 6 + 16 * len(SIZES)
        for size, image in zip(SIZES, images):
            png = (ICON_DIR / f"icon-{size}.png").read_bytes()
            self.assertEqual(png, image["payload"], f"embedded PNG for {size}px differs from icon-{size}.png")
            self.assertEqual(len(png), image["size"])
            self.assertEqual(expected_offset, image["offset"])
            self.assertEqual(make_icon.read_png_size(png), (size, size))
            self.assertEqual((1, 32, 0, 0), (image["planes"], image["bits"], image["colors"], image["reserved"]))
            expected_dim_byte = 0 if size == 256 else size
            self.assertEqual((expected_dim_byte, expected_dim_byte),
                             (image["width_byte"], image["height_byte"]))
            expected_offset += len(png)
        self.assertEqual(expected_offset, len(data), "no trailing bytes after the last image")

    def test_generator_is_deterministic_and_matches_committed_outputs(self) -> None:
        make_icon = _load_make_icon()
        first = make_icon.generate()
        second = make_icon.generate()
        self.assertEqual(first, second)
        self.assertEqual(first, BUILD_ICO.read_bytes())
        self.assertEqual(first, PACKAGED_ICO.read_bytes())

    def test_build_rejects_wrong_size_and_non_rgba_png(self) -> None:
        make_icon = _load_make_icon()
        png_16 = (ICON_DIR / "icon-16.png").read_bytes()
        with self.assertRaises(ValueError):
            make_icon.build_ico([(32, png_16)])
        with self.assertRaises(ValueError):
            make_icon.read_png_size(b"not a png")
        rgb_header = bytearray(png_16)
        rgb_header[25] = 2  # colour type RGB, not RGBA
        with self.assertRaises(ValueError):
            make_icon.read_png_size(bytes(rgb_header))

    def test_check_mode_passes_for_committed_icons(self) -> None:
        result = subprocess.run(
            [sys.executable, "packaging/make_icon.py", "--check"],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn(f"icon up to date: {PACKAGED_ICO}", result.stdout)


class IconPackagingWiringTests(unittest.TestCase):
    def test_spec_and_installer_reference_the_icon(self) -> None:
        spec = (ROOT / "packaging" / "progress_r_inspector.spec").read_text(encoding="utf-8")
        installer = (ROOT / "packaging" / "installer.iss").read_text(encoding="utf-8")
        self.assertIn('icon=str(ROOT / "packaging" / "icon" / "progress-r-inspector.ico")', spec)
        self.assertIn("progress-r-inspector.ico", spec)
        self.assertIn(r"SetupIconFile=icon\progress-r-inspector.ico", installer)
        self.assertIn("UninstallDisplayIcon={app}\\{#AppExeName}", installer)

    def test_release_manifest_allows_only_the_icon_asset(self) -> None:
        spec = (ROOT / "packaging" / "progress_r_inspector.spec").read_text(encoding="utf-8")
        data_line = next(line for line in spec.splitlines() if line.strip().startswith("datas="))
        self.assertEqual(2, data_line.count("(str(ROOT"))
        self.assertIn("progress_decompiler/assets", data_line)


@unittest.skipUnless(PYSIDE6_AVAILABLE, "PySide6 extra is not installed")
class WindowIconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])

    def test_packaged_icon_loads_as_non_null_qicon(self) -> None:
        from progress_decompiler.gui.app_icon import app_icon_path, load_app_icon

        self.assertTrue(app_icon_path().is_file())
        icon = load_app_icon()
        self.assertFalse(icon.isNull())
        self.assertGreater(len(icon.availableSizes()), 0)

    def test_main_window_has_non_null_icon(self) -> None:
        import tempfile
        from progress_decompiler.config import AppConfig, ConfigLoadResult
        from progress_decompiler.gui.main_window import MainWindow

        with tempfile.TemporaryDirectory() as temporary_directory:
            config = ConfigLoadResult(
                AppConfig.defaults(Path(temporary_directory) / "install"),
                Path(temporary_directory) / "config.json",
            )
            window = MainWindow(config)
            try:
                self.assertFalse(window.windowIcon().isNull())
            finally:
                window.close()


if __name__ == "__main__":
    unittest.main()
