"""The corpus guard skips only when a reference file is missing and never hides a present one."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

try:
    from reference_corpus import requires_reference
    import reference_corpus
except ImportError:  # imported as tests.<module>
    from tests.reference_corpus import requires_reference
    from tests import reference_corpus


class ReferenceCorpusGuardTests(unittest.TestCase):
    def test_missing_reference_is_skipped_with_clear_reason(self) -> None:
        # Probe class is local so that discovery never collects it as a test of its own.
        class Probe(unittest.TestCase):
            @requires_reference("absent-reference-file.r")
            def test_probe(self) -> None:
                self.fail("guard did not skip a missing reference file")

        result = unittest.TestResult()
        unittest.defaultTestLoader.loadTestsFromTestCase(Probe).run(result)
        self.assertEqual([], result.failures)
        self.assertEqual([], result.errors)
        self.assertEqual(1, len(result.skipped))
        self.assertIn("reference corpus absent", result.skipped[0][1])
        self.assertIn("absent-reference-file.r", result.skipped[0][1])

    def test_present_reference_is_not_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "present.r").write_bytes(b"x")
            with patch.object(reference_corpus, "REFERENCE_ROOT", root):
                guarded = requires_reference("present.r")(lambda: None)
        self.assertFalse(getattr(guarded, "__unittest_skip__", False))


if __name__ == "__main__":
    unittest.main()
