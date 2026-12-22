"""CLI entry point: k8s-upgrader --source X --target Y"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from . import __version__
from .api_removals import scan as scan_api_removals
from .collector import collect
from .controllers import analyze as analyze_controllers
from .crd_analysis import analyze as analyze_crds
from .llm import LLMError
from .pressure import analyze as analyze_pressure
from .report import generate_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="k8s-upgrader",
        description="Kubernetes upgrade feasibility, compatibility, and risk assessment",
    )
    parser.add_argument("--source", help="Source Kubernetes version (e.g. 1.36)")
    parser.add_argument("--target", help="Target Kubernetes version (e.g. 1.37)")
    parser.add_argument("--context", default=None, help="kubectl context override")
    parser.add_argument("--output", default=None, help="Output directory (default: runs/<timestamp>/)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)

    if not args.source or not args.target:
        parser.error("--source and --target are required")

    out_dir = Path(args.output or f"runs/{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}")
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(exist_ok=True)

    # 1. Collect evidence
    try:
        evidence = collect(args.source, args.target, context=args.context)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    for c in evidence.commands:
        (raw_dir / f"{c.name}.txt").write_text(
            f"$ {c.command}\nexit={c.exit_code}\n--- stdout ---\n{c.stdout}\n--- stderr ---\n{c.stderr}"
        )
    (out_dir / "evidence.json").write_text(evidence.model_dump_json(indent=2))

    # 2. Deterministic analyzers
    findings = []
    findings += scan_api_removals(evidence)
    findings += analyze_crds(evidence)
    findings += analyze_controllers(evidence)
    findings += analyze_pressure(evidence)
    (out_dir / "verified_findings.json").write_text(
        json.dumps([f.model_dump() for f in findings], indent=2)
    )

    # 3. LLM report
    try:
        reply = generate_report(evidence, findings, out_dir)
    except LLMError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3

    (out_dir / "report.md").write_text(reply)
    print(reply)
    print(f"\n[report written to {out_dir / 'report.md'}]", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
