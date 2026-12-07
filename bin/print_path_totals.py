"""Prints each group's path totals from a path_coverage JSON report, as the
summary reporter prints them; and fails each check it is told to make:
coverage, when any group has a path combined never taken; max-paths, when
any function has more paths than the report's max_paths."""

import json
import sys
from pathlib import Path

from path_coverage import ways_totals
from path_coverage.console_summary import grouped_lines

HELP = """Usage: bin/print_path_totals.py [OPTIONS] [REPORT]

Prints each group's path coverage totals (alone, combined) from REPORT, a
path_coverage.json with groups configured. REPORT defaults to
reports/paths/path_coverage.json, which bin/test.sh writes. Then makes
each check named with --check, exiting 1 when any fails:
  coverage    names each group with paths combined never taken, and how many
  max-paths   names each function with more paths than the report's
              max_paths, and how many it has
With no --check it only prints, and exits 0.

Options:
  -h            Show this help
  --check NAME  Make the check NAME, coverage or max-paths; repeatable

Example:
  PYTHONPATH=src python bin/print_path_totals.py \\
      --check coverage --check max-paths"""

ROOT = Path(__file__).resolve().parent.parent

# The report bin/test.sh writes, which every reader of the totals reads by
# default.
REPORT = ROOT / "reports" / "paths" / "path_coverage.json"


def _missed_paths(report):
    """A line for each group of report with paths combined never taken."""
    groups = report["totals"].get("groups", {})
    missed = {
        name: total["combined"][1] - total["combined"][0]
        for name, total in groups.items()
    }
    return [
        f"{name}.paths.combined.missed: {count} is outside 0..0"
        for name, count in missed.items()
        if count
    ]


def _over_max_paths(report):
    """A line for each function of report with more paths than its
    max_paths."""
    return [
        f"{where} {flow['name']}() has {flow['ways']} paths,"
        f" more than max_paths {report['max_paths']}"
        for where, flow in ways_totals.over(report).items()
    ]


CHECKS = {"coverage": _missed_paths, "max-paths": _over_max_paths}


def _named_checks(args):
    """(the checks args names with leading --check NAME pairs, in order,
    the args after them); refuses a NAME that is no check."""
    checks = []
    while args[:1] == ["--check"]:
        if len(args) < 2 or args[1] not in CHECKS:
            raise SystemExit(
                f"--check needs one of {', '.join(CHECKS)}, not {args[1:2]}"
            )
        checks.append(CHECKS[args[1]])
        args = args[2:]
    return checks, args


def main(args):
    """Prints the totals of the report args names, then makes the checks
    args names, or prints the help for -h; returns the exit status."""
    if args[:1] == ["-h"]:
        print(HELP)
        return 0
    checks, args = _named_checks(args)
    path = Path(args[0]) if args else REPORT
    report = json.loads(path.read_text())
    for line in grouped_lines(report["totals"].get("groups", {})):
        print(line)
    breached = [line for check in checks for line in check(report)]
    for line in breached:
        print(line)
    return 1 if breached else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
