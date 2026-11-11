from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

from progress_decompiler import cli, openedge
from progress_decompiler import opcode_stride as stride
from progress_decompiler.opcode_stride import Cell, StrideCase, le32
from progress_decompiler.segments import RCODE_MAGIC

CONFIG_SHA = "a" * 64
COUNTER_POSITION = 300  # range-relative offset in fixed:init; the frame stack ends near offset 100
GAP_OFFSET = 1300  # file offset outside every verified range


def _entry(case_id: str, group: str, count: int, mode: str, *, literal=None, anchor=False, sha: str | None = None) -> dict:
    return {
        "case_id": case_id,
        "group": group,
        "count": count,
        "mode": mode,
        "literal": literal,
        "anchor": anchor,
        "source_sha256": sha or sha256(case_id.encode()).hexdigest(),
    }


def _synthetic_file(count: int, *, literal: int | None = None, anchor_rel: int = 79, tamper: dict | None = None) -> tuple[bytes, dict]:
    """A valid fixed-table R-code skeleton with a contiguous 32-byte frame stack across segments."""
    data = bytearray(1400)
    data[:4] = RCODE_MAGIC
    struct.pack_into("<I", data, 0x38, 64)
    struct.pack_into("<8I", data, 64, 200, 400, 600, 200, 200, 200, 600, 0)
    ranges = {"fixed:text": (200, 200), "fixed:debug": (400, 200), "fixed:init": (600, 600)}
    newest = ranges["fixed:init"][0] + anchor_rel
    for index in range(1, count + 1):
        position = newest - 32 * (count - index)
        value = stride.sequence_literal(index) if literal is None else literal
        data[position : position + 4] = le32(value)
        data[position - 15 + 9] = 4  # opcode-like invariant bytes at window offsets 9 and 10
        data[position - 15 + 10] = 4
    data[ranges["fixed:init"][0] + COUNTER_POSITION] = count + 18  # an exact counter, away from the frames
    for position, value in (tamper or {}).items():
        data[position] = value
    return bytes(data), ranges


