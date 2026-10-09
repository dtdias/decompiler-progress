"""CLI entrypoint for Phase 0 inspection."""

from __future__ import annotations

import argparse
from pathlib import Path

from .report import build_inspection_report, write_json_report


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect Progress/OpenEdge R-code without executing it.")
    parser.add_argument("--corpus", type=Path, default=Path("referencias"))
    parser.add_argument("--r-code", type=Path, default=Path("referencias/matador.r"))
    parser.add_argument("--output", type=Path, default=Path("out/matador.relatorio.json"))
    args = parser.parse_args()

    report = build_inspection_report(args.corpus, args.r_code)
    write_json_report(args.output, report)
    print(f"Wrote {args.output}: {len(report['procedures'])} structural procedure names")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
