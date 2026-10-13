from pathlib import Path
import tempfile
import unittest

from progress_decompiler.detector import detect_r_code


class DetectorTests(unittest.TestCase):
    def test_unclassified_header_stays_unknown_with_observed_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "sample.r"
            path.write_bytes(b"R-CODE\x00\x01\x02")

            result = detect_r_code(path)

        self.assertEqual("unknown", result.family)
        self.assertEqual("unknown", result.version)
        self.assertEqual("unknown", result.codepage)
        self.assertEqual("unknown", result.confidence)
        self.assertEqual(1, len(result.evidence))
        self.assertEqual(0, result.evidence[0]["offset"])
        self.assertEqual("observed", result.evidence[0]["confidence"])
