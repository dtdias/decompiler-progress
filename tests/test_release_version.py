"""Release version: one source (pyproject.toml), rendered into the PyInstaller resource and checked on the exe."""

import ast
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging"
if str(PACKAGING) not in sys.path:
    sys.path.insert(0, str(PACKAGING))

import verify_release  # noqa: E402
import version_info  # noqa: E402


class VersionResourceTests(unittest.TestCase):
    def test_pyproject_version_is_the_single_semver_source(self) -> None:
        with (ROOT / "pyproject.toml").open("rb") as stream:
            declared = tomllib.load(stream)["project"]["version"]
        self.assertEqual(declared, version_info.read_project_version(ROOT / "pyproject.toml"))

    def test_gui_about_text_uses_pyproject_version(self) -> None:
        declared = version_info.read_project_version(ROOT / "pyproject.toml")
        source = (ROOT / "src" / "progress_decompiler" / "gui" / "main_window.py").read_text(encoding="utf-8")
        self.assertIn(f'"Progress R Inspector v{declared}\\n\\n"', source)

    def test_rejects_non_semver_pyproject_version(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            pyproject = Path(temporary_directory) / "pyproject.toml"
            pyproject.write_text('[project]\nname = "x"\nversion = "0.5"\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "MAJOR.MINOR.PATCH"):
                version_info.read_project_version(pyproject)

    def test_rendered_resource_is_valid_python_with_version_strings(self) -> None:
        text = version_info.render_version_file("0.5.1")
        tree = ast.parse(text)
        self.assertEqual(1, len(tree.body))
        self.assertIn("filevers=(0, 5, 1, 0)", text)
        self.assertIn("prodvers=(0, 5, 1, 0)", text)
        for fragment in (
            "StringStruct('FileVersion', '0.5.1')",
            "StringStruct('ProductVersion', '0.5.1')",
            "StringStruct('ProductName', 'Progress R Inspector')",
            "StringStruct('CompanyName', 'Progress R Inspector')",
            "StringStruct('FileDescription', 'Progress R Inspector: structural inspector",
            "StringStruct('OriginalFilename', 'progress-r-inspector.exe')",
        ):
            self.assertIn(fragment, text)

    def test_render_rejects_non_semver_version(self) -> None:
        with self.assertRaises(ValueError):
            version_info.render_version_file("0.5.1rc1")


class InstallerFallbackVersionTests(unittest.TestCase):
    def test_matching_fallback_passes(self) -> None:
        verify_release.check_installer_fallback_version('#define AppVersion "0.5.1"\r\n', "0.5.1")

    def test_mismatched_fallback_fails_closed(self) -> None:
        with self.assertRaisesRegex(ValueError, "AppVersion '0.4.0' differs"):
            verify_release.check_installer_fallback_version('#define AppVersion "0.4.0"\n', "0.5.1")

    def test_missing_fallback_fails_closed(self) -> None:
        with self.assertRaisesRegex(ValueError, "no #define AppVersion"):
            verify_release.check_installer_fallback_version("[Setup]\n", "0.5.1")

    def test_repository_installer_matches_pyproject(self) -> None:
        installer = (ROOT / "packaging" / "installer.iss").read_text(encoding="utf-8")
        verify_release.check_installer_fallback_version(
            installer, version_info.read_project_version(ROOT / "pyproject.toml")
        )


class ProductVersionCheckTests(unittest.TestCase):
    def test_matching_versions_pass(self) -> None:
        verify_release.check_product_version({"FileVersion": "0.5.1", "ProductVersion": "0.5.1"}, "0.5.1")

    def test_product_version_mismatch_fails(self) -> None:
        with self.assertRaisesRegex(ValueError, "ProductVersion '0.4.0' differs"):
            verify_release.check_product_version({"FileVersion": "0.5.1", "ProductVersion": "0.4.0"}, "0.5.1")

    def test_file_version_mismatch_fails(self) -> None:
        with self.assertRaisesRegex(ValueError, "FileVersion"):
            verify_release.check_product_version({"FileVersion": "0.4.0", "ProductVersion": "0.5.1"}, "0.5.1")

    def test_missing_or_empty_product_version_fails(self) -> None:
        for strings in ({"FileVersion": "0.5.1"}, {"FileVersion": "0.5.1", "ProductVersion": ""}):
            with self.subTest(strings=strings), self.assertRaisesRegex(ValueError, "ProductVersion"):
                verify_release.check_product_version(strings, "0.5.1")

    def test_version_reader_rejects_file_without_version_resource(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            artifact = Path(temporary_directory) / "not-an-exe.txt"
            artifact.write_bytes(b"plain text, no version resource")
            if sys.platform != "win32":
                with self.assertRaisesRegex(ValueError, "requires Windows"):
                    verify_release.read_version_strings(artifact)
                return
            with self.assertRaisesRegex(ValueError, "no version resource"):
                verify_release.read_version_strings(artifact)

    @unittest.skipUnless(sys.platform == "win32", "Windows version resource API")
    def test_reads_version_resource_from_a_windows_executable(self) -> None:
        strings = verify_release.read_version_strings(Path(sys.executable))
        self.assertIn("ProductVersion", strings)
        self.assertTrue(strings["ProductVersion"])


if __name__ == "__main__":
    unittest.main()
