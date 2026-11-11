"""Decoder and generator tests for the ASSIGN-literal family.

Synthetic R-code is built from the frozen rules themselves, so these tests prove the decoder reads
exactly what the rules say and refuses everything else. Tests that need the retained evidence outside
git (``Documents/progress-r-evidence``) skip when it is absent.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import random
import struct
import unittest
from unittest.mock import patch

from progress_decompiler import assign_decoder as decoder
from progress_decompiler import assign_generator as generator
from progress_decompiler.assign_rules import RULES
from progress_decompiler.encoding import encode_cp850
from progress_decompiler.opcode_stride import DECLARED_VARIABLES

try:  # works under both `unittest discover -s tests` and `unittest tests.test_assign_decoder`
    from assign_fixture import EVIDENCE, _REGISTRY, _fake_ranges, build
except ImportError:  # pragma: no cover
    from tests.assign_fixture import EVIDENCE, _REGISTRY, _fake_ranges, build


class SyntheticCase(unittest.TestCase):
    def setUp(self) -> None:
        for target, replacement in (
            ("progress_decompiler.assign_decoder.parse_segments_from_bytes", lambda data: data),
            ("progress_decompiler.assign_decoder.verified_segment_ranges", _fake_ranges),
        ):
            active = patch(target, replacement)
            active.start()
            self.addCleanup(active.stop)

    def decode(self, profile: str, statements: list[tuple[int, int]], **options):
        return decoder.decode_assign_literals(build(profile, statements, **options))


class DecodeTests(SyntheticCase):
    def test_both_profiles_round_trip_statements_names_and_provenance(self) -> None:
        statements = [(9, 0), (2, 1), (12, 2147483647), (2, 65536), (5, 255)]
        for profile in ("normal", "min-size"):
            result = self.decode(profile, statements)
            self.assertEqual("decoded", result.status, (profile, result.reason, result.checks))
            program = result.program
            self.assertEqual(profile, program.profile)
            self.assertEqual(5, program.count)
            self.assertEqual(DECLARED_VARIABLES, program.variables)
            self.assertEqual(
                [(DECLARED_VARIABLES[n - 1], literal) for n, literal in statements],
                [(s.variable, s.literal) for s in program.statements],
            )
            self.assertEqual(sorted({name for name, _ in ((s.variable, 0) for s in program.statements)}), sorted(set(s.variable for s in program.statements)))
            for statement in program.statements:
                self.assertEqual("verified-rule", statement.literal_provenance.confidence)
                self.assertEqual(4, statement.literal_provenance.length)
                self.assertGreater(statement.target_provenance.offset, 0)
            self.assertEqual({"stride": RULES[profile]["stride_rule_sha256"], "target": RULES[profile]["target_rule_sha256"]}, program.rule_hashes)

    def test_procedure_names_recover_original_case_from_tokens_in_both_profiles(self) -> None:
        for profile in ("normal", "min-size"):
            program = self.decode(profile, [(1, 1), (2, 2)]).program
            self.assertEqual(["FixedExperimentControl", "StrideProbe"], [p.name for p in program.procedures], profile)
            self.assertEqual({"case-token"}, {p.name_source for p in program.procedures})

    def test_without_a_case_token_the_upper_case_table_name_is_used_and_labelled(self) -> None:
        for profile in ("normal", "min-size"):
            program = self.decode(profile, [(1, 1), (2, 2)], case_tokens=None, proc_records=()).program
            self.assertEqual(["FIXEDEXPERIMENTCONTROL", "STRIDEPROBE"], [p.name for p in program.procedures])
            self.assertEqual({"string-table"}, {p.name_source for p in program.procedures})

    def test_variable_names_come_from_the_bytes_not_from_the_rules(self) -> None:
        names = tuple(f"v{index:010d}"[:11] for index in range(12))
        result = self.decode("min-size", [(3, 5), (1, 6)], names=names)
        self.assertEqual("decoded", result.status, result.reason)
        self.assertEqual((names[2], names[0]), tuple(s.variable for s in result.program.statements))

    def test_supported_count_domain_is_per_profile(self) -> None:
        for profile, low in (("normal", 2), ("min-size", 1)):
            self.assertEqual("decoded", self.decode(profile, [(1, 1)] * low).status)
            self.assertEqual("decoded", self.decode(profile, [(1, 1)] * 19).status)
        self.assertEqual("unknown", self.decode("normal", [(1, 1)]).status)
        for profile in ("normal", "min-size"):
            self.assertEqual("unknown", self.decode(profile, []).status)
            self.assertEqual("unknown", self.decode(profile, [(1, 1)] * 20).status)


class RefusalTests(SyntheticCase):
    def refused(self, data: bytes, fragment: str) -> None:
        result = decoder.decode_assign_literals(data)
        self.assertEqual("unknown", result.status)
        self.assertIn(fragment, result.reason)

    def test_counter_or_size_disagreement_is_refused(self) -> None:
        for profile in ("normal", "min-size"):
            data = bytearray(build(profile, [(1, 1), (2, 2), (3, 3)]))
            counter = RULES[profile]["counters"][0]
            ranges = _REGISTRY[len(data)]
            data[ranges[counter["range_id"]][0] + counter["position"]] += 1
            self.refused(bytes(data), "do not agree")

    def test_tail_must_be_one_non_nul_byte_then_the_profile_padding(self) -> None:
        for profile, tail in (("normal", 7), ("min-size", 1)):
            data = build(profile, [(1, 1), (2, 2), (3, 3)])
            self.assertEqual("decoded", decoder.decode_assign_literals(data).status)
            ranges = _REGISTRY[len(data)]
            for mutated in (
                data[:-1],  # one byte of padding lost
                data + b"\x00",  # extra padding (needs its own registry entry)
                data[:-tail - 1] + b"\x00" * (tail + 1),  # tail byte is NUL: too many NULs
            ):
                _REGISTRY[len(mutated)] = ranges
                self.refused(mutated, "file tail")
            for cut in range(1, tail + 2):
                short = data[:-cut]
                _REGISTRY[len(short)] = ranges
                self.assertEqual("unknown", decoder.decode_assign_literals(short).status, (profile, cut))

    def test_a_changed_segment_size_is_refused(self) -> None:
        data = build("min-size", [(1, 1), (2, 2), (3, 3)])
        _REGISTRY[len(data)] = {**_REGISTRY[len(data)], "fixed:debug": (1400, 72)}
        self.refused(data, "do not agree")

    def test_frame_template_violation_is_refused_with_its_location(self) -> None:
        for profile in ("normal", "min-size"):
            statements = [(1, 11), (2, 22), (3, 33)]
            data = bytearray(build(profile, statements))
            frames = RULES[profile]["frames"]
            ranges = _REGISTRY[len(data)]
            newest = ranges[frames["anchor"]["range_id"]][0] + frames["anchor"]["relative_offset"]
            data[newest - frames["window_lead"] + 9] = 0x77
            result = decoder.decode_assign_literals(bytes(data))
            self.assertEqual("unknown", result.status)
            self.assertIn("frozen template", result.reason)
            self.assertEqual((3, 9, 0x77, 4), (result.checks["statement"], result.checks["offset"], result.checks["observed"], result.checks["expected"]))

    def test_negative_and_wide_literals_are_outside_the_proven_domain(self) -> None:
        for profile in ("normal", "min-size"):
            self.refused(build(profile, [(1, 1), (2, -2), (3, 3)]), "negative literal")

    def test_target_ids_must_agree_and_name_a_declared_variable(self) -> None:
        for profile in ("normal", "min-size"):
            statements = [(1, 1), (2, 2), (3, 3)]
            data = bytearray(build(profile, statements))
            targets = RULES[profile]["targets"]
            ranges = _REGISTRY[len(data)]
            offset, size = ranges[targets["anchor"]["range_id"]]
            base = offset + (size if targets["anchor"]["edge"] == "end" else 0) + targets["anchor"]["relative_offset"]
            second = bytearray(data)
            second[base + targets["record_offsets"][1]] += 1
            self.refused(bytes(second), "disagree")
            out_of_range = bytearray(data)
            for record_offset in targets["record_offsets"]:
                out_of_range[base + record_offset] = 14 + targets["id_constant"]
            self.refused(bytes(out_of_range), "not a declared variable")

    def test_alternative_target_anchors_must_agree_in_the_normal_profile(self) -> None:
        data = build("normal", [(1, 1), (2, 2)])
        alternative = RULES["normal"]["targets"]["anchor_alternatives"][0]
        shifted = {**_REGISTRY[len(data)]}
        offset, size = shifted[alternative["range_id"]]
        shifted[alternative["range_id"]] = (offset, size)  # unchanged range, shifted rule below
        with patch.dict(RULES["normal"]["targets"], {"anchor_alternatives": [{**alternative, "relative_offset": alternative["relative_offset"] + 1}]}):
            self.refused(data, "alternative target anchors disagree")

    def test_string_table_problems_are_refused(self) -> None:
        for profile in ("normal", "min-size"):
            statements = [(1, 1), (2, 2)]
            self.refused(build(profile, statements, names=DECLARED_VARIABLES[:11]), "declared variable names")
            self.refused(build(profile, statements, names=(*DECLARED_VARIABLES[:11], DECLARED_VARIABLES[0])), "declared variable names")
            self.refused(build(profile, statements, procedures=("ONLYONE",)), "procedure names")
            self.refused(build(profile, statements, procedures=("A", "B", "C")), "procedure names")
            data = build(profile, statements).replace(b"TXS\x00", b"TXT\x00")
            self.refused(data, "TXS marker")

    def test_proc_records_must_match_the_string_table_in_the_normal_profile(self) -> None:
        self.refused(build("normal", [(1, 1), (2, 2)], proc_records=("Other", "Names")), "disagree")
        self.refused(build("normal", [(1, 1), (2, 2)], proc_records=("StrideProbe",)), "disagree")
        self.refused(
            build("normal", [(1, 1), (2, 2)], case_tokens=("FixedExperimentControl", "strideprobe")),
            "spelling is not stored",
        )

    def test_conflicting_letter_case_for_one_procedure_is_refused(self) -> None:
        for profile in ("normal", "min-size"):
            data = build(profile, [(1, 1), (2, 2)], case_tokens=("FixedExperimentControl", "StrideProbe", "strideProbe"), proc_records=())
            self.refused(data, "conflicting letter case")

    def test_unsupported_range_sets_and_unparseable_files_are_refused(self) -> None:
        data = build("min-size", [(1, 1)])
        _REGISTRY[len(data)] = {k: v for k, v in _REGISTRY[len(data)].items() if k != "fixed:text"}
        self.refused(data, "differ from the supported family")
        self.refused(b"\x00" * 50, "segments not admitted")

    def test_truncation_is_refused_and_random_corruption_never_raises(self) -> None:
        data = build("normal", [(4, 100), (4, 99999), (11, 5)])
        for cut in (0, 1, 64, 912, len(data) // 2, len(data) - 1):
            self.assertEqual("unknown", decoder.decode_assign_literals(data[:cut]).status, cut)
        generator_ = random.Random(7)
        for _ in range(300):
            mutated = bytearray(data)
            mutated[generator_.randrange(len(mutated))] ^= generator_.randrange(1, 256)
            decoder.decode_assign_literals(bytes(mutated))  # must not raise; any status is acceptable

    def test_result_invariant_prevents_inconsistent_values(self) -> None:
        with self.assertRaises(ValueError):
            decoder.DecodeResult("decoded", None)
        with self.assertRaises(ValueError):
            decoder.DecodeResult("unknown", self.decode("min-size", [(1, 1)]).program)


class GeneratorTests(SyntheticCase):
    def test_output_is_exact_crlf_text_from_the_program_only(self) -> None:
        program = self.decode("normal", [(3, 7), (1, 0)]).program
        text = generator.generate_source(program)
        expected = (
            f"{generator.LEADING_COMMENT}\r\n"
            + "".join(f"DEFINE VARIABLE {name} AS INTEGER NO-UNDO.\r\n" for name in DECLARED_VARIABLES)
            + "PROCEDURE FixedExperimentControl:\r\n  RETURN.\r\nEND PROCEDURE.\r\n"
            + "PROCEDURE StrideProbe:\r\n  ASSIGN sampleVal03 = 7.\r\n  ASSIGN sampleVal01 = 0.\r\nEND PROCEDURE.\r\n"
        )
        self.assertEqual(expected, text)
        self.assertEqual(text, encode_cp850(text).decode("cp850"))

    def test_the_generator_uses_exactly_the_names_the_program_carries(self) -> None:
        text = generator.generate_source(self.decode("min-size", [(1, 1)], case_tokens=None).program)
        self.assertIn("PROCEDURE FIXEDEXPERIMENTCONTROL:", text)
        self.assertIn("PROCEDURE STRIDEPROBE:", text)

    def test_generator_refuses_a_program_outside_its_template(self) -> None:
        program = self.decode("normal", [(1, 1), (2, 2)]).program
        broken = decoder.DecodedProgram(
            program.profile, program.count, program.variables, program.variable_provenance,
            program.procedures[:1], program.statements, program.rule_hashes,
        )
        with self.assertRaises(ValueError):
            generator.generate_source(broken)

    def test_the_generator_module_never_touches_files_or_manifests(self) -> None:
        import ast

        tree = ast.parse(Path(generator.__file__).read_text(encoding="utf-8"))
        imports = {
            (node.module or "", node.level) if isinstance(node, ast.ImportFrom) else ("import", 0)
            for node in ast.walk(tree)
            if isinstance(node, (ast.Import, ast.ImportFrom))
        }
        self.assertEqual({("__future__", 0), ("assign_decoder", 1)}, imports)
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        attributes = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        self.assertFalse(names & {"open", "Path", "exec", "eval", "compile", "__import__"})
        self.assertFalse(attributes & {"read_text", "read_bytes", "write_text", "write_bytes", "open"})


class CliTests(SyntheticCase):
    def run_cli(self, root: Path, *arguments: str) -> int:
        import io
        import sys
        from contextlib import redirect_stdout

        from progress_decompiler import cli

        self.output = io.StringIO()
        with patch.object(sys, "argv", ["progress-decompiler", *arguments, "--corpus", str(root / "referencias")]), redirect_stdout(self.output):
            return cli.main()

    def test_reconstruction_writes_exact_cp850_and_refuses_everything_else(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            good = root / "good.r"
            good.write_bytes(build("min-size", [(3, 7), (1, 0)]))
            target = root / "out" / "good.p"
            self.assertEqual(0, self.run_cli(root, "--reconstruct-assign-literals", str(good), "--output", str(target)))
            expected = generator.generate_source(decoder.decode_assign_literals(good.read_bytes()).program)
            self.assertEqual(encode_cp850(expected), target.read_bytes())
            self.assertIn("family-validated", self.output.getvalue())
            self.assertIn("was not recompiled", self.output.getvalue())
            with self.assertRaises(SystemExit):  # never overwrite
                self.run_cli(root, "--reconstruct-assign-literals", str(good), "--output", str(target))
            self.assertEqual(encode_cp850(expected), target.read_bytes())

            foreign = root / "foreign.r"
            foreign.write_bytes(b"not r-code at all")
            refused = root / "out" / "refused.p"
            self.assertEqual(1, self.run_cli(root, "--reconstruct-assign-literals", str(foreign), "--output", str(refused)))
            self.assertFalse(refused.exists())
            self.assertIn("Refused", self.output.getvalue())

            with self.assertRaises(SystemExit):  # --output is mandatory
                self.run_cli(root, "--reconstruct-assign-literals", str(good))
            with self.assertRaises(SystemExit):  # never inside the reference corpus
                self.run_cli(root, "--reconstruct-assign-literals", str(good), "--output", str(root / "referencias" / "x.p"))
            with self.assertRaises(SystemExit):
                self.run_cli(root, "--reconstruct-assign-literals", str(root / "missing.r"), "--output", str(root / "out" / "m.p"))


class RulesTests(unittest.TestCase):
    @unittest.skipUnless(EVIDENCE.is_dir(), "retained evidence not available")
    def test_embedded_rules_match_the_frozen_evidence_files(self) -> None:
        from hashlib import sha256

        for profile in ("normal", "min-size"):
            stride_path = EVIDENCE / f"stride-rule-{profile}-v1.json"
            target_path = EVIDENCE / f"target-rule-{profile}-v1.json"
            stride = json.loads(stride_path.read_text(encoding="utf-8"))
            target = json.loads(target_path.read_text(encoding="utf-8"))
            embedded = RULES[profile]
            self.assertEqual(sha256(stride_path.read_bytes()).hexdigest(), embedded["stride_rule_sha256"])
            self.assertEqual(sha256(target_path.read_bytes()).hexdigest(), embedded["target_rule_sha256"])
            self.assertEqual(stride["counters"], embedded["counters"])
            self.assertEqual(stride["frames"]["stride"], embedded["frames"]["stride"])
            self.assertEqual(
                [(t["offset"], t["invariant"]) for t in stride["frames"]["literal_template"]],
                [tuple(pair) for pair in embedded["frames"]["literal_template"]],
            )
            for range_id, model in embedded["growth"].items():
                frozen = stride["growth"]["count-literal"][range_id]
                self.assertEqual({k: frozen[k] for k in model}, model)
            self.assertEqual(target["stride"], embedded["targets"]["stride"])
            self.assertEqual(target["record_offsets"], embedded["targets"]["record_offsets"])
            self.assertEqual(target["id_encoding"]["constant"], embedded["targets"]["id_constant"])

    def test_known_frozen_rule_hashes(self) -> None:
        self.assertEqual("03dec0d17e12edcca87e19d4491ea7b32d9055f13f1e7e8229d6f9eb398b8932", RULES["normal"]["stride_rule_sha256"])
        self.assertEqual("35225d4c9cd74d8af72caff89f63340b4869c1705f9e8f54817219319dc5bd12", RULES["min-size"]["stride_rule_sha256"])
        self.assertEqual("852df461ac8bb166baea325fb11c02e3f56b136f2483e42a380a1cbc02ce2d17", RULES["normal"]["target_rule_sha256"])
        self.assertEqual("28ac27584bcddb04a7764b518136f7b73e9ae35d69363c3fc6ef277e0962be34", RULES["min-size"]["target_rule_sha256"])


@unittest.skipUnless(EVIDENCE.is_dir(), "retained evidence not available")
class EvidenceRegressionTests(unittest.TestCase):
    def test_every_retained_compile_decodes_to_its_manifest_or_is_refused(self) -> None:
        import re

        statement = re.compile(r"^ASSIGN (\w+) = (-?\d+)\.$")
        checked = 0
        for directory in sorted(path for path in EVIDENCE.iterdir() if path.is_dir() and (path / "report.json").exists()):
            if not ("stride-" in directory.name or "target-holdout" in directory.name):
                continue
            report = json.loads((directory / "report.json").read_text(encoding="utf-8"))
            low = 2 if "-normal" in directory.name else 1
            for entry in report["manifest"]["cases"]:
                parsed = [statement.match(text) for text in entry["statements"]]
                supported = (
                    all(parsed)
                    and low <= len(parsed) <= decoder.MAX_COUNT
                    and all(int(m.group(2)) >= 0 for m in parsed)
                )
                for run in report["cells"][entry["case_id"]]:
                    data = (directory / run["artifacts"]["r_code"]["path"]).read_bytes()
                    result = decoder.decode_assign_literals(data)
                    checked += 1
                    if supported:
                        self.assertEqual("decoded", result.status, (directory.name, entry["case_id"], result.reason))
                        self.assertEqual(
                            [(m.group(1), int(m.group(2))) for m in parsed],
                            [(s.variable, s.literal) for s in result.program.statements],
                            (directory.name, entry["case_id"]),
                        )
                    else:
                        self.assertEqual("unknown", result.status, (directory.name, entry["case_id"], entry["statements"][:1]))
        self.assertGreater(checked, 300)


if __name__ == "__main__":
    unittest.main()
