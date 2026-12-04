"""CLI entrypoint for Phase 0 inspection."""

from __future__ import annotations

import argparse
from pathlib import Path

from .config import load_config
from .corpus import inspect_corpus
from .generated_source_validation import promote_result_class, validate_generated_source
from .report import build_inspection_report, write_json_report
from .samples import compare_compiled_samples, write_controlled_samples
from .samples import assert_safe_output_directory
from .reconstruction import write_documentary_reconstruction
from .text_candidates import TEXT_FILE_SUFFIX, record_text_candidates, write_text_candidates
from .inspection_service import plan_output_paths
from .validation import CompilerConfigurationError, validate_controlled_samples
from .binary_diff import diff_r_code
from .openedge import (
    OpenEdgeConfig,
    OpenEdgeConfigurationError,
    run_assign_instruction_experiments,
    run_assign_instruction_holdouts,
    run_assign_instruction_path_matrix_experiments,
    run_assign_instruction_path_matrix_holdout_experiments,
    run_assign_operand_experiments,
    run_assign_operand_holdouts,
    run_openedge_experiments,
    run_opcode_boundary_holdout_experiments,
    run_opcode_count_aligned_derivation_experiments,
    run_opcode_count_aligned_holdout_experiments,
    run_opcode_count_path_matrix_experiments,
    run_opcode_count_path_matrix_holdout_experiments,
    validate_opcode_count_path_matrix,
    validate_assign_instruction_path_matrix,
    run_opcode_count_derivation_experiments,
    run_opcode_count_holdout_experiments,
    run_opcode_holdout_experiments,
    run_stability_experiments,
)
from .opcode_battery import (
    analyze_retained_openedge_report,
    freeze_opcode_candidate,
    validate_opcode_holdout,
)
from .retained_evidence import (
    analyze_retained_assign_instruction_path_matrix,
    revalidate_retained_assign_report,
)
from .procedure_link_audit import audit_retained_procedure_links
from .opcode_stride import (
    PHASES as STRIDE_PHASES,
    analyze_stride,
    analyze_target_records,
    file_sha256 as stride_file_sha256,
    freeze_stride_rule,
    freeze_target_rule,
    run_stride_matrix,
    validate_stride_holdout,
    validate_target_holdout,
)
from .recon import freeze_plan as freeze_reconstruction_plan, run_reconstruction_holdout


