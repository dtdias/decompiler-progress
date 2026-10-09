"""CLI entrypoint for Phase 0 inspection."""

from __future__ import annotations

import argparse
from pathlib import Path

from .report import build_inspection_report, write_json_report
from .samples import compare_compiled_samples, write_controlled_samples
from .validation import CompilerConfigurationError, validate_controlled_samples
from .binary_diff import diff_r_code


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
    args = parser.parse_args()

    if args.write_controlled_samples:
        manifest = write_controlled_samples(args.write_controlled_samples)
        print(f"Wrote {len(manifest['samples'])} CP850 controlled samples to {args.write_controlled_samples}")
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

    report = build_inspection_report(args.corpus, args.r_code)
    write_json_report(args.output, report)
    print(f"Wrote {args.output}: {len(report['procedures'])} structural procedure names")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