class SampleTests(unittest.TestCase):
    def test_case_tables_are_unique_and_disjoint_except_the_declared_anchor(self) -> None:
        sources = {phase: [stride.stride_source(case) for case in cases] for phase, cases in stride.CASES_BY_PHASE.items()}
        for phase, cases in stride.CASES_BY_PHASE.items():
            self.assertEqual(len(cases), len({case.case_id for case in cases}), phase)
            self.assertEqual(len(cases), len(set(sources[phase])), phase)
        derivation = set(sources["derivation"])
        self.assertFalse(derivation & set(sources["holdout"]))
        reused = [
            case.case_id
            for case, source in zip(stride.CASES_BY_PHASE["holdout-round2"], sources["holdout-round2"])
            if source in derivation
        ]
        self.assertEqual([stride.ROUND2_ANCHOR_ID], reused)
        self.assertFalse(set(sources["holdout"]) & set(sources["holdout-round2"]))
        holdout_ids = {case.case_id for case in stride.HOLDOUT_CASES}
        self.assertTrue(stride.EXPLORATORY_CASE_IDS <= holdout_ids)

    def test_round3_uses_new_counts_and_literals_and_only_the_declared_anchor(self) -> None:
        earlier = {
            stride.stride_source(case)
            for phase in ("derivation", "holdout", "holdout-round2")
            for case in stride.CASES_BY_PHASE[phase]
        }
        round3 = stride.CASES_BY_PHASE["holdout-round3"]
        self.assertEqual([stride.ROUND2_ANCHOR_ID], [c.case_id for c in round3 if stride.stride_source(c) in earlier])
        gated = [c for c in round3 if c.group in stride.GATED_GROUPS]
        self.assertTrue(all(c.count > max(x.count for x in stride.DERIVATION_CASES) for c in gated if c.case_id != stride.ROUND2_ANCHOR_ID))
        self.assertFalse(
            {c.literal for c in round3 if c.group == stride.FIELD}
            & {c.literal for phase in ("derivation", "holdout", "holdout-round2") for c in stride.CASES_BY_PHASE[phase] if c.group == stride.FIELD}
        )
        self.assertEqual(frozenset({stride.ROUND2_ANCHOR_ID}), stride.ANCHOR_CASE_IDS["holdout-round3"])

    def test_holdout_counts_lie_beyond_every_derivation_count(self) -> None:
        derivation_max = max(case.count for case in stride.DERIVATION_CASES)
        gated = [
            case for case in stride.HOLDOUT_CASES
            if case.group in stride.GATED_GROUPS
        ]
        self.assertTrue(gated)
        self.assertTrue(all(case.count > derivation_max for case in gated))

    def test_sources_differ_only_in_the_statement_list(self) -> None:
        def split(case: StrideCase) -> tuple[str, str]:
            source = stride.stride_source(case)
            head, tail = source.split(f"PROCEDURE {stride.PROCEDURE_NAME}:\r\n")
            return head, tail.rsplit("END PROCEDURE.\r\n", 1)[0] + "|" + "END PROCEDURE.\r\n"

        cases = [case for case in stride.DERIVATION_CASES if case.case_id in {"count-literal-n2", "count-sequence-n5", "count-increment-n0"}]
        heads = {split(case)[0] for case in cases}
        self.assertEqual(1, len(heads))
        self.assertEqual([()], [c.statements for c in cases if c.count == 0])

    def test_sequence_literals_are_distinct_and_fit_a_signed_int32(self) -> None:
        values = [stride.sequence_literal(index) for index in range(1, 31)]
        self.assertEqual(len(values), len(set(values)))
        self.assertTrue(all(0 < value < 2**31 for value in values))
        patterns = [le32(value) for value in values]
        self.assertEqual(len(patterns), len(set(patterns)))

    def test_case_validation(self) -> None:
        with self.assertRaises(ValueError):
            StrideCase("x", "g", 1, "sampleVal01", None, "literal")
        with self.assertRaises(ValueError):
            StrideCase("x", "g", 1, "sampleVal01", 1, "bogus")
        with self.assertRaises(ValueError):
            StrideCase("x", "g", len(stride.DECLARED_VARIABLES) + 1, "sampleVal01", None, "spread")
        spread = StrideCase("s", "g", 3, "sampleVal01", None, "spread")
        self.assertEqual(
            tuple(f"ASSIGN sampleVal0{index} = {stride.sequence_literal(index)}." for index in (1, 2, 3)),
            spread.statements,
        )

    def test_write_samples_uses_cp850_hashes_and_an_absolute_shared_compile_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            compile_directory = root / "shared-compile"
            manifest = stride.write_stride_samples(root / "run", corpus_directory=root / "corpus", compile_directory=compile_directory)

            self.assertEqual(str(compile_directory.resolve() / "program.p"), manifest["compile_source"])
            self.assertEqual("cp850", manifest["source_encoding"])
            for entry in manifest["cases"]:
                data = (root / "run" / entry["source_snapshot"]).read_bytes()
                self.assertEqual(entry["source_sha256"], sha256(data).hexdigest())
                self.assertEqual(data, data.decode("cp850").encode("cp850"))
            self.assertTrue((root / "run" / "manifest.json").is_file())

    def test_write_samples_rejects_unknown_phase_and_corpus_destination(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            with self.assertRaisesRegex(ValueError, "phase must be one of"):
                stride.write_stride_samples(root / "run", phase="other")
            corpus = root / "corpus"
            corpus.mkdir()
            with self.assertRaises(ValueError):
                stride.write_stride_samples(corpus / "inside", corpus_directory=corpus)


class RunnerTests(unittest.TestCase):
    def _fake_compile(self, source, driver, config, workdir):
        output = workdir / "rcode"
        output.mkdir(exist_ok=True)
        r_code = output / f"{source.stem}.r"
        r_code.write_bytes(b"\x00PROC StrideProbe 1,,\x00" + source.read_bytes()[-40:])
        return {"status": "compiled", "return_code": 0, "source": source.name, "r_code": r_code}

    def test_runner_compiles_each_case_twice_at_one_path_and_retains_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config = openedge.OpenEdgeConfig(Path(sys.executable), root, root, timeout_seconds=10)
            with patch.object(openedge, "_compile_one", self._fake_compile):
                report = stride.run_stride_matrix(
                    root / "run", config, phase="holdout-round2", compile_mode="min-size",
                    corpus_directory=root / "corpus", compile_directory=root / "shared",
                )

            self.assertEqual("metadata", report["result_class"])
            self.assertEqual("min-size", report["openedge"]["compile_mode"])
            self.assertEqual(8, report["execution"]["scheduled_slots"])
            self.assertTrue(report["execution"]["complete"])
            paths = {run["compile_identity"]["source_path"] for runs in report["cells"].values() for run in runs}
            self.assertEqual({str((root / "shared" / "program.p").resolve())}, paths)
            propaths = {run["compile_identity"]["propath"] for runs in report["cells"].values() for run in runs}
            self.assertEqual(1, len(propaths))
            for runs in report["cells"].values():
                self.assertEqual([1, 2], [run["repeat"] for run in runs])
                for run in runs:
                    retained = root / "run" / run["artifacts"]["r_code"]["path"]
                    self.assertEqual(run["r_code_sha256"], sha256(retained.read_bytes()).hexdigest())

    def test_runner_rejects_an_invalid_compile_mode(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            config = openedge.OpenEdgeConfig(Path(sys.executable), root, root)
            with self.assertRaisesRegex(ValueError, "compile_mode"):
                stride.run_stride_matrix(root / "run", config, compile_mode="fast")


class GrowthTests(unittest.TestCase):
    def test_linear_constant_and_periodic_models_predict_exactly(self) -> None:
        linear = stride.fit_growth({n: 288 + 112 * n for n in range(0, 9)})
        self.assertEqual(("linear", 112), (linear["kind"], linear["step"]))
        self.assertEqual(288 + 112 * 17, stride.predict_size(linear, 17))
        constant = stride.fit_growth({n: 320 for n in range(0, 6)})
        self.assertEqual("constant", constant["kind"])
        self.assertEqual(320, stride.predict_size(constant, 99))
        sizes = {n: 800 + 8 * ((n + 1) // 2) for n in range(0, 15)}
        periodic = stride.fit_growth(sizes)
        self.assertEqual(("periodic", 2), (periodic["kind"], periodic["period"]))
        for count in (3, 14, 16, 17, 40):
            self.assertEqual(800 + 8 * ((count + 1) // 2), stride.predict_size(periodic, count), count)

    def test_irregular_and_short_series_are_not_guessed(self) -> None:
        irregular = stride.fit_growth({0: 0, 1: 5, 2: 7, 3: 20, 4: 21, 5: 40, 6: 41, 7: 90})
        self.assertEqual("irregular", irregular["kind"])
        self.assertIsNone(stride.predict_size(irregular, 9))
        self.assertEqual("insufficient", stride.fit_growth({0: 1, 1: 2, 2: 3})["kind"])
        self.assertEqual("insufficient", stride.fit_growth({0: 1, 1: 2, 2: 3, 4: 9})["kind"])


class LoadCellsTests(unittest.TestCase):
    def _write_run(self, root: Path, case_id: str, data: bytes, repeat: int) -> dict:
        path = root / "raw-artifacts" / case_id / f"repeat-{repeat}" / "program.r"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return {
            "repeat": repeat,
            "source_sha256": sha256(case_id.encode()).hexdigest(),
            "artifacts": {
                "status": "retained",
                "r_code": {"path": path.relative_to(root).as_posix(), "size": len(data), "sha256": sha256(data).hexdigest()},
            },
        }

    def _report(self, root: Path, count: int = 3, *, second: bytes | None = None) -> dict:
        data, _ranges = _synthetic_file(count)
        case_id = f"count-sequence-n{count}"
        return {
            "manifest": {"cases": [_entry(case_id, stride.COUNT_SEQUENCE, count, "sequence")]},
            "cells": {case_id: [self._write_run(root, case_id, data, 1), self._write_run(root, case_id, second or data, 2)]},
        }

    def test_loads_ranges_and_marks_only_repeat_volatile_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            data, _ranges = _synthetic_file(3)
            other = bytearray(data)
            other[GAP_OFFSET] ^= 0xFF
            cells, errors = stride.load_cells(self._report(root, second=bytes(other)), root)

            self.assertEqual([], errors)
            cell = cells["count-sequence-n3"]
            self.assertEqual(frozenset({GAP_OFFSET}), cell.volatile)
            self.assertEqual((600, 600), cell.ranges["fixed:init"])

    def test_rejects_tampered_hash_missing_artifacts_and_path_escape(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            report = self._report(root)
            artifact = root / report["cells"]["count-sequence-n3"][0]["artifacts"]["r_code"]["path"]
            artifact.write_bytes(artifact.read_bytes()[:-1] + b"\x00" if artifact.read_bytes()[-1] else artifact.read_bytes()[:-1] + b"\x01")
            _cells, errors = stride.load_cells(report, root)
            self.assertIn("does not match its recorded size/SHA-256", " ".join(errors))

            escaped = self._report(root)
            escaped["cells"]["count-sequence-n3"][0]["artifacts"]["r_code"]["path"] = "../outside.r"
            _cells, errors = stride.load_cells(escaped, root)
            self.assertIn("escapes the artifact root", " ".join(errors))

            missing = self._report(root)
            missing["cells"]["count-sequence-n3"][1]["artifacts"] = {"status": "unavailable"}
            _cells, errors = stride.load_cells(missing, root)
            self.assertIn("no retained R-code", " ".join(errors))

            wrong_source = self._report(root)
            wrong_source["cells"]["count-sequence-n3"][0]["source_sha256"] = "0" * 64
            _cells, errors = stride.load_cells(wrong_source, root)
            self.assertIn("run source hash differs", " ".join(errors))

    def test_rejects_repeats_that_disagree_on_size(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            data, _ranges = _synthetic_file(3)
            cells, errors = stride.load_cells(self._report(root, second=data + b"\x00"), root)
            self.assertEqual({}, cells)
            self.assertIn("repeats disagree", " ".join(errors))


def _cell(count: int, *, literal: int | None = None, tamper: dict | None = None, volatile=frozenset()) -> Cell:
    data, ranges = _synthetic_file(count, literal=literal, tamper=tamper)
    return Cell(f"c{count}", data, frozenset(volatile), ranges)


def _sequence_inputs(counts=range(2, 9)) -> tuple[dict, dict]:
    entries, cells = {}, {}
    for count in counts:
        case_id = f"count-sequence-n{count}"
        entries[case_id] = _entry(case_id, stride.COUNT_SEQUENCE, count, "sequence")
        cells[case_id] = _cell(count)
    return entries, cells


class AnalysisTests(unittest.TestCase):
    def test_frames_find_one_contiguous_stack_across_segment_boundaries(self) -> None:
        entries, cells = _sequence_inputs()
        frames = stride.analyze_frames(entries, cells)

        self.assertEqual("observed", frames["status"])
        self.assertEqual(32, frames["stride"])
        self.assertEqual({"range_id": "fixed:init", "relative_offset": 79}, {k: frames["anchor"][k] for k in ("range_id", "relative_offset")})
        self.assertEqual([2, 3, 4, 5, 6, 7, 8], frames["anchor"]["supported_counts"])
        self.assertTrue(frames["contiguous_in_file_coordinates"])

    def test_frames_are_inconclusive_when_a_literal_is_missing_or_strides_disagree(self) -> None:
        entries, cells = _sequence_inputs()
        position = cells["count-sequence-n5"].ranges["fixed:init"][0] + 79 - 32 * 2
        broken = bytearray(cells["count-sequence-n5"].file)
        broken[position : position + 4] = b"\x00\x00\x00\x00"
        cells["count-sequence-n5"] = Cell("c5", bytes(broken), frozenset(), cells["count-sequence-n5"].ranges)
        frames = stride.analyze_frames(entries, cells)
        self.assertEqual("partial", frames["status"])
        self.assertIn("not located exactly once", " ".join(frames["problems"]))

        entries, cells = _sequence_inputs()
        shifted, ranges = _synthetic_file(6, anchor_rel=79)
        stretched = bytearray(shifted)
        newest = ranges["fixed:init"][0] + 79
        for age in range(1, 6):
            old = newest - 32 * age
            value = bytes(stretched[old : old + 4])
            stretched[old : old + 4] = b"\x00\x00\x00\x00"
            stretched[old - 2 * age : old - 2 * age + 4] = value  # a different stride for older statements
        cells["count-sequence-n6"] = Cell("c6", bytes(stretched), frozenset(), ranges)
        self.assertEqual("inconclusive", stride.analyze_frames(entries, cells)["status"])

    def test_templates_report_invariant_bytes_and_wildcards(self) -> None:
        entries, cells = _sequence_inputs()
        frames = stride.analyze_frames(entries, cells)
        templates = stride.analyze_templates(entries, cells, frames)

        literal = templates["kinds"]["literal-assign"]["bytes"]
        self.assertEqual(15, templates["window_lead"])
        self.assertEqual([15, 16, 17, 18], templates["literal_window_offsets"])
        self.assertEqual(4, literal[9]["invariant"])
        self.assertEqual(4, literal[10]["invariant"])
        self.assertIsNone(literal[15]["invariant"])  # the literal bytes differ per statement
        self.assertEqual(0, literal[0]["invariant"])
        self.assertEqual("unavailable", stride.analyze_templates(entries, cells, {"status": "inconclusive"})["status"])

    def test_counters_find_exactly_affine_bytes_outside_the_frames(self) -> None:
        entries, cells = _sequence_inputs()
        frames = stride.analyze_frames(entries, cells)
        counters = stride.analyze_counters(entries, cells, frames)

        self.assertEqual(
            [("fixed:init", COUNTER_POSITION, 18, 1)],
            [(c["range_id"], c["position"], c["c0"], c["c1"]) for c in counters],
        )
        self.assertEqual([], stride.analyze_counters(entries, cells, {"status": "inconclusive"}))

    def test_target_id_observations_are_exploratory_and_report_differing_bytes(self) -> None:
        entries, cells = _sequence_inputs()
        entries["count-spread-n4"] = _entry("count-spread-n4", stride.COUNT_SPREAD, 4, "spread")
        cells["count-spread-n4"] = _cell(4, tamper={700: 9})
        result = stride.analyze_target_ids(entries, cells)

        self.assertEqual("exploratory", result["status"])
        difference = result["observations"][0]["differences"][0]
        self.assertEqual((700, "fixed:init", 100, 9), (difference["file_offset"], difference["range"], difference["relative_offset"], difference["spread"]))


def _analysis(entries: dict, cells: dict) -> dict:
    frames = stride.analyze_frames(entries, cells)
    return {
        "format": stride.ANALYSIS_FORMAT,
        "status": "complete",
        "openedge": {"compile_mode": "normal", "executable_sha256": CONFIG_SHA, "flags": ["-b"]},
        "compile_source": "C:\\x\\program.p",
        "loaded_cases": len(cells),
        "growth": stride.analyze_growth(entries, cells),
        "frames": frames,
        "templates": stride.analyze_templates(entries, cells, frames),
        "counters": stride.analyze_counters(entries, cells, frames),
    }


class RuleAndItemTests(unittest.TestCase):
    def setUp(self) -> None:
        entries, cells = _sequence_inputs()
        self.rule = stride.freeze_stride_rule(_analysis(entries, cells), analysis_sha256="1" * 64, report_sha256="2" * 64)

    def test_freeze_requires_a_complete_observed_analysis(self) -> None:
        entries, cells = _sequence_inputs()
        analysis = _analysis(entries, cells)
        with self.assertRaises(ValueError):
            stride.freeze_stride_rule({**analysis, "status": "inconclusive"}, analysis_sha256="1" * 64, report_sha256="2" * 64)
        analysis["frames"] = {"status": "inconclusive"}
        with self.assertRaises(ValueError):
            stride.freeze_stride_rule(analysis, analysis_sha256="1" * 64, report_sha256="2" * 64)

    def test_frozen_rule_carries_only_falsifiable_claims(self) -> None:
        rule = self.rule
        self.assertEqual(stride.RULE_FORMAT, rule["format"])
        self.assertEqual({"range_id": "fixed:init", "relative_offset": 79}, rule["frames"]["anchor"])
        self.assertEqual({(9, 4), (10, 4)}, {(t["offset"], t["invariant"]) for t in rule["frames"]["literal_template"] if t["offset"] in (9, 10)})
        self.assertTrue(all(t["invariant"] is not None for t in rule["frames"]["literal_template"]))
        self.assertEqual([{"range_id": "fixed:init", "position": COUNTER_POSITION, "c0": 18, "c1": 1}], rule["counters"])
        self.assertEqual(sorted(stride.EXPLORATORY_CASE_IDS), rule["exploratory_case_ids"])
        self.assertEqual("1" * 64, rule["derivation"]["analysis_sha256"])
        self.assertNotIn("sizes", rule["growth"]["count-sequence"]["file"])

    def test_frame_item_passes_on_the_predicted_stack_and_fails_on_a_wrong_byte(self) -> None:
        entry = _entry("count-sequence-n11", stride.COUNT_SEQUENCE, 11, "sequence")
        good = _cell(11)
        self.assertEqual("pass", stride._frame_item(self.rule, entry, good)["status"])

        position = good.ranges["fixed:init"][0] + 79 - 32 * 4
        wrong = _cell(11, tamper={position: 0x55})
        item = stride._frame_item(self.rule, entry, wrong)
        self.assertEqual("fail", item["status"])
        self.assertEqual(7, item["mismatches"][0]["statement"])

        outside = _entry("count-sequence-n17", stride.COUNT_SEQUENCE, 17, "sequence")
        self.assertEqual("fail", stride._frame_item(self.rule, outside, _cell(11))["status"])
        no_anchor = Cell("x", good.file, frozenset(), {"fixed:text": (200, 200)})
        self.assertEqual("fail", stride._frame_item(self.rule, entry, no_anchor)["status"])

    def test_frame_item_skips_volatile_bytes_instead_of_guessing(self) -> None:
        entry = _entry("count-sequence-n11", stride.COUNT_SEQUENCE, 11, "sequence")
        position = _cell(11).ranges["fixed:init"][0] + 79
        cell = _cell(11, tamper={position: 0x55}, volatile={position})
        item = stride._frame_item(self.rule, entry, cell)
        self.assertEqual(("pass", 1), (item["status"], item["skipped_volatile"]))

    def test_template_and_counter_items(self) -> None:
        entry = _entry("count-sequence-n11", stride.COUNT_SEQUENCE, 11, "sequence")
        self.assertEqual("pass", stride._template_item(self.rule, entry, _cell(11))["status"])
        newest = _cell(11).ranges["fixed:init"][0] + 79
        broken = _cell(11, tamper={newest - 15 + 9: 7})
        self.assertEqual("fail", stride._template_item(self.rule, entry, broken)["status"])

        self.assertEqual(["pass"], [i["status"] for i in stride._counter_items(self.rule, entry, _cell(11))])
        wrong = _cell(11, tamper={600 + COUNTER_POSITION: 99})
        self.assertEqual(["fail"], [i["status"] for i in stride._counter_items(self.rule, entry, wrong)])

    def test_field_item_separates_literal_slots_header_metadata_and_real_changes(self) -> None:
        entry = _entry("field-x-lit4660-n3", stride.FIELD, 3, "literal", literal=4660)
        baseline = _cell(3, literal=stride.LITERAL_BASELINE)
        clean = _cell(3, literal=4660)
        self.assertEqual("pass", stride._field_item(self.rule, entry, clean, baseline)["status"])

        header_noise = _cell(3, literal=4660, tamper={4: 0xE5, GAP_OFFSET: 1})  # header byte + gap byte
        whole = stride._field_item(self.rule, entry, header_noise, baseline)
        scoped = stride._field_item(self.rule, entry, header_noise, baseline, ranges_only=True)
        self.assertEqual("fail", whole["status"])
        self.assertIn(4, whole["unexpected_changes"])
        self.assertEqual(("pass", "verified-ranges"), (scoped["status"], scoped["scope"]))

        inside = _cell(3, literal=4660, tamper={640: 1})
        self.assertEqual("fail", stride._field_item(self.rule, entry, inside, baseline, ranges_only=True)["status"])

    def test_derivation_volatile_mask_hides_pointer_like_bytes_but_never_a_literal_slot(self) -> None:
        entry = _entry("field-x-lit4660-n3", stride.FIELD, 3, "literal", literal=4660)
        baseline = _cell(3, literal=stride.LITERAL_BASELINE)
        # 750 is inside fixed:init (range-relative 150): a byte that changed without being masked.
        drifting = _cell(3, literal=4660, tamper={750: 0x42})
        self.assertEqual("fail", stride._field_item(self.rule, entry, drifting, baseline, ranges_only=True)["status"])

        derivation = {
            "a": Cell("a", baseline.file, frozenset({750}), baseline.ranges),
        }
        mask = stride.derivation_volatile_mask(derivation)
        self.assertEqual(frozenset({("fixed:init", 150)}), mask)
        masked = stride._field_item(self.rule, entry, drifting, baseline, ranges_only=True, mask=mask)
        self.assertEqual(("pass", "verified-ranges+derivation-volatile-mask"), (masked["status"], masked["scope"]))

        # A mask that touches a literal slot is refused, so a wrong literal can never hide behind it.
        slot_position = baseline.ranges["fixed:init"][0] + 79
        bad_mask = frozenset({("fixed:init", 79)})
        covered = stride._field_item(self.rule, entry, _cell(3, literal=4660), baseline, ranges_only=True, mask=bad_mask)
        self.assertEqual("fail", covered["status"])
        self.assertIn("covers a literal slot", covered["reason"])
        self.assertEqual([slot_position], covered["covered"])  # only the one masked byte is reported

        # A wrong literal still fails with the mask applied.
        wrong = stride._field_item(self.rule, entry, _cell(3, literal=4661), baseline, ranges_only=True, mask=mask)
        self.assertEqual(("fail", False), (wrong["status"], wrong["slot_encoding_ok"]))

        wrong_literal = _cell(3, literal=4661)
        item = stride._field_item(self.rule, entry, wrong_literal, baseline)
        self.assertEqual(("fail", False), (item["status"], item["slot_encoding_ok"]))


class PipelineTests(unittest.TestCase):
    """Analysis -> freeze -> holdout validation on synthetic R-code written to disk."""

    def _write_phase(self, root: Path, phase: str, counts, *, tamper_count: int | None = None) -> Path:
        directory = root / phase
        cases, cells = [], {}
        for count in counts:
            case_id = f"count-sequence-n{count}"
            data, _ranges = _synthetic_file(count)
            if count == tamper_count:
                position = _synthetic_file(count)[1]["fixed:init"][0] + 79
                broken = bytearray(data)
                broken[position : position + 4] = b"\x01\x02\x03\x04"
                data = bytes(broken)
            entry = _entry(case_id, stride.COUNT_SEQUENCE, count, "sequence", sha=sha256(f"{phase}/{case_id}".encode()).hexdigest())
            cases.append(entry)
            runs = []
            for repeat in (1, 2):
                path = directory / "raw-artifacts" / case_id / f"repeat-{repeat}" / "program.r"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                runs.append(
                    {
                        "repeat": repeat,
                        "source_sha256": entry["source_sha256"],
                        "artifacts": {
                            "status": "retained",
                            "r_code": {"path": path.relative_to(directory).as_posix(), "size": len(data), "sha256": sha256(data).hexdigest()},
                        },
                    }
                )
            cells[case_id] = runs
        report = {
            "format": stride.STRIDE_RESULT_FORMAT,
            "openedge": {"compile_mode": "normal", "executable_sha256": CONFIG_SHA, "flags": ["-b"]},
            "manifest": {"phase": phase, "compile_source": "C:\\x\\program.p", "cases": cases},
            "cells": cells,
            "execution": {"scheduled_slots": len(cases) * 2, "accepted_observations": len(cases) * 2, "complete": True},
        }
        (directory / "report.json").write_text(json.dumps(report), encoding="utf-8")
        return directory

    def _freeze(self, root: Path) -> tuple[Path, Path]:
        derivation = self._write_phase(root, "derivation", range(2, 9))
        report = json.loads((derivation / "report.json").read_text(encoding="utf-8"))
        analysis = stride.analyze_stride(report, derivation)
        self.assertEqual("complete", analysis["status"])
        analysis_path = root / "analysis.json"
        analysis_path.write_text(json.dumps(analysis), encoding="utf-8")
        rule = stride.freeze_stride_rule(
            analysis,
            analysis_sha256=stride.file_sha256(analysis_path),
            report_sha256=stride.file_sha256(derivation / "report.json"),
        )
        rule_path = root / "rule.json"
        rule_path.write_text(json.dumps(rule), encoding="utf-8")
        return derivation, rule_path

    def test_end_to_end_pass_and_the_failure_modes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            derivation, rule_path = self._freeze(root)
            rule_hash = stride.file_sha256(rule_path)
            holdout = self._write_phase(root, "holdout", (9, 10))
            good = stride.validate_stride_holdout(
                rule_path, derivation / "report.json", derivation, holdout / "report.json", holdout, rule_sha256=rule_hash
            )
            self.assertEqual("pass", good["status"], good["errors"] or [i for i in good["items"] if i["status"] != "pass"])
            self.assertGreater(good["gated_items"], 0)
            self.assertEqual(0, good["failed_items"])

            broken = self._write_phase(root, "broken", (9, 10), tamper_count=10)
            bad_report = json.loads((broken / "report.json").read_text(encoding="utf-8"))
            bad_report["manifest"]["phase"] = "holdout"
            (broken / "report.json").write_text(json.dumps(bad_report), encoding="utf-8")
            failed = stride.validate_stride_holdout(rule_path, derivation / "report.json", derivation, broken / "report.json", broken)
            self.assertEqual("fail", failed["status"])
            self.assertTrue(any(item["item"].startswith("frames:") and item["status"] == "fail" for item in failed["items"]))

            self.assertEqual(
                "inconclusive",
                stride.validate_stride_holdout(rule_path, derivation / "report.json", derivation, holdout / "report.json", holdout, rule_sha256="0" * 64)["status"],
            )

    def test_holdout_integrity_failures_are_inconclusive_not_failures(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            derivation, rule_path = self._freeze(root)

            def validate(directory: Path):
                return stride.validate_stride_holdout(rule_path, derivation / "report.json", derivation, directory / "report.json", directory)

            def mutate(name: str, change) -> Path:
                directory = self._write_phase(root, name, (9, 10))
                report = json.loads((directory / "report.json").read_text(encoding="utf-8"))
                report["manifest"]["phase"] = "holdout"
                change(report)
                (directory / "report.json").write_text(json.dumps(report), encoding="utf-8")
                return directory

            other_profile = mutate("profile", lambda r: r["openedge"].update({"compile_mode": "min-size"}))
            self.assertIn("profile or source path", validate(other_profile)["errors"][0])
            other_path = mutate("path", lambda r: r["manifest"].update({"compile_source": "D:\\other\\program.p"}))
            self.assertEqual("inconclusive", validate(other_path)["status"])
            reused = mutate("reuse", lambda r: r["manifest"]["cases"][0].update({"source_sha256": json.loads((derivation / "report.json").read_text(encoding="utf-8"))["manifest"]["cases"][0]["source_sha256"]}))
            self.assertIn("reuses a derivation source", validate(reused)["errors"][0])
            incomplete = mutate("incomplete", lambda r: r["execution"].update({"complete": False}))
            self.assertEqual("inconclusive", validate(incomplete)["status"])

            tampered_derivation = root / "derivation" / "report.json"
            report = json.loads(tampered_derivation.read_text(encoding="utf-8"))
            report["manifest"]["extra"] = 1
            tampered_derivation.write_text(json.dumps(report), encoding="utf-8")
            good_holdout = self._write_phase(root, "holdout", (9, 10))
            self.assertIn("derivation report differs", stride.validate_stride_holdout(rule_path, tampered_derivation, derivation, good_holdout / "report.json", good_holdout)["errors"][0])

    def test_analysis_requires_a_derivation_report_and_complete_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            holdout = self._write_phase(root, "holdout", (9, 10))
            report = json.loads((holdout / "report.json").read_text(encoding="utf-8"))
            with self.assertRaisesRegex(ValueError, "derivation stride report"):
                stride.analyze_stride(report, holdout)

            derivation = self._write_phase(root, "derivation", range(2, 9))
            report = json.loads((derivation / "report.json").read_text(encoding="utf-8"))
            (derivation / report["cells"]["count-sequence-n4"][0]["artifacts"]["r_code"]["path"]).unlink()
            analysis = stride.analyze_stride(report, derivation)
            self.assertEqual("inconclusive", analysis["status"])
            self.assertTrue(analysis["errors"])


class CliTests(unittest.TestCase):
    def _run(self, *arguments: str) -> int:
        with patch.object(sys, "argv", ["progress-decompiler", *arguments]):
            return cli.main()

    def test_stride_operations_require_an_explicit_output_and_one_operation(self) -> None:
        with self.assertRaises(SystemExit):
            self._run("--analyze-opcode-stride", "report.json")
        with self.assertRaises(SystemExit):
            self._run("--analyze-opcode-stride", "a.json", "--run-openedge-opcode-stride", "dir", "--output", "out.json")

    def test_analyze_freeze_and_validate_round_trip_without_overwriting(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            pipeline = PipelineTests()
            derivation = pipeline._write_phase(root, "derivation", range(2, 9))
            holdout = pipeline._write_phase(root, "holdout", (9, 10))
            analysis, rule = root / "out" / "analysis.json", root / "out" / "rule.json"

            self.assertEqual(0, self._run("--analyze-opcode-stride", str(derivation / "report.json"), "--output", str(analysis), "--corpus", str(root / "corpus")))
            self.assertEqual(
                0,
                self._run("--freeze-opcode-stride-rule", str(analysis), "--stride-report", str(derivation / "report.json"), "--output", str(rule), "--corpus", str(root / "corpus")),
            )
            validation = root / "out" / "validation.json"
            exit_code = self._run(
                "--validate-opcode-stride-holdout", str(holdout / "report.json"),
                "--stride-rule", str(rule), "--stride-rule-sha256", stride.file_sha256(rule),
                "--stride-derivation-report", str(derivation / "report.json"),
                "--output", str(validation), "--corpus", str(root / "corpus"),
            )
            self.assertEqual(0, exit_code)
            self.assertEqual("pass", json.loads(validation.read_text(encoding="utf-8"))["status"])
            with self.assertRaises(SystemExit):
                self._run("--analyze-opcode-stride", str(derivation / "report.json"), "--output", str(analysis), "--corpus", str(root / "corpus"))


if __name__ == "__main__":
    unittest.main()


# --------------------------------------------------------------------------------------------
# Target-record stack
# --------------------------------------------------------------------------------------------

TARGET_INIT_START = 1800  # synthetic fixed:init offset; the id stack ends 60 bytes into it
TARGET_STRIDE = 112


def _target_file(numbers: list[int], *, tamper: dict | None = None, stride: int = TARGET_STRIDE, id_offset: int = 14) -> bytes:
    """Synthetic R-code whose statement ids form a contiguous stack across segment boundaries."""
    data = bytearray(3000)
    data[:4] = RCODE_MAGIC
    struct.pack_into("<I", data, 0x38, 64)
    # text 200..400, debug 400..1600, a 200-byte gap, init 1800..2800: no two range edges coincide.
    struct.pack_into("<8I", data, 64, 200, 400, TARGET_INIT_START, 200, 200, 1200, 1000, 0)
    newest = TARGET_INIT_START + 60
    for index, number in enumerate(numbers, start=1):
        position = newest - stride * (len(numbers) - index)
        data[position] = number + 1
        data[position + id_offset] = number + 1
    for position, value in (tamper or {}).items():
        data[position] = value
    return bytes(data)


def _statements(numbers: list[int]) -> list[str]:
    return [f"ASSIGN sampleVal{number:02d} = {stride.sequence_literal(index)}." for index, number in enumerate(numbers, start=1)]


def _target_report(root: Path, phase: str, cases: list[tuple[str, str, list[int]]], *, compile_mode="normal", tamper=None, **file_options) -> Path:
    directory = root / phase
    entries, cells = [], {}
    for case_id, group, numbers in cases:
        data = _target_file(numbers, tamper=(tamper or {}).get(case_id), **file_options)
        statements = _statements(numbers)
        entry = {
            "case_id": case_id,
            "group": group,
            "count": len(numbers),
            "mode": "targets",
            "literal": None,
            "anchor": False,
            "statements": statements,
            "source_sha256": sha256(f"{phase}/{case_id}/{statements}".encode()).hexdigest(),
        }
        entries.append(entry)
        runs = []
        for repeat in (1, 2):
            path = directory / "raw-artifacts" / case_id / f"repeat-{repeat}" / "program.r"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            runs.append(
                {
                    "repeat": repeat,
                    "source_sha256": entry["source_sha256"],
                    "artifacts": {
                        "status": "retained",
                        "r_code": {"path": path.relative_to(directory).as_posix(), "size": len(data), "sha256": sha256(data).hexdigest()},
                    },
                }
            )
        cells[case_id] = runs
    report = {
        "format": stride.STRIDE_RESULT_FORMAT,
        "openedge": {"compile_mode": compile_mode, "executable_sha256": CONFIG_SHA, "flags": ["-b"]},
        "manifest": {"phase": phase, "compile_source": "C:\\x\\program.p", "cases": entries},
        "cells": cells,
        "execution": {"scheduled_slots": len(entries) * 2, "accepted_observations": len(entries) * 2, "complete": True},
    }
    (directory / "report.json").write_text(json.dumps(report), encoding="utf-8")
    return directory


def _derivation_cases(counts=range(4, 9)) -> list[tuple[str, str, list[int]]]:
    cases = []
    for count in counts:
        cases.append((f"count-sequence-n{count}", stride.COUNT_SEQUENCE, [1] * count))
        cases.append((f"count-spread-n{count}", stride.COUNT_SPREAD, list(range(1, count + 1))))
    cases.append(("count-literal-n3", stride.COUNT_LITERAL, [1, 1, 1]))
    cases.append(("field-x-n3", stride.FIELD, [2, 2, 2]))
    return cases


class TargetSampleTests(unittest.TestCase):
    def test_statement_variable_numbers_accepts_only_plain_literal_assignments(self) -> None:
        self.assertEqual([3, 12], stride.statement_variable_numbers(["ASSIGN sampleVal03 = 7.", "ASSIGN sampleVal12 = -2."]))
        self.assertEqual([], stride.statement_variable_numbers([]))
        for bad in ("ASSIGN sampleVal01 = sampleVal01 + 1.", "ASSIGN other = 7.", "ASSIGN sampleVal1 = 7."):
            self.assertIsNone(stride.statement_variable_numbers(["ASSIGN sampleVal01 = 7.", bad]))

    def test_target_holdout_cases_are_fresh_and_cover_the_hard_shapes(self) -> None:
        cases = stride.CASES_BY_PHASE["holdout-target"]
        earlier = {
            stride.stride_source(case)
            for phase in ("derivation", "holdout", "holdout-round2", "holdout-round3")
            for case in stride.CASES_BY_PHASE[phase]
        }
        self.assertFalse(any(stride.stride_source(case) in earlier for case in cases))
        self.assertEqual(len(cases), len({stride.stride_source(case) for case in cases}))
        shapes = {case.case_id: stride.statement_variable_numbers(list(case.statements)) for case in cases}
        self.assertTrue(all(numbers for numbers in shapes.values()))
        self.assertTrue(any(len(set(numbers)) == 1 for numbers in shapes.values()))  # one variable repeated
        self.assertTrue(any(numbers != sorted(numbers) for numbers in shapes.values()))  # a permutation
        self.assertTrue(any(len(numbers) > 8 for numbers in shapes.values()))  # beyond the spread counts
        self.assertIn(12, [n for numbers in shapes.values() for n in numbers])
        self.assertFalse(any(numbers == list(range(1, len(numbers) + 1)) for numbers in shapes.values()))  # never identity

    def test_targets_mode_validates_its_variables(self) -> None:
        with self.assertRaises(ValueError):
            StrideCase("x", "g", 2, "sampleVal01", None, "targets", ("sampleVal01",))
        with self.assertRaises(ValueError):
            StrideCase("x", "g", 1, "sampleVal01", None, "targets", ("nope",))
        with self.assertRaises(ValueError):
            StrideCase("x", "g", 1, "sampleVal01", 1, "literal", ("sampleVal01",))
        case = StrideCase("x", "g", 2, "sampleVal01", None, "targets", ("sampleVal07", "sampleVal02"))
        self.assertEqual(
            (f"ASSIGN sampleVal07 = {stride.sequence_literal(1)}.", f"ASSIGN sampleVal02 = {stride.sequence_literal(2)}."),
            case.statements,
        )


class TargetRecordTests(unittest.TestCase):
    def _freeze(self, root: Path, **options) -> tuple[Path, Path, dict]:
        derivation = _target_report(root, "derivation", _derivation_cases(), **options)
        report = json.loads((derivation / "report.json").read_text(encoding="utf-8"))
        analysis = stride.analyze_target_records(report, derivation)
        analysis_path = root / "analysis.json"
        analysis_path.write_text(json.dumps(analysis), encoding="utf-8")
        rule = stride.freeze_target_rule(
            analysis,
            analysis_sha256=stride.file_sha256(analysis_path),
            report_sha256=stride.file_sha256(derivation / "report.json"),
        )
        rule_path = root / "rule.json"
        rule_path.write_text(json.dumps(rule), encoding="utf-8")
        return derivation, rule_path, analysis

    def test_analysis_rediscovers_stride_offsets_anchor_and_id_encoding(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            _derivation, _rule, analysis = self._freeze(Path(temporary_directory))

            self.assertEqual("complete", analysis["status"], analysis.get("reason"))
            self.assertEqual(TARGET_STRIDE, analysis["stride"])
            self.assertEqual([0, 14], analysis["record_offsets"])
            self.assertEqual({"range_id": "fixed:init", "edge": "start", "relative_offset": 60}, analysis["anchor"])
            self.assertEqual({"kind": "declaration-number-plus-constant", "constant": 1, "width_bytes": 1}, analysis["id_encoding"])
            self.assertEqual([4, 5, 6, 7, 8], analysis["discovery_cases"])
            self.assertEqual(0, analysis["verification"]["inconsistent_bytes"])
            self.assertGreater(analysis["verification"]["checked_bytes"], 100)
            self.assertEqual({"count-literal", "count-sequence", "count-spread", "field"}, set(analysis["verification"]["cases_by_group"]))
            # Every alternative anchor is a different edge that lands on the same file position.
            newest = TARGET_INIT_START + 60
            starts = {"fixed:text": 200, "fixed:debug": 400, "fixed:init": TARGET_INIT_START}
            ends = {"fixed:text": 400, "fixed:debug": 1600, "fixed:init": 2800}
            for alternative in analysis["anchor_alternatives"]:
                edge = (starts if alternative["edge"] == "start" else ends)[alternative["range_id"]]
                self.assertEqual(newest, edge + alternative["relative_offset"])

    def test_analysis_is_inconclusive_without_enough_spread_cases_or_with_a_broken_stack(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            few = _target_report(root, "derivation", _derivation_cases(range(4, 6)))
            report = json.loads((few / "report.json").read_text(encoding="utf-8"))
            analysis = stride.analyze_target_records(report, few)
            self.assertEqual("inconclusive", analysis["status"])
            self.assertIn("three spread cases", analysis["reason"])

            broken = _target_report(root, "broken", _derivation_cases(), tamper={"count-spread-n6": {TARGET_INIT_START + 60 - TARGET_STRIDE * 2: 0x55}})
            report = json.loads((broken / "report.json").read_text(encoding="utf-8"))
            report["manifest"]["phase"] = "derivation"  # the helper names the phase after the directory
            analysis = stride.analyze_target_records(report, broken)
            self.assertEqual("inconclusive", analysis["status"])

            holdout = _target_report(root, "holdout-target", [("target-a", "target", [3, 1, 2])])
            report = json.loads((holdout / "report.json").read_text(encoding="utf-8"))
            with self.assertRaisesRegex(ValueError, "derivation stride report"):
                stride.analyze_target_records(report, holdout)

    def test_a_wrong_id_constant_in_one_derivation_case_blocks_the_freeze(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            newest = TARGET_INIT_START + 60
            tamper = {"field-x-n3": {newest: 99}}
            derivation = _target_report(root, "derivation", _derivation_cases(), tamper=tamper)
            report = json.loads((derivation / "report.json").read_text(encoding="utf-8"))
            analysis = stride.analyze_target_records(report, derivation)
            self.assertEqual("inconclusive", analysis["status"])
            self.assertGreater(analysis["verification"]["inconsistent_bytes"], 0)
            with self.assertRaises(ValueError):
                stride.freeze_target_rule(analysis, analysis_sha256="1" * 64, report_sha256="2" * 64)

    def test_holdout_passes_on_permutations_and_repeats_and_fails_on_a_wrong_id(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            derivation, rule_path, _analysis = self._freeze(root)
            cases = [
                ("target-perm-n3", "target", [3, 1, 2]),
                ("target-perm-n9", "target", [5, 2, 9, 1, 7, 3, 8, 4, 6]),
                ("target-repeat-n10", "target", [4, 4, 9, 4, 2, 9, 2, 4, 12, 12]),
                ("target-single-n11", "target", [12] * 11),
            ]
            holdout = _target_report(root, "holdout-target", cases)
            good = stride.validate_target_holdout(
                rule_path, derivation / "report.json", derivation, holdout / "report.json", holdout,
                rule_sha256=stride.file_sha256(rule_path),
            )
            self.assertEqual("pass", good["status"], good["errors"] or [i for i in good["items"] if i["status"] != "pass"])
            self.assertEqual((8, 0), (good["gated_items"], good["failed_items"]))

            position = TARGET_INIT_START + 60 - TARGET_STRIDE * 4 + 14  # second field of statement 6 of the n10 case
            wrong = _target_report(root, "wrong", cases, tamper={"target-repeat-n10": {position: 0x20}})
            report = json.loads((wrong / "report.json").read_text(encoding="utf-8"))
            report["manifest"]["phase"] = "holdout-target"
            (wrong / "report.json").write_text(json.dumps(report), encoding="utf-8")
            failed = stride.validate_target_holdout(rule_path, derivation / "report.json", derivation, wrong / "report.json", wrong)
            self.assertEqual("fail", failed["status"])
            bad = [item for item in failed["items"] if item["status"] == "fail"]
            self.assertEqual(["target:target-repeat-n10"], [item["item"] for item in bad])
            self.assertEqual(6, bad[0]["mismatches"][0]["statement"])

    def test_holdout_refuses_a_different_stride_or_id_offset_than_the_rule(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            derivation, rule_path, _analysis = self._freeze(root)
            for name, options in (("stride", {"stride": 120}), ("offset", {"id_offset": 15})):
                holdout = _target_report(root, f"holdout-{name}", [("target-a", "target", [5, 2, 9, 1, 7])], **options)
                report = json.loads((holdout / "report.json").read_text(encoding="utf-8"))
                report["manifest"]["phase"] = "holdout-target"
                (holdout / "report.json").write_text(json.dumps(report), encoding="utf-8")
                result = stride.validate_target_holdout(rule_path, derivation / "report.json", derivation, holdout / "report.json", holdout)
                self.assertEqual("fail", result["status"], name)

    def test_holdout_integrity_failures_are_inconclusive(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            derivation, rule_path, _analysis = self._freeze(root)

            def validate(directory: Path, **keyword):
                return stride.validate_target_holdout(rule_path, derivation / "report.json", derivation, directory / "report.json", directory, **keyword)

            def build(name: str, change=None, cases=None) -> Path:
                directory = _target_report(root, name, cases or [("target-a", "target", [3, 1, 2])])
                report = json.loads((directory / "report.json").read_text(encoding="utf-8"))
                report["manifest"]["phase"] = "holdout-target"
                if change:
                    change(report)
                (directory / "report.json").write_text(json.dumps(report), encoding="utf-8")
                return directory

            self.assertEqual("pass", validate(build("ok"))["status"])
            self.assertIn("SHA-256 differs", validate(build("hash"), rule_sha256="0" * 64)["errors"][0])
            self.assertIn("profile or source path", validate(build("profile", lambda r: r["openedge"].update({"compile_mode": "min-size"})))["errors"][0])
            self.assertIn("profile or source path", validate(build("path", lambda r: r["manifest"].update({"compile_source": "D:\\x\\program.p"})))["errors"][0])
            derivation_hash = json.loads((derivation / "report.json").read_text(encoding="utf-8"))["manifest"]["cases"][0]["source_sha256"]
            self.assertIn("reuses a derivation source", validate(build("reuse", lambda r: r["manifest"]["cases"][0].update({"source_sha256": derivation_hash})))["errors"][0])
            self.assertEqual("inconclusive", validate(build("partial", lambda r: r["execution"].update({"complete": False})))["status"])
            wrong_phase = build("phase", lambda r: r["manifest"].update({"phase": "holdout"}))
            self.assertIn("holdout-target", validate(wrong_phase)["errors"][0])

            tampered = derivation / "report.json"
            report = json.loads(tampered.read_text(encoding="utf-8"))
            report["manifest"]["extra"] = 1
            tampered.write_text(json.dumps(report), encoding="utf-8")
            self.assertIn("derivation report differs", validate(build("late"))["errors"][0])

    def test_target_cli_round_trip_and_no_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            derivation = _target_report(root, "derivation", _derivation_cases())
            holdout = _target_report(root, "holdout-target", [("target-a", "target", [3, 1, 2]), ("target-b", "target", [12, 12, 5, 1])])
            analysis, rule, validation = root / "out" / "a.json", root / "out" / "r.json", root / "out" / "v.json"
            corpus = ["--corpus", str(root / "corpus")]

            def run(*arguments: str) -> int:
                with patch.object(sys, "argv", ["progress-decompiler", *arguments, *corpus]):
                    return cli.main()

            self.assertEqual(0, run("--analyze-opcode-target-records", str(derivation / "report.json"), "--output", str(analysis)))
            self.assertEqual(
                0,
                run("--freeze-opcode-target-rule", str(analysis), "--stride-report", str(derivation / "report.json"), "--output", str(rule)),
            )
            self.assertEqual(
                0,
                run(
                    "--validate-opcode-target-holdout", str(holdout / "report.json"),
                    "--stride-rule", str(rule), "--stride-rule-sha256", stride.file_sha256(rule),
                    "--stride-derivation-report", str(derivation / "report.json"), "--output", str(validation),
                ),
            )
            self.assertEqual("pass", json.loads(validation.read_text(encoding="utf-8"))["status"])
            with self.assertRaises(SystemExit):
                run("--analyze-opcode-target-records", str(derivation / "report.json"), "--output", str(analysis))
            with self.assertRaises(SystemExit):
                run("--freeze-opcode-target-rule", str(analysis), "--output", str(root / "out" / "x.json"))
