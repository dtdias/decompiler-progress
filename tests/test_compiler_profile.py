"""Regression tests for the frozen controlled header observations."""

import unittest
try:
    from reference_corpus import requires_reference
except ImportError:  # imported as tests.<module>
    from tests.reference_corpus import requires_reference
from pathlib import Path

from progress_decompiler.compiler_profile import RULE_SHA256, classify_compiler_header
from progress_decompiler.corpus import inspect_corpus
from progress_decompiler.report import build_inspection_report


class CompilerProfileTests(unittest.TestCase):
    def test_frozen_signatures_and_truncation(self):
        self.assertEqual(RULE_SHA256, "01426ba1f7b45b42f593080c07282a77fd98e59de1553f0ee2f26e4ade87f982")
        for signature, expected in (("0c020f", "12.2"), ("0b070a", "11.7"),
                                    ("0b0604", "11.6"), ("ffffff", "unknown")):
            with self.subTest(signature=signature):
                result = classify_compiler_header(bytes(16) + bytes.fromhex(signature))
                self.assertEqual(result["profile"], expected)
                self.assertEqual(result["provenance"]["offset"], 16)
                self.assertEqual(result["provenance"]["length"], 3)
        self.assertEqual(classify_compiler_header(bytes(18))["profile"], "unknown")

    @requires_reference("matador.r")
    def test_real_corpus_signature_distribution(self):
        root = Path(__file__).resolve().parents[1] / "referencias"
        files = list(root.rglob("*.r"))
        self.assertEqual(len(files), 445)
        self.assertTrue(all(classify_compiler_header(p.read_bytes())["profile"] == "12.2"
                            for p in files))

    @requires_reference("matador.r")
    def test_reports_propagate_the_observed_signature(self):
        root = Path(__file__).resolve().parents[1] / "referencias"
        report = build_inspection_report(root / "matador.r")
        self.assertEqual(report["compiler_header_profile"]["profile"], "12.2")
        corpus = inspect_corpus(root)
        self.assertEqual(corpus["compiler_header_profiles"]["counts"], {"12.2": 445})
        self.assertEqual(corpus["compiler_header_profiles"]["paired_counts"], {"12.2": 170})
