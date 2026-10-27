from pathlib import Path
import subprocess
import sys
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
