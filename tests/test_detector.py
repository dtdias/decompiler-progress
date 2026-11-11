from pathlib import Path
import tempfile
import unittest

from progress_decompiler.detector import detect_r_code, load_detection_profiles


class DetectorTests(unittest.TestCase):
    def test_verified_profile_requires_exact_signature(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            registry = root / "profiles.json"
            registry.write_text(
                """{
  "format": "progress-r-detection-profiles-v1",
  "profiles": [{
    "profile_id": "fixture-v1",
    "family": "fixture",
    "version": "1.0",
    "codepage": "cp850",
    "offset": 2,
    "signature_hex": "aabb",
    "evidence_id": "fixture-evidence"
  }]
}""",
                encoding="utf-8",
            )
            path = root / "sample.r"
            path.write_bytes(b"\x00\x01\xaa\xbb\x02")

            result = detect_r_code(path, profiles=load_detection_profiles(registry))

        self.assertEqual("fixture", result.family)
        self.assertEqual("1.0", result.version)
        self.assertEqual("cp850", result.codepage)
        self.assertEqual("verified_profile", result.confidence)
        self.assertEqual("fixture-v1", result.evidence[1]["profile_id"])

    def test_ambiguous_profiles_stay_unknown(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "sample.r"
            path.write_bytes(b"FIXTURE")
            registry = Path(temporary_directory) / "profiles.json"
            registry.write_text(
                """{
  "format": "progress-r-detection-profiles-v1",
  "profiles": [
    {"profile_id": "one", "family": "a", "version": "1", "codepage": "cp850", "offset": 0, "signature_hex": "464958", "evidence_id": "one"},
    {"profile_id": "two", "family": "b", "version": "2", "codepage": "cp850", "offset": 0, "signature_hex": "464958", "evidence_id": "two"}
  ]
}""",
                encoding="utf-8",
            )

            result = detect_r_code(path, profiles=load_detection_profiles(registry))

        self.assertEqual("unknown", result.family)
        self.assertEqual("r_code_profile_ambiguous_v1", result.rule)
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
