import json
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

from progress_decompiler.literal_hypothesis import (
    encode_positive_integer_little_endian,
    file_sha256,
    locate_candidate,
    profile_fingerprint,
    read_frozen_rule,
)


class LiteralHypothesisTests(unittest.TestCase):
    def test_positive_integer_codec_covers_low_and_high_octets(self) -> None:
        self.assertEqual(bytes.fromhex("6500"), encode_positive_integer_little_endian(101))
        self.assertEqual(bytes.fromhex("6600"), encode_positive_integer_little_endian(102))
        self.assertEqual(bytes.fromhex("0101"), encode_positive_integer_little_endian(257))
        self.assertEqual(bytes.fromhex("0102"), encode_positive_integer_little_endian(513))

    def test_locator_does_not_use_global_offset_or_value_search(self) -> None:
        rule = {
            "locator": {
                "before_hex": "41424344",
                "after_hex": "5758595a",
                "gap_length_bytes": 2,
            }
        }
        data = b"prefixABCD\x01\x02WXYZsuffix"

        self.assertEqual([(10, b"\x01\x02")], locate_candidate(data, rule))
        self.assertEqual(2, len(locate_candidate(b"ABCD\x01\x02WXYZABCD\x03\x04WXYZ", rule)))

    def test_frozen_profile_is_canonical_and_read_only(self) -> None:
        path = Path(__file__).parents[1] / "src" / "progress_decompiler" / "profiles" / "openedge_12_2_15_assign_integer_literal_v1.json"
        data = path.read_bytes()
        self.assertEqual(file_sha256(path), sha256(data).hexdigest())
        rule = read_frozen_rule(path, file_sha256(path))
        self.assertEqual("frozen-pre-holdout", rule["freeze_state"])
        self.assertEqual("0102", rule["preregistered_holdout"]["expected_hex"])
        self.assertEqual("6500", rule["derivation"]["cases"][0]["field_hex"])

    def test_profile_fingerprint_ignores_manifest_identity(self) -> None:
        base = {
            "openedge_version": "12.2.15",
            "executable_sha256": "a" * 64,
            "driver_sha256": "b" * 64,
            "flags": ["-b"],
            "platform": "test",
            "manifest_sha256": "one",
        }
        changed = {**base, "manifest_sha256": "two"}

        self.assertEqual(profile_fingerprint(base), profile_fingerprint(changed))