def _write_stride_json(path: Path, payload: dict[str, object], corpus: Path) -> None:
    """Write stride evidence as sorted UTF-8 JSON; never inside the reference corpus; never overwrite."""
    import json

    assert_safe_output_directory(path.resolve().parent, corpus)
    if path.exists():
        raise ValueError(f"output already exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(payload, indent=2, sort_keys=True, default=str) + "\n").encode("utf-8"))


def _run_assign_reconstruction(parser: argparse.ArgumentParser, args: argparse.Namespace, corpus: Path) -> int:
    """Decode one R-code of the validated ASSIGN-literal family and write the reconstructed .p (CP850)."""
    from .assign_decoder import decode_assign_literals
    from .assign_generator import generate_source
    from .encoding import write_reconstructed_source

    try:
        data = args.reconstruct_assign_literals.read_bytes()
        assert_safe_output_directory(args.output.resolve().parent, corpus)
        if args.output.exists():
            raise ValueError(f"output already exists: {args.output}")
        result = decode_assign_literals(data)
        if result.program is None:
            print(f"Refused {args.reconstruct_assign_literals}: unknown ({result.reason}); nothing written")
            return 1
        args.output.parent.mkdir(parents=True, exist_ok=True)
        write_reconstructed_source(args.output, generate_source(result.program))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    program = result.program
    print(
        f"Wrote {args.output}: {program.count} statement(s), profile {program.profile}. Result class: "
        "family-validated (decoder and generator recompiled byte-identical on a fresh holdout of this "
        "sample family only; this file was not recompiled). Assumptions: " + "; ".join(program.assumptions)
    )
    return 0


def _run_stride_operation(parser: argparse.ArgumentParser, args: argparse.Namespace, corpus: Path) -> int:
    import json

    try:
        if args.freeze_reconstruction_plan:
            if args.reconstruction_derivation_reports is None:
                parser.error("--reconstruction-derivation-reports NORMAL MIN_SIZE is required with --freeze-reconstruction-plan")
            normal_report, min_size_report = args.reconstruction_derivation_reports
            plan = freeze_reconstruction_plan({"normal": normal_report, "min-size": min_size_report})
            _write_stride_json(args.output, plan, corpus)
            print(f"Wrote {args.output}: reconstruction plan frozen; SHA-256 {stride_file_sha256(args.output)}")
            return 0
        if args.run_openedge_reconstruction is not None:
            required = (args.openedge_executable, args.openedge_dlc, args.openedge_wrkdir)
            if any(value is None for value in required) or args.reconstruction_plan is None or args.stride_compile_directory is None:
                parser.error(
                    "--openedge-executable, --openedge-dlc, --openedge-wrkdir, --reconstruction-plan and "
                    "--stride-compile-directory are required"
                )
            report = run_reconstruction_holdout(
                args.run_openedge_reconstruction,
                OpenEdgeConfig(
                    executable=args.openedge_executable,
                    dlc=args.openedge_dlc,
                    wrkdir=args.openedge_wrkdir,
                    timeout_seconds=args.openedge_timeout,
                    version=args.openedge_version,
                ),
                args.reconstruction_plan,
                compile_mode=args.opcode_count_compile_mode,
                compile_directory=args.stride_compile_directory,
                corpus_directory=corpus,
                plan_sha256=args.reconstruction_plan_sha256,
            )
            _write_stride_json(args.output, report, corpus)
            print(
                f"Wrote {args.output}: reconstruction {report['status']} ({args.opcode_count_compile_mode}) "
                f"{report.get('failed_items', 0)} failed of {report.get('gated_items', 0)} gated items"
            )
            return 0 if report["status"] == "pass" else 1
        if args.run_openedge_opcode_stride is not None:
            required = (args.openedge_executable, args.openedge_dlc, args.openedge_wrkdir)
            if any(value is None for value in required):
                parser.error("--openedge-executable, --openedge-dlc, and --openedge-wrkdir are required")
            report = run_stride_matrix(
                args.run_openedge_opcode_stride,
                OpenEdgeConfig(
                    executable=args.openedge_executable,
                    dlc=args.openedge_dlc,
                    wrkdir=args.openedge_wrkdir,
                    timeout_seconds=args.openedge_timeout,
                    version=args.openedge_version,
                ),
                compile_mode=args.opcode_count_compile_mode,
                corpus_directory=corpus,
                phase=args.stride_phase,
                compile_directory=args.stride_compile_directory,
            )
            _write_stride_json(args.output, report, corpus)
            execution = report["execution"]
            print(
                f"Wrote {args.output}: stride {args.stride_phase} ({args.opcode_count_compile_mode}) "
                f"{execution['accepted_observations']}/{execution['scheduled_slots']} compilations"
            )
            return 0 if execution["complete"] else 1
        if args.analyze_opcode_stride is not None:
            report = json.loads(args.analyze_opcode_stride.read_text(encoding="utf-8"))
            analysis = analyze_stride(report, args.analyze_opcode_stride.resolve().parent)
            _write_stride_json(args.output, analysis, corpus)
            print(f"Wrote {args.output}: stride analysis {analysis['status']}")
            return 0 if analysis["status"] == "complete" else 1
        if args.freeze_opcode_stride_rule is not None:
            if args.stride_report is None:
                parser.error("--stride-report is required with --freeze-opcode-stride-rule")
            analysis = json.loads(args.freeze_opcode_stride_rule.read_text(encoding="utf-8"))
            rule = freeze_stride_rule(
                analysis,
                analysis_sha256=stride_file_sha256(args.freeze_opcode_stride_rule),
                report_sha256=stride_file_sha256(args.stride_report),
            )
            _write_stride_json(args.output, rule, corpus)
            print(f"Wrote {args.output}: frozen stride rule; SHA-256 {stride_file_sha256(args.output)}")
            return 0
        if args.analyze_opcode_target_records is not None:
            report = json.loads(args.analyze_opcode_target_records.read_text(encoding="utf-8"))
            analysis = analyze_target_records(report, args.analyze_opcode_target_records.resolve().parent)
            _write_stride_json(args.output, analysis, corpus)
            print(f"Wrote {args.output}: target-record analysis {analysis['status']}")
            return 0 if analysis["status"] == "complete" else 1
        if args.freeze_opcode_target_rule is not None:
            if args.stride_report is None:
                parser.error("--stride-report is required with --freeze-opcode-target-rule")
            analysis = json.loads(args.freeze_opcode_target_rule.read_text(encoding="utf-8"))
            rule = freeze_target_rule(
                analysis,
                analysis_sha256=stride_file_sha256(args.freeze_opcode_target_rule),
                report_sha256=stride_file_sha256(args.stride_report),
            )
            _write_stride_json(args.output, rule, corpus)
            print(f"Wrote {args.output}: frozen target-record rule; SHA-256 {stride_file_sha256(args.output)}")
            return 0
        if args.stride_rule is None or args.stride_derivation_report is None:
            parser.error("--stride-rule and --stride-derivation-report are required for validation")
        if args.validate_opcode_target_holdout is not None:
            validation = validate_target_holdout(
                args.stride_rule,
                args.stride_derivation_report,
                args.stride_derivation_report.resolve().parent,
                args.validate_opcode_target_holdout,
                args.validate_opcode_target_holdout.resolve().parent,
                rule_sha256=args.stride_rule_sha256,
            )
            _write_stride_json(args.output, validation, corpus)
            print(
                f"Wrote {args.output}: target holdout {validation['status']} "
                f"({validation.get('failed_items', 0)} failed of {validation.get('gated_items', 0)} gated items)"
            )
            return 0 if validation["status"] == "pass" else 1
        validation = validate_stride_holdout(
            args.stride_rule,
            args.stride_derivation_report,
            args.stride_derivation_report.resolve().parent,
            args.validate_opcode_stride_holdout,
            args.validate_opcode_stride_holdout.resolve().parent,
            rule_sha256=args.stride_rule_sha256,
        )
        _write_stride_json(args.output, validation, corpus)
        print(
            f"Wrote {args.output}: stride holdout {validation['status']} "
            f"({validation.get('failed_items', 0)} failed of {validation.get('gated_items', 0)} gated items)"
        )
        return 0 if validation["status"] == "pass" else 1
    except (OpenEdgeConfigurationError, OSError, ValueError, KeyError) as error:
        parser.error(f"stride operation failed: {error}")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect Progress/OpenEdge R-code without executing it.")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--corpus", type=Path)
    parser.add_argument("--inspect-corpus", action="store_true")
    parser.add_argument("--screen-procedure-targets", type=Path, metavar="OUTPUT_JSON")
    parser.add_argument("--r-code", type=Path, action="append")
    parser.add_argument("--function-behaviour-gate", type=Path, metavar="OUTPUT_DIR")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--source-output", type=Path)
    parser.add_argument("--conflict-policy", choices=("fail", "suffix"))
    parser.add_argument("--line-ending", choices=("crlf", "lf"))
    parser.add_argument("--write-controlled-samples", type=Path)
    parser.add_argument("--compare-controlled-samples", type=Path)
    parser.add_argument("--compiled-r-code-dir", type=Path)
    parser.add_argument("--validate-controlled-samples", type=Path)
    parser.add_argument("--compiler-config", type=Path)
    parser.add_argument("--diff-r-code", nargs=2, type=Path, metavar=("LEFT", "RIGHT"))
    parser.add_argument("--diff-max-bytes", type=int, default=4 * 1024 * 1024)
    parser.add_argument("--diff-max-hunks", type=int, default=200)
    parser.add_argument("--diff-context-bytes", type=int, default=16)
    parser.add_argument("--run-openedge-experiments", type=Path)
    parser.add_argument("--run-openedge-opcode-holdout", type=Path)
    parser.add_argument("--run-openedge-opcode-boundary-holdout", type=Path)
    parser.add_argument("--run-openedge-opcode-count-derivation", type=Path)
    parser.add_argument("--run-openedge-opcode-count-holdout", type=Path)
    parser.add_argument("--run-openedge-opcode-count-aligned-derivation", type=Path)
    parser.add_argument("--run-openedge-opcode-count-aligned-holdout", type=Path)
    parser.add_argument("--run-openedge-opcode-count-path-matrix", type=Path)
    parser.add_argument("--run-openedge-opcode-count-path-holdout", type=Path)
    parser.add_argument("--validate-opcode-count-path-matrix", type=Path)
    parser.add_argument("--validate-assign-instruction-path-matrix", type=Path)
    parser.add_argument("--opcode-count-compile-mode", choices=("normal", "min-size"), default="normal")
    parser.add_argument("--openedge-executable", type=Path)
    parser.add_argument("--openedge-dlc", type=Path)
    parser.add_argument("--openedge-wrkdir", type=Path)
    parser.add_argument("--openedge-timeout", type=int, default=120)
    parser.add_argument("--openedge-version", default="unknown")
    parser.add_argument("--retain-openedge-artifacts", action="store_true")
    parser.add_argument("--run-openedge-stability", type=Path)
    parser.add_argument("--run-openedge-assign-operands", type=Path)
    parser.add_argument("--openedge-repeats", type=int, default=5)
    parser.add_argument("--openedge-batches", type=int, default=2)
    parser.add_argument("--freeze-literal-hypothesis", type=Path)
    parser.add_argument("--stability-report", type=Path)
    parser.add_argument("--literal-rule-output", type=Path)
    parser.add_argument("--validate-literal-holdout", type=Path)
    parser.add_argument("--literal-rule", type=Path)
    parser.add_argument("--literal-rule-sha256")
    parser.add_argument("--write-assign-operand-holdouts", type=Path)
    parser.add_argument("--freeze-assign-operand-hypothesis", type=Path)
    parser.add_argument("--assign-operand-evidence-report", type=Path)
    parser.add_argument("--assign-operand-holdout-manifest", type=Path)
    parser.add_argument("--assign-operand-rule-output", type=Path)
    parser.add_argument("--validate-assign-operand-holdouts", type=Path)
    parser.add_argument("--assign-operand-rule", type=Path)
    parser.add_argument("--assign-operand-rule-sha256")
    parser.add_argument("--run-openedge-assign-instruction-frame", type=Path)
    parser.add_argument("--run-openedge-assign-instruction-path-derivation", type=Path)
    parser.add_argument("--run-openedge-assign-instruction-path-holdout", type=Path)
    parser.add_argument("--write-assign-instruction-holdouts", type=Path)
    parser.add_argument("--freeze-assign-instruction-frame", type=Path)
    parser.add_argument("--assign-instruction-evidence-report", type=Path)
    parser.add_argument("--assign-instruction-holdout-manifest", type=Path)
    parser.add_argument("--assign-instruction-rule-output", type=Path)
    parser.add_argument("--validate-assign-instruction-holdouts", type=Path)
    parser.add_argument("--assign-instruction-rule", type=Path)
    parser.add_argument("--assign-instruction-rule-sha256")
    parser.add_argument("--revalidate-retained-report", type=Path)
    parser.add_argument("--analyze-assign-instruction-path-matrix", type=Path)
    parser.add_argument("--audit-retained-procedure-links", type=Path)
    parser.add_argument("--retained-artifacts-root", type=Path)
    parser.add_argument("--analyze-retained-openedge-report", type=Path)
    parser.add_argument("--freeze-opcode-candidate", type=Path)
    parser.add_argument("--opcode-candidate-rule-output", type=Path)
    parser.add_argument("--validate-opcode-holdout", type=Path)
    parser.add_argument("--opcode-candidate-rule", type=Path)
    parser.add_argument("--opcode-candidate-rule-sha256")
    parser.add_argument("--run-openedge-opcode-stride", type=Path, metavar="OUTPUT_DIRECTORY")
    parser.add_argument("--stride-phase", choices=STRIDE_PHASES, default="derivation")
    parser.add_argument("--stride-compile-directory", type=Path)
    parser.add_argument("--analyze-opcode-stride", type=Path, metavar="DERIVATION_REPORT")
    parser.add_argument("--freeze-opcode-stride-rule", type=Path, metavar="ANALYSIS")
    parser.add_argument("--stride-report", type=Path, help="derivation report the analysis came from")
    parser.add_argument("--validate-opcode-stride-holdout", type=Path, metavar="HOLDOUT_REPORT")
    parser.add_argument("--stride-rule", type=Path)
    parser.add_argument("--stride-rule-sha256")
    parser.add_argument("--stride-derivation-report", type=Path)
    parser.add_argument("--analyze-opcode-target-records", type=Path, metavar="DERIVATION_REPORT")
    parser.add_argument("--freeze-opcode-target-rule", type=Path, metavar="TARGET_ANALYSIS")
    parser.add_argument("--validate-opcode-target-holdout", type=Path, metavar="HOLDOUT_REPORT")
    parser.add_argument("--freeze-reconstruction-plan", action="store_true")
    parser.add_argument(
        "--reconstruction-derivation-reports",
        nargs=2,
        type=Path,
        metavar=("NORMAL_REPORT", "MIN_SIZE_REPORT"),
    )
    parser.add_argument("--reconstruct-assign-literals", type=Path, metavar="R_CODE")
    parser.add_argument("--run-openedge-reconstruction", type=Path, metavar="OUTPUT_DIRECTORY")
    parser.add_argument("--reconstruction-plan", type=Path)
    parser.add_argument("--reconstruction-plan-sha256")
    args = parser.parse_args()
    settings = load_config(args.config, persist_missing=False).settings
    explicit_output = args.output
    args.output = args.output or settings.output_directory / "relatorio.json"
    research_corpus = args.corpus or Path("referencias")

    if args.function_behaviour_gate is not None:
        if not (args.openedge_executable and args.openedge_dlc and args.openedge_wrkdir):
            parser.error("--openedge-executable, --openedge-dlc, and --openedge-wrkdir are required with --function-behaviour-gate")
        try:
            destination = args.function_behaviour_gate
            assert_safe_output_directory(destination, research_corpus)
            paths = args.r_code or sorted(research_corpus.rglob("*.r"))
            if not paths:
                parser.error("--function-behaviour-gate found no .r files; pass --r-code or provide --corpus")
            from .function_gate import run_function_gate

            run_function_gate(
                paths,
                corpus_root=research_corpus,
                output_dir=destination,
                config=OpenEdgeConfig(
                    executable=args.openedge_executable,
                    dlc=args.openedge_dlc,
                    wrkdir=args.openedge_wrkdir,
                    timeout_seconds=args.openedge_timeout,
                    version=args.openedge_version,
                ),
            )
        except (OSError, ValueError, OpenEdgeConfigurationError) as error:
            parser.error(str(error))
        print(f"Wrote function behaviour gate summary to {destination}")
        return 0

    if args.screen_procedure_targets is not None:
        from .procedure_targets import screen_corpus
        try:
            destination = args.screen_procedure_targets
            assert_safe_output_directory(destination.resolve().parent, research_corpus)
            if destination.exists():
                raise ValueError(f"output already exists: {destination}")
            report = screen_corpus(research_corpus)
            destination.parent.mkdir(parents=True, exist_ok=True)
            write_json_report(destination, report, corpus_directory=research_corpus)
        except (OSError, ValueError) as error:
            parser.error(str(error))
        print(f"Wrote {destination}: {report['totals']['blocks']} blocks")
        return 0

    stride_modes = (
        args.run_openedge_opcode_stride,
        args.analyze_opcode_stride,
        args.freeze_opcode_stride_rule,
        args.validate_opcode_stride_holdout,
        args.analyze_opcode_target_records,
        args.freeze_opcode_target_rule,
        args.validate_opcode_target_holdout,
        True if args.freeze_reconstruction_plan else None,
        args.run_openedge_reconstruction,
    )
    if args.reconstruct_assign_literals is not None:
        if any(value is not None for value in stride_modes):
            parser.error("--reconstruct-assign-literals cannot be combined with an opcode stride operation")
        if explicit_output is None:
            parser.error("--output is required: the path of the reconstructed .p")
        return _run_assign_reconstruction(parser, args, research_corpus)
    if any(value is not None for value in stride_modes):
        if sum(value is not None for value in stride_modes) != 1:
            parser.error("choose one opcode stride operation")
        if explicit_output is None:
            parser.error("--output is required for opcode stride operations")
        return _run_stride_operation(parser, args, research_corpus)

    if args.revalidate_retained_report:
        try:
            report = revalidate_retained_assign_report(
                args.revalidate_retained_report,
                artifact_root=args.retained_artifacts_root,
            )
        except (OSError, ValueError) as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        status = "complete" if report["complete"] else "incomplete"
        print(f"Wrote {args.output}: retained evidence {status}")
        return 0 if report["complete"] else 1

    if args.analyze_assign_instruction_path_matrix:
        try:
            report = analyze_retained_assign_instruction_path_matrix(
                args.analyze_assign_instruction_path_matrix,
                artifact_root=args.retained_artifacts_root,
            )
        except (OSError, ValueError) as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        print(f"Wrote {args.output}: ASSIGN path matrix analysis {report['status']}")
        return 0 if report["complete"] else 1

    if args.audit_retained_procedure_links:
        try:
            report = audit_retained_procedure_links(
                args.audit_retained_procedure_links,
                artifact_root=args.retained_artifacts_root,
            )
        except (OSError, ValueError) as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        status = "complete" if report["complete"] else "incomplete"
        print(f"Wrote {args.output}: procedure-link audit {status}")
        return 0 if report["complete"] else 1

    if args.analyze_retained_openedge_report:
        try:
            report = analyze_retained_openedge_report(
                args.analyze_retained_openedge_report,
                artifact_root=args.retained_artifacts_root,
            )
        except (OSError, ValueError) as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        status = "complete" if report["complete"] else "incomplete"
        print(f"Wrote {args.output}: opcode battery analysis {status}")
        return 0 if report["complete"] else 1

    if args.validate_opcode_count_path_matrix:
        try:
            report = validate_opcode_count_path_matrix(
                args.validate_opcode_count_path_matrix,
                artifact_root=args.retained_artifacts_root,
            )
        except (OSError, ValueError) as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        print(f"Wrote {args.output}: count/path matrix {report['status']}")
        return 0 if report["status"] == "pass" else 1

    if args.validate_assign_instruction_path_matrix:
        try:
            report = validate_assign_instruction_path_matrix(
                args.validate_assign_instruction_path_matrix,
                artifact_root=args.retained_artifacts_root,
            )
        except (OSError, ValueError) as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        print(f"Wrote {args.output}: ASSIGN path matrix {report['status']}")
        return 0 if report["status"] == "pass" else 1

    if args.freeze_opcode_candidate:
        if args.opcode_candidate_rule_output is None:
            parser.error("--opcode-candidate-rule-output is required with --freeze-opcode-candidate")
        try:
            rule = freeze_opcode_candidate(args.freeze_opcode_candidate)
        except (OSError, ValueError) as error:
            parser.error(str(error))
        write_json_report(
            args.opcode_candidate_rule_output,
            rule,
            corpus_directory=research_corpus,
        )
        print(f"Wrote frozen opcode candidate {args.opcode_candidate_rule_output}")
        return 0

    if args.validate_opcode_holdout:
        if args.opcode_candidate_rule is None or args.opcode_candidate_rule_sha256 is None:
            parser.error(
                "--opcode-candidate-rule and --opcode-candidate-rule-sha256 are required "
                "with --validate-opcode-holdout"
            )
        try:
            report = validate_opcode_holdout(
                args.opcode_candidate_rule,
                args.validate_opcode_holdout,
                expected_rule_sha256=args.opcode_candidate_rule_sha256,
            )
        except (OSError, ValueError) as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        print(f"Wrote {args.output}: opcode holdout {report['status']}")
        return 0 if report["status"] == "pass" else 1

    if args.inspect_corpus:
        try:
            corpus_report = inspect_corpus(research_corpus)
        except ValueError as error:
            parser.error(str(error))
        report = {"result_class": "metadata", "corpus": corpus_report}
        write_json_report(args.output, report, corpus_directory=research_corpus)
        coverage = report["corpus"]["coverage"]
        print(
            f"Wrote {args.output}: {coverage['r_code_file_count']} R-code files, "
            f"{coverage['matched_pair_count']} matched pairs"
        )
        return 0
    if args.write_controlled_samples:
        manifest = write_controlled_samples(args.write_controlled_samples, corpus_directory=research_corpus)
        print(f"Wrote {len(manifest['samples'])} CP850 controlled samples to {args.write_controlled_samples}")
        return 0
    if args.write_assign_operand_holdouts:
        from .samples import write_assign_operand_holdouts

        manifest = write_assign_operand_holdouts(args.write_assign_operand_holdouts, corpus_directory=research_corpus)
        print(f"Wrote {len(manifest['cases'])} sealed ASSIGN operand holdouts to {args.write_assign_operand_holdouts}")
        return 0
    if args.write_assign_instruction_holdouts:
        from .samples import write_assign_instruction_holdouts

        manifest = write_assign_instruction_holdouts(
            args.write_assign_instruction_holdouts,
            corpus_directory=research_corpus,
        )
        print(
            f"Wrote {len(manifest['cases'])} sealed ASSIGN instruction holdouts "
            f"to {args.write_assign_instruction_holdouts}"
        )
        return 0
    if args.freeze_literal_hypothesis:
        if args.stability_report is None or args.literal_rule_output is None:
            parser.error("--stability-report and --literal-rule-output are required with --freeze-literal-hypothesis")
        from .literal_hypothesis import build_frozen_rule, file_sha256, write_rule
        report = __import__("json").loads(args.stability_report.read_text(encoding="utf-8"))
        rule = build_frozen_rule(report, file_sha256(args.stability_report))
        digest = write_rule(args.literal_rule_output, rule, corpus_directory=research_corpus)
        print(f"Wrote frozen literal rule {args.literal_rule_output}: {digest}")
        return 0
    if args.freeze_assign_operand_hypothesis:
        required = (
            args.assign_operand_evidence_report,
            args.assign_operand_holdout_manifest,
            args.assign_operand_rule_output,
        )
        if any(value is None for value in required):
            parser.error(
                "--assign-operand-evidence-report, --assign-operand-holdout-manifest, "
                "and --assign-operand-rule-output are required with --freeze-assign-operand-hypothesis"
            )
        from .assign_operand_hypothesis import build_frozen_rule, file_sha256, write_rule

        report = __import__("json").loads(args.assign_operand_evidence_report.read_text(encoding="utf-8"))
        holdout_manifest = __import__("json").loads(args.assign_operand_holdout_manifest.read_text(encoding="utf-8"))
        rule = build_frozen_rule(report, file_sha256(args.assign_operand_evidence_report), holdout_manifest)
        digest = write_rule(args.assign_operand_rule_output, rule, corpus_directory=research_corpus)
        print(f"Wrote frozen ASSIGN operand rule {args.assign_operand_rule_output}: {digest}")
        return 0
    if args.freeze_assign_instruction_frame:
        required = (
            args.assign_instruction_evidence_report,
            args.assign_instruction_holdout_manifest,
            args.assign_instruction_rule_output,
        )
        if any(value is None for value in required):
            parser.error(
                "--assign-instruction-evidence-report, --assign-instruction-holdout-manifest, "
                "and --assign-instruction-rule-output are required with "
                "--freeze-assign-instruction-frame"
            )
        from .assign_instruction_hypothesis import build_frozen_rule, file_sha256, write_rule

        report = __import__("json").loads(args.assign_instruction_evidence_report.read_text(encoding="utf-8"))
        holdout_manifest = __import__("json").loads(args.assign_instruction_holdout_manifest.read_text(encoding="utf-8"))
        rule = build_frozen_rule(report, file_sha256(args.assign_instruction_evidence_report), holdout_manifest)
        digest = write_rule(args.assign_instruction_rule_output, rule, corpus_directory=research_corpus)
        print(f"Wrote frozen ASSIGN instruction-frame rule {args.assign_instruction_rule_output}: {digest}")
        return 0
    if args.compare_controlled_samples:
        if args.compiled_r_code_dir is None:
            parser.error("--compiled-r-code-dir is required with --compare-controlled-samples")
        results = compare_compiled_samples(args.compare_controlled_samples, args.compiled_r_code_dir)
        write_json_report(args.output, {"result_class": "metadata", "samples": results}, corpus_directory=research_corpus)
        print(f"Wrote {args.output}: {len(results)} controlled-sample comparisons")
        return 0
    if args.validate_controlled_samples:
        if args.compiler_config is None:
            parser.error("--compiler-config is required with --validate-controlled-samples")
        try:
            results = validate_controlled_samples(args.validate_controlled_samples, args.compiler_config)
        except CompilerConfigurationError as error:
            parser.error(str(error))
        write_json_report(args.output, {"result_class": "metadata", "samples": results}, corpus_directory=research_corpus)
        print(f"Wrote {args.output}: {len(results)} isolated compiler validations")
        return 0
    if args.diff_r_code:
        report = diff_r_code(
            args.diff_r_code[0],
            args.diff_r_code[1],
            max_bytes=args.diff_max_bytes,
            max_hunks=args.diff_max_hunks,
            context_bytes=args.diff_context_bytes,
        )
        write_json_report(args.output, report, corpus_directory=research_corpus)
        print(f"Wrote {args.output}: {len(report['hunks'])} binary hunks")
        return 0
    if args.run_openedge_experiments:
        required = (args.openedge_executable, args.openedge_dlc, args.openedge_wrkdir)
        if any(value is None for value in required):
            parser.error("--openedge-executable, --openedge-dlc, and --openedge-wrkdir are required")
        try:
            report = run_openedge_experiments(
                args.run_openedge_experiments,
                OpenEdgeConfig(
                    executable=args.openedge_executable,
                    dlc=args.openedge_dlc,
                    wrkdir=args.openedge_wrkdir,
                    timeout_seconds=args.openedge_timeout,
                    version=args.openedge_version,
                ),
                retain_artifacts=args.retain_openedge_artifacts,
                corpus_directory=research_corpus,
            )
        except OpenEdgeConfigurationError as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        print(f"Wrote {args.output}: {len(report['experiments'])} OpenEdge experiments")
        return 0

    if args.run_openedge_opcode_holdout:
        required = (args.openedge_executable, args.openedge_dlc, args.openedge_wrkdir)
        if any(value is None for value in required):
            parser.error("--openedge-executable, --openedge-dlc, and --openedge-wrkdir are required")
        try:
            report = run_opcode_holdout_experiments(
                args.run_openedge_opcode_holdout,
                OpenEdgeConfig(
                    executable=args.openedge_executable,
                    dlc=args.openedge_dlc,
                    wrkdir=args.openedge_wrkdir,
                    timeout_seconds=args.openedge_timeout,
                    version=args.openedge_version,
                ),
                corpus_directory=research_corpus,
            )
        except OpenEdgeConfigurationError as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        print(f"Wrote {args.output}: {len(report['experiments'])} opcode holdout experiments")
        return 0

    if args.run_openedge_opcode_boundary_holdout:
        required = (args.openedge_executable, args.openedge_dlc, args.openedge_wrkdir)
        if any(value is None for value in required):
            parser.error("--openedge-executable, --openedge-dlc, and --openedge-wrkdir are required")
        try:
            report = run_opcode_boundary_holdout_experiments(
                args.run_openedge_opcode_boundary_holdout,
                OpenEdgeConfig(
                    executable=args.openedge_executable,
                    dlc=args.openedge_dlc,
                    wrkdir=args.openedge_wrkdir,
                    timeout_seconds=args.openedge_timeout,
                    version=args.openedge_version,
                ),
                corpus_directory=research_corpus,
            )
        except OpenEdgeConfigurationError as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        print(
            f"Wrote {args.output}: "
            f"{len(report['experiments'])} opcode boundary holdout experiments"
        )
        return 0
    path_matrix_phases = (
        (args.run_openedge_opcode_count_path_matrix, run_opcode_count_path_matrix_experiments, "derivation"),
        (
            args.run_openedge_opcode_count_path_holdout,
            run_opcode_count_path_matrix_holdout_experiments,
            "holdout",
        ),
    )
    selected_path_matrix_phases = [item for item in path_matrix_phases if item[0] is not None]
    if selected_path_matrix_phases:
        if len(selected_path_matrix_phases) != 1:
            parser.error("choose one opcode count/path matrix phase")
        required = (args.openedge_executable, args.openedge_dlc, args.openedge_wrkdir)
        if any(value is None for value in required):
            parser.error("--openedge-executable, --openedge-dlc, and --openedge-wrkdir are required")
        output_directory, runner, phase = selected_path_matrix_phases[0]
        try:
            report = runner(
                output_directory,
                OpenEdgeConfig(
                    executable=args.openedge_executable,
                    dlc=args.openedge_dlc,
                    wrkdir=args.openedge_wrkdir,
                    timeout_seconds=args.openedge_timeout,
                    version=args.openedge_version,
                ),
                compile_mode=args.opcode_count_compile_mode,
                corpus_directory=research_corpus,
            )
        except (OpenEdgeConfigurationError, ValueError) as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        print(
            f"Wrote {args.output}: "
            f"{len(report['manifest']['cells'])} opcode count/path {phase} cells"
        )
        return 0
    count_phases = (
        (args.run_openedge_opcode_count_derivation, run_opcode_count_derivation_experiments, "derivation"),
        (args.run_openedge_opcode_count_holdout, run_opcode_count_holdout_experiments, "holdout"),
        (
            args.run_openedge_opcode_count_aligned_derivation,
            run_opcode_count_aligned_derivation_experiments,
            "aligned-derivation",
        ),
        (
            args.run_openedge_opcode_count_aligned_holdout,
            run_opcode_count_aligned_holdout_experiments,
            "aligned-holdout",
        ),
    )
    selected_count_phases = [item for item in count_phases if item[0] is not None]
    if selected_count_phases:
        if len(selected_count_phases) != 1:
            parser.error("choose one opcode count phase")
        required = (args.openedge_executable, args.openedge_dlc, args.openedge_wrkdir)
        if any(value is None for value in required):
            parser.error("--openedge-executable, --openedge-dlc, and --openedge-wrkdir are required")
        output_directory, runner, phase = selected_count_phases[0]
        try:
            report = runner(
                output_directory,
                OpenEdgeConfig(
                    executable=args.openedge_executable,
                    dlc=args.openedge_dlc,
                    wrkdir=args.openedge_wrkdir,
                    timeout_seconds=args.openedge_timeout,
                    version=args.openedge_version,
                ),
                compile_mode=args.opcode_count_compile_mode,
                corpus_directory=research_corpus,
            )
        except (OpenEdgeConfigurationError, ValueError) as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        print(
            f"Wrote {args.output}: {len(report['experiments'])} opcode count {phase} experiments "
            f"({args.opcode_count_compile_mode})"
        )
        return 0
    if args.run_openedge_stability:
        required = (args.openedge_executable, args.openedge_dlc, args.openedge_wrkdir)
        if any(value is None for value in required):
            parser.error("--openedge-executable, --openedge-dlc, and --openedge-wrkdir are required")
        try:
            report = run_stability_experiments(
                args.run_openedge_stability,
                OpenEdgeConfig(
                    executable=args.openedge_executable,
                    dlc=args.openedge_dlc,
                    wrkdir=args.openedge_wrkdir,
                    timeout_seconds=args.openedge_timeout,
                    version=args.openedge_version,
                ),
                repeats=args.openedge_repeats,
                batches=args.openedge_batches,
                corpus_directory=research_corpus,
            )
        except (OpenEdgeConfigurationError, ValueError) as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        print(f"Wrote {args.output}: {len(report['runs'])} OpenEdge stability runs")
        return 0
    if args.run_openedge_assign_operands:
        required = (args.openedge_executable, args.openedge_dlc, args.openedge_wrkdir)
        if any(value is None for value in required):
            parser.error("--openedge-executable, --openedge-dlc, and --openedge-wrkdir are required")
        try:
            report = run_assign_operand_experiments(
                args.run_openedge_assign_operands,
                OpenEdgeConfig(
                    executable=args.openedge_executable,
                    dlc=args.openedge_dlc,
                    wrkdir=args.openedge_wrkdir,
                    timeout_seconds=args.openedge_timeout,
                    version=args.openedge_version,
                ),
                repeats=args.openedge_repeats,
                batches=args.openedge_batches,
                corpus_directory=research_corpus,
            )
        except (OpenEdgeConfigurationError, ValueError) as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        print(f"Wrote {args.output}: {len(report['runs'])} ASSIGN operand runs")
        return 0
    if args.run_openedge_assign_instruction_frame:
        required = (args.openedge_executable, args.openedge_dlc, args.openedge_wrkdir)
        if any(value is None for value in required):
            parser.error("--openedge-executable, --openedge-dlc, and --openedge-wrkdir are required")
        try:
            report = run_assign_instruction_experiments(
                args.run_openedge_assign_instruction_frame,
                OpenEdgeConfig(
                    executable=args.openedge_executable,
                    dlc=args.openedge_dlc,
                    wrkdir=args.openedge_wrkdir,
                    timeout_seconds=args.openedge_timeout,
                    version=args.openedge_version,
                ),
                repeats=args.openedge_repeats,
                batches=args.openedge_batches,
                corpus_directory=research_corpus,
            )
        except (OpenEdgeConfigurationError, ValueError) as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        print(
            f"Wrote {args.output}: "
            f"{report['instruction_evidence']['status']} ASSIGN instruction-frame evidence"
        )
        return 0
    path_instruction_phases = (
        (
            args.run_openedge_assign_instruction_path_derivation,
            run_assign_instruction_path_matrix_experiments,
            "derivation",
        ),
        (
            args.run_openedge_assign_instruction_path_holdout,
            run_assign_instruction_path_matrix_holdout_experiments,
            "holdout",
        ),
    )
    selected_path_instruction_phases = [
        item for item in path_instruction_phases if item[0] is not None
    ]
    if selected_path_instruction_phases:
        if len(selected_path_instruction_phases) != 1:
            parser.error("choose one ASSIGN instruction path-matrix phase")
        required = (args.openedge_executable, args.openedge_dlc, args.openedge_wrkdir)
        if any(value is None for value in required):
            parser.error("--openedge-executable, --openedge-dlc, and --openedge-wrkdir are required")
        output_directory, runner, phase = selected_path_instruction_phases[0]
        try:
            report = runner(
                output_directory,
                OpenEdgeConfig(
                    executable=args.openedge_executable,
                    dlc=args.openedge_dlc,
                    wrkdir=args.openedge_wrkdir,
                    timeout_seconds=args.openedge_timeout,
                    version=args.openedge_version,
                ),
                repeats=args.openedge_repeats,
                batches=args.openedge_batches,
                corpus_directory=research_corpus,
            )
        except (OpenEdgeConfigurationError, ValueError) as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        print(
            f"Wrote {args.output}: "
            f"{len(report['manifest']['comparisons'])} ASSIGN path-matrix {phase} comparisons"
        )
        return 0
    if args.validate_literal_holdout:
        required = (args.openedge_executable, args.openedge_dlc, args.openedge_wrkdir, args.literal_rule, args.literal_rule_sha256)
        if any(value is None for value in required):
            parser.error("OpenEdge paths, --literal-rule, and --literal-rule-sha256 are required")
        try:
            from .openedge import run_literal_holdout
            report = run_literal_holdout(
                args.literal_rule,
                args.literal_rule_sha256,
                args.validate_literal_holdout,
                OpenEdgeConfig(
                    executable=args.openedge_executable,
                    dlc=args.openedge_dlc,
                    wrkdir=args.openedge_wrkdir,
                    timeout_seconds=args.openedge_timeout,
                    version=args.openedge_version,
                ),
                corpus_directory=research_corpus,
            )
        except (OpenEdgeConfigurationError, ValueError) as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        status = report["summary"]["status"]
        print(f"Wrote {args.output}: {status}")
        return 0 if status == "holdout_prediction_supported" else 2
    if args.validate_assign_operand_holdouts:
        required = (
            args.openedge_executable,
            args.openedge_dlc,
            args.openedge_wrkdir,
            args.assign_operand_rule,
            args.assign_operand_rule_sha256,
        )
        if any(value is None for value in required):
            parser.error(
                "OpenEdge paths, --assign-operand-rule, and --assign-operand-rule-sha256 are required"
            )
        try:
            report = run_assign_operand_holdouts(
                args.assign_operand_rule,
                args.assign_operand_rule_sha256,
                args.validate_assign_operand_holdouts,
                OpenEdgeConfig(
                    executable=args.openedge_executable,
                    dlc=args.openedge_dlc,
                    wrkdir=args.openedge_wrkdir,
                    timeout_seconds=args.openedge_timeout,
                    version=args.openedge_version,
                ),
                repeats=args.openedge_repeats,
                batches=args.openedge_batches,
                corpus_directory=research_corpus,
            )
        except (OpenEdgeConfigurationError, ValueError) as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        status = report["summary"]["status"]
        print(f"Wrote {args.output}: {status}")
        return 0 if status == "holdout_prediction_supported" else 2
    if args.validate_assign_instruction_holdouts:
        required = (
            args.openedge_executable,
            args.openedge_dlc,
            args.openedge_wrkdir,
            args.assign_instruction_rule,
            args.assign_instruction_rule_sha256,
        )
        if any(value is None for value in required):
            parser.error(
                "OpenEdge paths, --assign-instruction-rule, and "
                "--assign-instruction-rule-sha256 are required"
            )
        try:
            report = run_assign_instruction_holdouts(
                args.assign_instruction_rule,
                args.assign_instruction_rule_sha256,
                args.validate_assign_instruction_holdouts,
                OpenEdgeConfig(
                    executable=args.openedge_executable,
                    dlc=args.openedge_dlc,
                    wrkdir=args.openedge_wrkdir,
                    timeout_seconds=args.openedge_timeout,
                    version=args.openedge_version,
                ),
                repeats=args.openedge_repeats,
                batches=args.openedge_batches,
                corpus_directory=research_corpus,
            )
        except (OpenEdgeConfigurationError, ValueError) as error:
            parser.error(str(error))
        write_json_report(args.output, report, corpus_directory=research_corpus)
        status = report["summary"]["status"]
        print(f"Wrote {args.output}: {status}")
        return 0 if status == "holdout_frame_supported" else 2

    if not args.r_code:
        parser.error("--r-code is required for inspection")
    if len(args.r_code) != 1:
        parser.error("--r-code may be repeated only with --function-behaviour-gate")
    line_ending = args.line_ending or settings.line_ending
    r_code = args.r_code[0]
    report = build_inspection_report(r_code, corpus_root=args.corpus, line_ending=line_ending)
    source_output = args.source_output or args.output.parent / f"{r_code.stem}.p"
    text_output = source_output.with_name(f"{source_output.stem}{TEXT_FILE_SUFFIX}")
    conflict_policy = args.conflict_policy or settings.conflict_policy
    openedge_config = None
    if args.openedge_executable is not None and args.openedge_dlc is not None and args.openedge_wrkdir is not None:
        openedge_config = OpenEdgeConfig(
            executable=args.openedge_executable,
            dlc=args.openedge_dlc,
            wrkdir=args.openedge_wrkdir,
            timeout_seconds=args.openedge_timeout,
            version=args.openedge_version,
        )
    try:
        output_path, source_output, text_output = plan_output_paths(
            (args.output, source_output, text_output),
            conflict_policy,
        )
        assert_safe_output_directory(source_output.parent, research_corpus)
        write_documentary_reconstruction(source_output, report, line_ending=line_ending)
        text_record = write_text_candidates(text_output, report, line_ending=line_ending)
        report = record_text_candidates(report, text_record)
        if openedge_config is not None:
            validation = validate_generated_source(source_output, openedge_config)
            report = promote_result_class(report, validation)
        write_json_report(output_path, report, corpus_directory=research_corpus)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(
        f"Wrote {output_path}: {len(report['procedures'])} structural procedure names; "
        f"documentary source {source_output}; text candidates {text_output} ({text_record['count']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
