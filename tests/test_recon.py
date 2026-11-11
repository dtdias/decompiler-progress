"""Tests for the reconstruction harness, using a fake compiler that emits synthetic R-code."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from progress_decompiler import opcode_stride, openedge, recon
from progress_decompiler.opcode_stride import DECLARED_VARIABLES, Cell

try:
    from assign_fixture import _REGISTRY, _fake_ranges, build
except ImportError:  # pragma: no cover
    from tests.assign_fixture import _REGISTRY, _fake_ranges, build

ASSIGN = re.compile(r"^  ASSIGN (\w+) = (-?\d+)\.$")

# Sources of the first (partly failed) holdout round, frozen in recon-plan-v1.json. Round 2 must not reuse them.
ROUND1_SOURCE_SHA256 = (
    "a429d9f1aa1a467faea735e4c051a2bb75b74b4f828904712984d0d97a2a6984",  # gate-n2-zero-one
    "ccb158a307c80bda660b13af9b2d07d1d6bf98241c806f2c870b8ea9b0c2d8cb",  # gate-n3-int-max
    "37159063da09a119b3df079aed9f06d8aa1bf4b38b715f3f0749542403e00136",  # gate-n4-zeros
    "0f16af52721b19045dd73df8b16349d9c2efd13fda16c87d999df32a212be8c3",  # gate-n5-mixed
    "2c62505e53c284cb60f366838a5dc8144723a5f622e08d502ab14269f686b144",  # gate-n7-boundaries
    "4faa5b767a4f43258e0dfaa5a6cd023d65658658aa303887e97f36309892d016",  # gate-n12-permutation
    "d79484c7b42c6dac5498fb97b07e8aea9b9b5a23db2dc464e6ec6f96d7812cfb",  # gate-n19-repeats
    "c6fc272e35a3f97000571397e5ebf27640e34e55028695f8694cb210e65190fc",  # gate-n1-single
    "b045201e4b607fe6ea83940f88d82e4c41476c981d3f10de6618b4cfc3a115fe",  # explore-names-reordered
    "bf8b14910ca1d15626357e2add76114b4b52f4a9a230f38a02e30f35e4dc9d88",  # explore-no-assign-keyword
    "fd441accc4a00d3fa1ffcea4923a79eab1d74916e1534e6825dd0aa891adc159",  # control-increment-n4
    "3043b8f24ac3441ff3323cfd1a17bb5dc38f9fa3ad9a1de8c2681fb951cddda1",  # control-negative-n3
    "82eea4ca799799b780ab7da171d581d69e04e92d4725a57edff3b7baeb16ca27",  # control-over-domain-n20
    "cf4a108fd758a41676ccd4343553040d8271838c8f0af968b3dffcfd198f4c25",  # control-over-domain-n24
    "eea3d36fad4a91e7c967476c57556ca08b4bd60dd38a90e6fc084dd426107449",  # control-variable-copy
    "3839debf6480994878dc8a4baab8c140aeac4c891988a8b639695f0d5b17c786",  # control-if-statement
)


class FakeCompiler:
    """'Compiles' recon-shaped source into synthetic R-code laid out by the frozen rules."""

    def __init__(self, profile: str = "min-size", *, jitter: bool = False, diverge_generated: bool = False):
        self.profile = profile
        self.jitter = jitter
        self.diverge_generated = diverge_generated
        self.calls = 0
        self.compile_source = Path("program.p")

    def compile(self, source: bytes) -> bytes | None:
        self.calls += 1
        text = source.decode("cp850")
        lines = text.split("\r\n")
        names = tuple(re.findall(r"DEFINE VARIABLE (\w+) AS INTEGER NO-UNDO\.", text))
        procedures = re.findall(r"PROCEDURE (\w+):", text)
        body = [line for line in lines if line.startswith("  ") and line.strip() != "RETURN."]
        parsed = [ASSIGN.match(line) for line in body]
        plain = bool(parsed) and all(parsed)
        statements = [(names.index(m.group(1)) + 1, int(m.group(2))) for m in parsed] if plain else [(1, 1)] * max(len(body), 2)
        data = bytearray(
            build(
                self.profile,
                statements,
                names=names,
                procedures=tuple(name.upper() for name in procedures),
                proc_records=tuple(reversed(procedures)),
                case_tokens=tuple(procedures),
            )
        )
        ranges = _REGISTRY[len(data)]
        if not plain:  # an out-of-family statement shape changes the counters
            counter = recon.decode_assign_literals.__globals__["RULES"][self.profile]["counters"][0]
            data[ranges[counter["range_id"]][0] + counter["position"]] += 3
        if self.jitter:
            data[ranges["fixed:text"][0] + 5] = self.calls % 251
        if self.diverge_generated and "holdout" not in lines[0]:  # the original carries the holdout comment
            data[ranges["fixed:text"][0] + 9] ^= 0x55
        return bytes(data)


class _Patched(unittest.TestCase):
    def setUp(self) -> None:
        for module in ("assign_decoder", "recon"):
            for name, replacement in (("parse_segments_from_bytes", lambda data: data), ("verified_segment_ranges", _fake_ranges)):
                active = patch(f"progress_decompiler.{module}.{name}", replacement)
                active.start()
                self.addCleanup(active.stop)


class PlanTests(unittest.TestCase):
    def test_case_plan_is_unique_fresh_and_well_formed(self) -> None:
        cases = recon.RECON_CASES
        self.assertEqual(len(cases), len({case.case_id for case in cases}))
        sources = {recon.recon_source(case) for case in cases}
        self.assertEqual(len(cases), len(sources))
        earlier = {
            opcode_stride.stride_source(case)
            for cases_ in opcode_stride.CASES_BY_PHASE.values()
            for case in cases_
        }
        self.assertFalse(sources & earlier)
        self.assertEqual({"gate", "control", "exploratory"}, {case.kind for case in cases})
        for case in cases:
            self.assertEqual({"normal", "min-size"}, {profile for profile, _ in case.expect})
            self.assertTrue(all(len(name) == 11 for name in case.names), case.case_id)
            if case.kind == "gate":
                self.assertTrue(set(dict(case.expect).values()) <= {"identical", "unknown"})
            if case.kind == "control":
                self.assertEqual({"unknown"}, set(dict(case.expect).values()))
        gate_counts = sorted(len(case.statements) for case in cases if case.kind == "gate")
        self.assertEqual((1, 19), (gate_counts[0], gate_counts[-1]))
        literals = {int(m.group(2)) for case in cases if case.kind == "gate" for s in case.statements if (m := ASSIGN.match("  " + s))}
        self.assertTrue({0, 1, 2147483647, 254, 257, 65534, 65537, 16777214, 16777218} <= literals)
        self.assertFalse(set(ROUND1_SOURCE_SHA256) & {item["source_sha256"] for item in recon.case_plan()}, "round 2 must use fresh sources")
        self.assertEqual(16, len(ROUND1_SOURCE_SHA256))
        self.assertEqual(sha256(recon.recon_source(recon.RECON_CASES[0]).encode("cp850")).hexdigest(), recon.case_plan()[0]["source_sha256"])
        # No derivation or earlier holdout source used these shapes: the generated names are the declared ones.
        self.assertEqual(DECLARED_VARIABLES, recon.RECON_CASES[0].names)

    def test_code_hashes_ignore_line_endings(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            first, second = Path(temporary_directory) / "a", Path(temporary_directory) / "b"
            first.mkdir()
            second.mkdir()
            for name in recon.FROZEN_FILES:
                content = (Path(recon.__file__).parent / name).read_bytes().replace(b"\r\n", b"\n")
                (first / name).write_bytes(content)
                (second / name).write_bytes(content.replace(b"\n", b"\r\n"))
            self.assertEqual(recon.code_hashes(first), recon.code_hashes(second))
            (second / "assign_decoder.py").write_bytes(b"changed")
            self.assertNotEqual(recon.code_hashes(first), recon.code_hashes(second))
        self.assertEqual(set(recon.FROZEN_FILES), set(recon.code_hashes()))

    def test_freeze_plan_records_code_cases_and_the_derivation_mask(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            paths = {}
            for profile in recon.PROFILES:
                path = root / f"{profile}.json"
                path.write_text(
                    json.dumps({"openedge": {"compile_mode": profile}, "manifest": {"phase": "derivation"}}), encoding="utf-8"
                )
                paths[profile] = path
            cell = Cell("c", bytes(100), frozenset({12, 13}), {"fixed:text": (10, 50)})
            with patch.object(recon, "load_cells", return_value=({"c": cell}, [])):
                plan = recon.freeze_plan(paths)
            self.assertEqual(recon.PLAN_FORMAT, plan["format"])
            self.assertEqual(recon.code_hashes(), plan["code_sha256"])
            self.assertEqual(recon.case_plan(), plan["cases"])
            self.assertEqual([["fixed:text", 2], ["fixed:text", 3]], plan["derivation_volatile_mask"]["normal"])
            self.assertEqual(2, plan["rounds_declared"])
            self.assertEqual(set(recon.PROFILES), set(plan["derivation_report_sha256"]))
            with self.assertRaises(ValueError):
                recon.freeze_plan({"normal": paths["normal"]})
            with self.assertRaises(ValueError):
                recon.freeze_plan({"normal": paths["min-size"], "min-size": paths["min-size"]})
            with patch.object(recon, "load_cells", return_value=({}, ["broken"])), self.assertRaises(ValueError):
                recon.freeze_plan(paths)


class CompareTests(unittest.TestCase):
    def test_compare_respects_ranges_and_mask(self) -> None:
        original = bytes(range(100))
        changed = bytearray(original)
        changed[20] ^= 1  # inside a range
        changed[70] ^= 1  # outside every range
        ranges = {"a": (10, 30), "b": (50, 10)}
        report = recon.compare_in_ranges(original, bytes(changed), ranges, set())
        self.assertEqual(1, report["different_in_ranges"])
        self.assertEqual({"range": "a", "relative": 10, "original": 20, "recompiled": 21}, report["differences"][0])
        self.assertEqual((1, [70]), (report["outside_range_differences"], report["outside_range_first"]))
        self.assertEqual(40, report["bytes_compared"])
        masked = recon.compare_in_ranges(original, bytes(changed), ranges, {20})
        self.assertEqual((0, 1, 39), (masked["different_in_ranges"], masked["bytes_masked"], masked["bytes_compared"]))
        shorter = recon.compare_in_ranges(original, original[:55], ranges, set())
        self.assertFalse(shorter["same_file_length"])
        self.assertGreater(shorter["different_in_ranges"], 0)

    def test_text_comparison_ignores_comments_and_line_endings_only(self) -> None:
        original = "/* c */\r\nA.\r\nB.\r\n"
        self.assertTrue(recon._text_matches_original("A.\r\nB.\r\n", original))
        self.assertTrue(recon._text_matches_original("A.\nB.\n", original))
        self.assertFalse(recon._text_matches_original("a.\r\nB.\r\n", original))


class RunCaseTests(_Patched):
    def run_case(self, case_id: str, compiler: FakeCompiler, mask=frozenset()) -> dict:
        case = next(case for case in recon.RECON_CASES if case.case_id == case_id)
        with tempfile.TemporaryDirectory() as temporary_directory:
            return recon.run_case(case, compiler.profile, compiler, set(mask), Path(temporary_directory))

    def test_gate_case_passes_when_recompilation_is_identical(self) -> None:
        for profile in recon.PROFILES:
            item = self.run_case("gate-n5-mixed", FakeCompiler(profile))
            self.assertEqual("pass", item["status"], item)
            self.assertTrue(item["identical"])
            self.assertEqual(0, item["different_in_ranges"])
            self.assertGreater(item["bytes_compared"], 1000)

    def test_volatile_bytes_are_masked_but_decoded_bytes_never_are(self) -> None:
        item = self.run_case("gate-n5-mixed", FakeCompiler("min-size", jitter=True))
        self.assertEqual("pass", item["status"], item)
        self.assertGreater(item["bytes_masked"], 0)
        # A derivation mask that covers a literal slot (directory:1 + 79 holds the newest literal) is refused.
        hidden = self.run_case("gate-n5-mixed", FakeCompiler("normal"), mask={("directory:1", 79)})
        self.assertEqual("fail", hidden["status"], hidden)
        self.assertTrue(hidden["masked_decoded_bytes"])

    def test_a_stable_difference_inside_a_range_fails_the_gate(self) -> None:
        item = self.run_case("gate-n5-mixed", FakeCompiler("min-size", diverge_generated=True))
        self.assertEqual("fail", item["status"])
        self.assertGreater(item["different_in_ranges"], 0)

    def test_refusal_is_a_pass_for_controls_and_expected_unknowns(self) -> None:
        for case_id in ("control-increment-n4", "control-negative-n3", "control-over-domain-n20", "control-over-domain-n24", "control-variable-copy", "control-if-statement"):
            item = self.run_case(case_id, FakeCompiler("min-size"))
            self.assertEqual("pass", item["status"], (case_id, item))
            self.assertFalse(item["decoded"])
        item = self.run_case("gate-n1-single", FakeCompiler("normal"))
        self.assertEqual(("pass", False), (item["status"], item["decoded"]))
        item = self.run_case("gate-n1-single", FakeCompiler("min-size"))
        self.assertEqual(("pass", True), (item["status"], item["decoded"]))

    def test_a_decoded_control_is_a_false_positive_failure(self) -> None:
        control = recon.ReconCase(
            "control-fake", "control", DECLARED_VARIABLES, tuple(f"ASSIGN {DECLARED_VARIABLES[0]} = {n}." for n in (1, 2, 3)),
            (("normal", "unknown"), ("min-size", "unknown")),
        )
        with tempfile.TemporaryDirectory() as temporary_directory:
            item = recon.run_case(control, "min-size", FakeCompiler("min-size"), set(), Path(temporary_directory))
        self.assertEqual("fail", item["status"])
        self.assertIn("false positive", item["reason"])

    def test_a_refused_gate_case_fails_and_exploratory_cases_never_gate(self) -> None:
        gate = recon.ReconCase(
            "gate-bad", "gate", DECLARED_VARIABLES, ("ASSIGN sampleVal01 = sampleVal01 + 1.",) * 3,
            (("normal", "identical"), ("min-size", "identical")),
        )
        with tempfile.TemporaryDirectory() as temporary_directory:
            item = recon.run_case(gate, "min-size", FakeCompiler("min-size"), set(), Path(temporary_directory))
        self.assertEqual("fail", item["status"])
        for case_id in ("explore-names-reordered", "explore-no-assign-keyword"):
            self.assertEqual("reported", self.run_case(case_id, FakeCompiler("min-size"))["status"])

    def test_a_source_that_does_not_compile_is_inconclusive(self) -> None:
        class Broken(FakeCompiler):
            def compile(self, source: bytes):
                return None

        self.assertEqual("inconclusive", self.run_case("gate-n5-mixed", Broken("min-size"))["status"])

    def test_non_deterministic_decoding_between_repeats_fails(self) -> None:
        class Unstable(FakeCompiler):
            def compile(self, source: bytes):
                data = bytearray(super().compile(source))
                if self.calls % 2 == 0:  # second repeat: change a decoded literal
                    ranges = _REGISTRY[len(data)]
                    newest = ranges["directory:43"][0] + 255
                    data[newest] ^= 1
                return bytes(data)

        item = self.run_case("gate-n5-mixed", Unstable("min-size"))
        self.assertEqual("fail", item["status"])
        self.assertIn("differs between two compiles", item["reason"])


class ControlTests(_Patched):
    def test_corruption_control_passes_for_a_robust_decoder_and_fails_if_one_raises(self) -> None:
        data = FakeCompiler("normal").compile(recon.recon_source(next(c for c in recon.RECON_CASES if c.case_id == "gate-n5-mixed")).encode("cp850"))
        self.assertEqual("pass", recon.corruption_control(data, flips=50)["status"])
        with patch.object(recon, "decode_assign_literals", side_effect=RuntimeError("boom")):
            item = recon.corruption_control(data, flips=5)
        self.assertEqual("fail", item["status"])
        self.assertTrue(item["problems"])
        with patch.object(recon, "decode_assign_literals", return_value=type("R", (), {"status": "decoded"})()):
            self.assertEqual("fail", recon.corruption_control(data, flips=3)["status"])  # truncation must be refused

    def test_corpus_control(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            self.assertEqual("reported", recon.corpus_control(root)["status"])
            (root / "nested").mkdir()
            (root / "nested" / "a.r").write_bytes(b"not r-code")
            item = recon.corpus_control(root)
            self.assertEqual(("pass", 1), (item["status"], item["files"]))
            good = FakeCompiler("min-size").compile(recon.recon_source(recon.RECON_CASES[0]).encode("cp850"))
            (root / "b.r").write_bytes(good)
            item = recon.corpus_control(root)
            self.assertEqual(("fail", ["b.r"]), (item["status"], item["decoded"]))
        self.assertEqual("reported", recon.corpus_control(Path("does-not-exist"))["status"])


class RunnerTests(_Patched):
    def frozen_plan(self, root: Path) -> Path:
        plan = {
            "format": recon.PLAN_FORMAT,
            "code_sha256": recon.code_hashes(),
            "cases": recon.case_plan(),
            "cases_sha256": recon._json_sha256(recon.case_plan()),
            "derivation_volatile_mask": {"normal": [], "min-size": []},
        }
        path = root / "plan.json"
        path.write_text(json.dumps(plan), encoding="utf-8")
        return path

    def config(self) -> openedge.OpenEdgeConfig:
        return openedge.OpenEdgeConfig(Path("x"), Path("y"), Path("z"), timeout_seconds=1, version="12.2")

    def test_full_run_passes_on_a_faithful_compiler_in_both_profiles(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            exe = root / "fake.exe"
            exe.write_bytes(b"exe")
            plan = self.frozen_plan(root)
            for profile in recon.PROFILES:
                config = openedge.OpenEdgeConfig(exe, root, root, timeout_seconds=1, version="12.2")
                with patch.object(openedge, "validate_openedge_config"), patch.object(
                    recon, "_Compiler", lambda *args, _p=profile, **kw: FakeCompiler(_p)
                ), patch.object(openedge, "controlled_driver_source", return_value="x"):
                    report = recon.run_reconstruction_holdout(
                        root / f"out-{profile}", config, plan, compile_mode=profile,
                        compile_directory=root / "compile", corpus_directory=root / "corpus",
                        plan_sha256=opcode_stride.file_sha256(plan),
                    )
                self.assertEqual("pass", report["status"], [i for i in report["items"] if i["status"] not in ("pass", "reported")])
                self.assertEqual(0, report["failed_items"])
                kinds = {item["item"].split(":")[0] for item in report["items"]}
                self.assertEqual({"gate", "control", "exploratory"}, kinds)
                self.assertTrue(any(item["item"] == "control:corruption" for item in report["items"]))
                self.assertTrue((root / f"out-{profile}" / "raw-artifacts" / "gate-n5-mixed" / "generated.p").exists())
                self.assertFalse((root / f"out-{profile}" / "_compile_driver.p").exists())

    def test_a_changed_plan_code_or_cases_is_inconclusive(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            plan = self.frozen_plan(root)
            common = dict(compile_mode="min-size", compile_directory=root / "c", corpus_directory=root / "corpus")
            wrong = recon.run_reconstruction_holdout(root / "o1", self.config(), plan, plan_sha256="0" * 64, **common)
            self.assertEqual("inconclusive", wrong["status"])
            self.assertIn("SHA-256 differs", wrong["errors"][0])
            data = json.loads(plan.read_text(encoding="utf-8"))
            for change, fragment in (
                (lambda d: d["code_sha256"].update({"assign_decoder.py": "0" * 64}), "changed after the plan"),
                (lambda d: d["cases"].pop(), "case plan differs"),
                (lambda d: d.update(format="other"), "not a reconstruction plan"),
            ):
                altered = json.loads(json.dumps(data))
                change(altered)
                path = root / f"{fragment.split()[0]}.json"
                path.write_text(json.dumps(altered), encoding="utf-8")
                result = recon.run_reconstruction_holdout(root / "o2", self.config(), path, **common)
                self.assertEqual("inconclusive", result["status"], fragment)
                self.assertIn(fragment, result["errors"][0])
            with self.assertRaises(ValueError):
                recon.run_reconstruction_holdout(root / "o3", self.config(), plan, **{**common, "compile_mode": "bogus"})

    def test_a_failing_gate_case_fails_the_run(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            exe = root / "fake.exe"
            exe.write_bytes(b"exe")
            plan = self.frozen_plan(root)
            config = openedge.OpenEdgeConfig(exe, root, root, timeout_seconds=1, version="12.2")
            with patch.object(openedge, "validate_openedge_config"), patch.object(
                recon, "_Compiler", lambda *args, **kw: FakeCompiler("min-size", diverge_generated=True)
            ), patch.object(openedge, "controlled_driver_source", return_value="x"):
                report = recon.run_reconstruction_holdout(
                    root / "out", config, plan, compile_mode="min-size",
                    compile_directory=root / "compile", corpus_directory=root / "corpus",
                )
            self.assertEqual("fail", report["status"])
            self.assertGreater(report["failed_items"], 0)


class CliTests(unittest.TestCase):
    def run_cli(self, *arguments: str) -> int:
        import sys

        from progress_decompiler import cli

        with patch.object(sys, "argv", ["progress-decompiler", *arguments, "--corpus", str(self.root / "corpus")]):
            return cli.main()

    def test_freeze_and_run_flags(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            self.root = Path(temporary_directory)
            plan, report = self.root / "out" / "plan.json", self.root / "out" / "report.json"
            with patch("progress_decompiler.cli.freeze_reconstruction_plan", return_value={"format": "x"}) as freeze:
                self.assertEqual(
                    0,
                    self.run_cli(
                        "--freeze-reconstruction-plan", "--reconstruction-derivation-reports", "n.json", "m.json", "--output", str(plan)
                    ),
                )
            self.assertEqual({"normal": Path("n.json"), "min-size": Path("m.json")}, freeze.call_args.args[0])
            with self.assertRaises(SystemExit):  # no overwrite
                self.run_cli("--freeze-reconstruction-plan", "--reconstruction-derivation-reports", "n.json", "m.json", "--output", str(plan))
            with self.assertRaises(SystemExit):
                self.run_cli("--freeze-reconstruction-plan", "--output", str(self.root / "out" / "p2.json"))
            for status, code in (("pass", 0), ("fail", 1), ("inconclusive", 1)):
                target = self.root / "out" / f"{status}.json"
                with patch(
                    "progress_decompiler.cli.run_reconstruction_holdout",
                    return_value={"status": status, "failed_items": 0, "gated_items": 3},
                ) as run:
                    self.assertEqual(
                        code,
                        self.run_cli(
                            "--run-openedge-reconstruction", str(self.root / "run"),
                            "--reconstruction-plan", str(plan), "--stride-compile-directory", str(self.root / "compile"),
                            "--openedge-executable", "e", "--openedge-dlc", "d", "--openedge-wrkdir", "w",
                            "--opcode-count-compile-mode", "min-size", "--output", str(target),
                        ),
                    )
                self.assertEqual("min-size", run.call_args.kwargs["compile_mode"])
            with self.assertRaises(SystemExit):  # missing required options
                self.run_cli("--run-openedge-reconstruction", str(self.root / "run"), "--output", str(self.root / "out" / "z.json"))
            with self.assertRaises(SystemExit):  # one operation at a time
                self.run_cli("--freeze-reconstruction-plan", "--run-openedge-reconstruction", str(self.root / "run"), "--output", str(self.root / "out" / "y.json"))


if __name__ == "__main__":
    unittest.main()
