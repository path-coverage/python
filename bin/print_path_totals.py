"""Prints each group's path totals from a path_coverage JSON report, as the
summary reporter prints them; and fails when any group has a path combined
never taken, or any function has more paths than the report's max_paths."""

import json
import sys
from pathlib import Path

from path_coverage import ways_totals
from path_coverage.console_summary import grouped_lines

HELP = """Usage: bin/print_path_totals.py [OPTIONS] [REPORT]

Prints each group's path coverage totals (alone, combined) from REPORT, a
path_coverage.json with groups configured. REPORT defaults to reports/paths/path_coverage.json, which bin/test.sh
writes. Exits 1, naming each group and how many, when any group has paths
combined never taken; and naming each function with more paths than the
report's max_paths, and how many it has.

Options:
  -h    Show this help

Example:
  PYTHONPATH=src python bin/print_path_totals.py reports/paths/path_coverage.json"""

ROOT = Path(__file__).resolve().parent.parent


def main(args):
    """Prints the totals of the report args names, or the help for -h;
    returns the exit status."""
    if args[:1] == ["-h"]:
        print(HELP)
        return 0
    path = Path(args[0]) if args else ROOT / "reports" / "paths" / "path_coverage.json"
    report = json.loads(path.read_text())
    groups = report["totals"].get("groups", {})
    for line in grouped_lines(groups):
        print(line)
    missed = {name: total["combined"][1] - total["combined"][0] for name, total in groups.items()}
    breached = [f"{name}.paths.combined.missed: {count} is outside 0..0" for name, count in missed.items() if count]
    breached += [
        f"{where} {flow['name']}() has {flow['ways']} paths, more than max_paths {report['max_paths']}"
        for where, flow in ways_totals.over(report).items()
    ]
    for line in breached:
        print(line)
    return 1 if breached else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
