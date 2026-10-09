"""CLI entrypoint for Phase 0 inspection."""

from __future__ import annotations

import argparse
from pathlib import Path

from .report import build_inspection_report, write_json_report
from .samples import compare_compiled_samples, write_controlled_samples
from .validation import CompilerConfigurationError, validate_controlled_samples
from .binary_diff import diff_r_code
from .openedge import (
    OpenEdgeConfig,
    OpenEdgeConfigurationError,
    run_openedge_experiments,
    run_stability_experiments,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect Progress/OpenEdge R-code without executing it.")
    parser.add_argument("--corpus", type=Path, default=Path("referencias"))
    parser.add_argument("--r-code", type=Path, default=Path("referencias/matador.r"))
    parser.add_argument("--output", type=Path, default=Path("out/matador.relatorio.json"))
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
    parser.add_argument("--openedge-executable", type=Path)
    parser.add_argument("--openedge-dlc", type=Path)
    parser.add_argument("--openedge-wrkdir", type=Path)
    parser.add_argument("--openedge-timeout", type=int, default=120)
    parser.add_argument("--openedge-version", default="unknown")
    parser.add_argument("--run-openedge-stability", type=Path)
    parser.add_argument("--openedge-repeats", type=int, default=5)
    parser.add_argument("--openedge-batches", type=int, default=2)
    parser.add_argument("--freeze-literal-hypothesis", type=Path)
    parser.add_argument("--stability-report", type=Path)
    parser.add_argument("--literal-rule-output", type=Path)
    parser.add_argument("--validate-literal-holdout", type=Path)
    parser.add_argument("--literal-rule", type=Path)
    parser.add_argument("--literal-rule-sha256")
    args = parser.parse_args()

    if args.write_controlled_samples:
        manifest = write_controlled_samples(args.write_controlled_samples)
        print(f"Wrote {len(manifest['samples'])} CP850 controlled samples to {args.write_controlled_samples}")
        return 0
    if args.freeze_literal_hypothesis:
        if args.stability_report is None or args.literal_rule_output is None:
            parser.error("--stability-report and --literal-rule-output are required with --freeze-literal-hypothesis")
        from .literal_hypothesis import build_frozen_rule, file_sha256, write_rule
        report = __import__("json").loads(args.stability_report.read_text(encoding="utf-8"))
        rule = build_frozen_rule(report, file_sha256(args.stability_report))
        digest = write_rule(args.literal_rule_output, rule)
        print(f"Wrote frozen literal rule {args.literal_rule_output}: {digest}")
        return 0
    if args.compare_controlled_samples:
        if args.compiled_r_code_dir is None:
            parser.error("--compiled-r-code-dir is required with --compare-controlled-samples")
        results = compare_compiled_samples(args.compare_controlled_samples, args.compiled_r_code_dir)
        write_json_report(args.output, {"result_class": "metadata", "samples": results})
        print(f"Wrote {args.output}: {len(results)} controlled-sample comparisons")
        return 0
    if args.validate_controlled_samples:
        if args.compiler_config is None:
            parser.error("--compiler-config is required with --validate-controlled-samples")
        try:
            results = validate_controlled_samples(args.validate_controlled_samples, args.compiler_config)
        except CompilerConfigurationError as error:
            parser.error(str(error))
        write_json_report(args.output, {"result_class": "metadata", "samples": results})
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
        write_json_report(args.output, report)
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
            )
        except OpenEdgeConfigurationError as error:
            parser.error(str(error))
        write_json_report(args.output, report)
        print(f"Wrote {args.output}: {len(report['experiments'])} OpenEdge experiments")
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
            )
        except (OpenEdgeConfigurationError, ValueError) as error:
            parser.error(str(error))
        write_json_report(args.output, report)
        print(f"Wrote {args.output}: {len(report['runs'])} OpenEdge stability runs")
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
            )
        except (OpenEdgeConfigurationError, ValueError) as error:
            parser.error(str(error))
        write_json_report(args.output, report)
        print(f"Wrote {args.output}: {report['summary']['status']}")
        return 0

    report = build_inspection_report(args.corpus, args.r_code)
    write_json_report(args.output, report)
    print(f"Wrote {args.output}: {len(report['procedures'])} structural procedure names")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
