"""Writes the README's three badges, as shields.io endpoint JSON: from the
path_coverage JSON report bin/test.sh writes, path-coverage, the percent of
the code group's paths combined that were taken, and max-paths, the cap on
each function's paths that the report was made with; and from the arid
reports bin/check_duplicate_code.sh writes, duplication, how many duplicate
groups arid found."""

import json
import sys

from print_path_totals import REPORT, ROOT

HELP = """Usage: bin/write_badges.py

Writes path-coverage.json, max-paths.json and duplication.json,
shields.io endpoint badges, into reports/badges/, from
reports/paths/path_coverage.json, which bin/test.sh writes, and
reports/arid/*.json, which bin/check_duplicate_code.sh writes.
  path-coverage  the percent of the code group's paths combined taken,
                 rounded down, so it shows 100% only when every one is;
                 green when every one is, else red
  max-paths      the report's max_paths, the cap each function's paths
                 are checked against
  duplication    the duplicate groups in every arid report; green when
                 none, else red. Fails when there is no arid report, or
                 one arid did not complete, rather than show 0.
Each shows docs/umbrella.svg, path-coverage's logo, at its left.

Options:
  -h    Show this help

Example:
  PYTHONPATH=src python bin/write_badges.py"""

BADGES = ROOT / "reports" / "badges"
ARID_REPORTS = ROOT / "reports" / "arid"
# The umbrella each badge shows at its left, path-coverage's logo.
LOGO = ROOT / "docs" / "umbrella.svg"


def badges(report, arid_reports, logo):
    """{file name: shields.io endpoint JSON} of the three badges, each
    showing logo, an SVG, from report, a path_coverage JSON report, and
    arid_reports, arid's JSON reports, one per tree it scanned."""
    taken, possible = report["totals"]["groups"]["code"]["combined"]
    duplicates = _duplicate_groups(arid_reports)
    shown = {
        "path-coverage.json": ("path-coverage", f"{100 * taken // possible}%", _colour(taken == possible)),
        "max-paths.json": ("max-paths", str(report["max_paths"]), "blue"),
        "duplication.json": ("duplication", str(duplicates), _colour(duplicates == 0)),
    }
    return {name: _badge(*each, logo) for name, each in shown.items()}


def _duplicate_groups(arid_reports):
    """How many duplicate groups arid_reports hold between them. Refuses
    none at all, and any report of a scan arid did not complete, as either
    would show a 0 no scan found."""
    if not arid_reports:
        raise SystemExit(f"No arid report in {ARID_REPORTS}: run bin/check_duplicate_code.sh first")
    incomplete = [report["path"] for report in arid_reports if not report["complete"]]
    if incomplete:
        raise SystemExit(f"arid did not complete: {', '.join(incomplete)}")
    return sum(report["duplicate_groups"] for report in arid_reports)


def _colour(passed):
    """Green when the badge's check passed, else red."""
    if passed:
        return "brightgreen"
    else:
        return "red"


def _badge(label, message, colour, logo):
    """The shields.io endpoint JSON of a badge reading label: message,
    logo, an SVG, at its left."""
    return {"schemaVersion": 1, "label": label, "message": message, "color": colour, "logoSvg": logo}


def main(args):
    """Writes the badges of the reports bin/test.sh and
    bin/check_duplicate_code.sh wrote, or prints the help for -h; returns
    the exit status."""
    if args[:1] == ["-h"]:
        print(HELP)
        return 0
    else:
        arid_reports = [{**json.loads(path.read_text()), "path": str(path)} for path in sorted(ARID_REPORTS.glob("*.json"))]
        BADGES.mkdir(parents=True, exist_ok=True)
        for name, badge in badges(json.loads(REPORT.read_text()), arid_reports, LOGO.read_text()).items():
            (BADGES / name).write_text(json.dumps(badge) + "\n")
            print(f"{BADGES / name}: {badge['label']}: {badge['message']}")
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
