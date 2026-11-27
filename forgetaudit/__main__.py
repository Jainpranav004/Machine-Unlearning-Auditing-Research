"""CLI entry point for the forgetaudit audit-gap harness.

Usage:
    python -m forgetaudit run <config.yaml> [--llm <name>]

Requirements: 8.1, 8.2, 8.3
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _cmd_run(args: argparse.Namespace) -> int:
    """Execute a harness run from a YAML config file."""
    from forgetaudit.harness import HarnessConfig, HarnessRunner

    config_path = args.config

    # Validate config file exists and is parseable
    if not Path(config_path).is_file():
        print(f"Error: config file not found: {config_path}", file=sys.stderr)
        return 1

    try:
        config = HarnessConfig.from_yaml(config_path)
    except Exception as exc:
        print(f"Error: cannot parse config file '{config_path}': {exc}", file=sys.stderr)
        return 1

    # --llm flag overrides the YAML value (default remains "mock" when absent)
    if args.llm is not None:
        config.llm = args.llm

    runner = HarnessRunner(config)
    manifest = runner.run()

    # Print one-line summary per cell
    for line in runner.summary_lines():
        print(line)

    status = manifest.get("status", "unknown")
    print(f"\nRun {runner.run_id} finished with status: {status}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="forgetaudit",
        description="Audit-gap harness for memory framework deletion research.",
    )

    sub = parser.add_subparsers(dest="command")

    run_parser = sub.add_parser("run", help="Execute an experiment run from a YAML config.")
    run_parser.add_argument("config", help="Path to the YAML config file.")
    run_parser.add_argument(
        "--llm",
        default=None,
        help=(
            "Override the 'llm' key in the YAML config. "
            "Real-LLM runs require this flag to be set explicitly. "
            "Defaults to 'mock' when absent."
        ),
    )

    args = parser.parse_args(argv)

    if args.command == "run":
        return _cmd_run(args)

    parser.print_help(sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
