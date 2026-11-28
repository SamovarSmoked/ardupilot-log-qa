"""Command-line interface for ArduPilot Log QA Analyzer."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .checks import run_qa_checks
from .models import CheckStatus, QAConfig
from .parser import parse_log
from .report import format_terminal_report, write_html_report, write_json_report
from .sample_gen import generate_sample_bin


def _load_config(path: str | None) -> QAConfig:
    if not path:
        return QAConfig()
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return QAConfig(**data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ardupilot-qa",
        description="Automated QA checklist analyzer for ArduPilot DataFlash (.bin / .log) logs.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    analyze_p = sub.add_parser("analyze", help="Run QA checks on an ArduPilot log file.")
    analyze_p.add_argument("log_file", help="Path to .bin or .log DataFlash file.")
    analyze_p.add_argument("--html", help="Output path for self-contained HTML report.")
    analyze_p.add_argument("--json", help="Output path for JSON report.")
    analyze_p.add_argument("--config", help="Optional JSON file overriding QA thresholds.")
    analyze_p.add_argument(
        "--strict",
        action="store_true",
        help="Return exit code 1 on WARN as well as FAIL.",
    )

    sample_p = sub.add_parser("generate-samples", help="Generate sample .bin logs for testing.")
    sample_p.add_argument(
        "--out-dir",
        default="samples",
        help="Target directory for generated sample .bin files (default: samples).",
    )

    args = parser.parse_args(argv)

    if args.command == "generate-samples":
        out_dir = Path(args.out_dir)
        healthy = generate_sample_bin(out_dir / "healthy_ugv_run.bin", faulty=False)
        faulty = generate_sample_bin(out_dir / "faulty_uav_run.bin", faulty=True)
        print(f"Generated: {healthy}")
        print(f"Generated: {faulty}")
        return 0

    cfg = _load_config(args.config)
    log = parse_log(args.log_file)
    report = run_qa_checks(log, cfg)

    print(format_terminal_report(report))

    if args.json:
        j_path = write_json_report(report, args.json)
        print(f"JSON report written to: {j_path}")
    if args.html:
        h_path = write_html_report(report, log, args.html)
        print(f"HTML report written to: {h_path}")

    if report.overall_status == CheckStatus.FAIL:
        return 1
    if args.strict and report.overall_status == CheckStatus.WARN:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
