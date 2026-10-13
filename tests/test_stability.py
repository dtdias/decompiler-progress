import unittest

from progress_decompiler.stability import (
    ByteSpan,
    analyze_case,
    derive_stable_case_deltas,
    observed_volatile_spans,
)


class StabilityTests(unittest.TestCase):
    def test_adjacent_volatility_is_coalesced_and_stable_bytes_remain(self) -> None:
        model, spans = observed_volatile_spans([b"abcde", b"abXYe", b"abZZe"])

        self.assertEqual("exact-offset", model)
        self.assertEqual([ByteSpan(2, 4)], spans)
        report = analyze_case("case", [b"abcde", b"abXYe", b"abZZe"])
        self.assertEqual(3, report["observed_stable_byte_count"])

    def test_variable_size_output_is_inconclusive(self) -> None:
        report = analyze_case("case", [b"abc", b"abcd"])

        self.assertEqual("inconclusive", report["coordinate_model"])
        self.assertEqual([], report["observed_volatile_spans"])

    def test_stable_delta_requires_all_cross_pairs_and_unique_anchors(self) -> None:
        left = [b"HEAD----TAIL", b"HEAD----TAIL", b"HEAD----TAIL"]
        right = [b"HEAD++++TAIL", b"HEAD++++TAIL", b"HEAD++++TAIL"]
        report = derive_stable_case_deltas(
            "control",
            left,
            "literal",
            right,
            [],
            [],
            changed_axis="literal",
            min_anchor_bytes=4,
        )

        self.assertEqual("observed", report["classification"])
        self.assertEqual(9, report["cross_pair_support"])
        self.assertEqual(1, len(report["candidates"]))
        self.assertEqual("unknown", report["candidates"][0]["interpretation"])

    def test_volatile_region_cannot_become_case_delta(self) -> None:
        left = [b"HEAD----TAIL", b"HEAD--X-TAIL", b"HEAD----TAIL"]
        right = [b"HEAD++++TAIL", b"HEAD++++TAIL", b"HEAD++++TAIL"]
        report = derive_stable_case_deltas(
            "control",
            left,
            "literal",
            right,
            [ByteSpan(4, 8)],
            [],
            changed_axis="literal",
        )

        self.assertEqual("no-surviving-candidate", report["classification"])
        self.assertEqual([], report["candidates"])
        self.assertEqual([], report["stable_delta_spans"])

    def test_volatile_bytes_are_masked_before_stable_delta(self) -> None:
        report = derive_stable_case_deltas(
            "left",
            [b"HEAD----ANCH----TAIL", b"HEADxxxxANCH----TAIL"],
            "right",
            [b"HEAD----ANCH++++TAIL", b"HEAD----ANCH++++TAIL"],
            [ByteSpan(4, 8)],
            [],
            changed_axis="literal",
        )

        self.assertEqual("observed", report["classification"])
        self.assertEqual(1, len(report["candidates"]))
        self.assertEqual(12, report["candidates"][0]["left_span"]["start"])
        self.assertEqual("anchored_candidate", report["stable_delta_spans"][0]["classification"])

    def test_repeated_individual_anchors_can_form_unique_pair(self) -> None:
        report = derive_stable_case_deltas(
            "left",
            [b"ABCD----ABCD----EFGH"] * 2,
            "right",
            [b"ABCD++++ABCD----EFGH"] * 2,
            [],
            [],
            changed_axis="literal",
        )

        self.assertEqual("no-surviving-candidate", report["classification"])
        self.assertEqual("stable_delta_span", report["stable_delta_spans"][0]["classification"])
        self.assertEqual("unique_pair", report["stable_delta_spans"][0]["anchor"]["status"])
        self.assertEqual("paired", report["stable_delta_spans"][0]["anchor"]["match_mode"])

    def test_cross_pair_disagreement_is_inconclusive(self) -> None:
        report = derive_stable_case_deltas(
            "control",
            [b"HEAD----TAIL", b"HEAD----TAIL"],
            "literal",
            [b"HEAD++++TAIL", b"HEAD====TAIL"],
            [],
            [],
            changed_axis="literal",
        )

        self.assertEqual("inconclusive", report["classification"])
        self.assertEqual("cross-pair-delta-not-identical", report["reason"])

    def test_min_anchor_bytes_is_enforced(self) -> None:
        report = derive_stable_case_deltas(
            "control",
            [b"HEAD----TAIL", b"HEAD----TAIL"],
            "literal",
            [b"HEAD++++TAIL", b"HEAD++++TAIL"],
            [],
            [],
            changed_axis="literal",
            min_anchor_bytes=64,
        )

        self.assertEqual("no-surviving-candidate", report["classification"])
        self.assertEqual("unanchored", report["stable_delta_spans"][0]["anchor"]["status"])
