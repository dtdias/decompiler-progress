from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class PackagingTests(unittest.TestCase):
    def test_release_manifest_is_allowlisted(self) -> None:
        root = Path(__file__).resolve().parent.parent
        result = subprocess.run(
            [sys.executable, "packaging/verify_release.py"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("Release manifest verified", result.stdout)

    def test_release_artifact_must_exist_and_be_nonempty(self) -> None:
        root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as temporary_directory:
            artifact = Path(temporary_directory) / "progress-r-inspector.exe"
            artifact.write_bytes(b"MZ")
            result = subprocess.run(
                [sys.executable, "packaging/verify_release.py", "--artifact", str(artifact)],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertIn(f"Release artifact verified: {artifact}", result.stdout)

            artifact.write_bytes(b"")
            result = subprocess.run(
                [sys.executable, "packaging/verify_release.py", "--artifact", str(artifact)],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(0, result.returncode)
            self.assertIn("release artifact is empty", result.stderr)
