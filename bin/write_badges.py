"""Writes the README's four badges, as shields.io endpoint JSON: from the
path_coverage JSON report bin/test.sh writes, path-coverage, the percent of
the code group's paths combined that were taken, and max-paths, the cap on
each function's paths that the report was made with; from the arid reports
bin/check_duplicate_code.sh writes, duplication, how many duplicate groups
arid found; and from the findings make check_lint writes, ruff, how many
likely bugs ruff found."""

import json
import sys

from print_path_totals import REPORT, ROOT

HELP = """Usage: bin/write_badges.py

Writes path-coverage.json, max-paths.json, duplication.json and ruff.json,
shields.io endpoint badges, into reports/badges/, from
reports/paths/path_coverage.json, which bin/test.sh writes,
reports/arid/*.json, which bin/check_duplicate_code.sh writes, and
reports/ruff/findings.json, which make check_lint writes.
  path-coverage  the percent of the code group's paths combined taken,
                 rounded down, so it shows 100% only when every one is;
                 green when every one is, else red
  max-paths      the report's max_paths, the cap each function's paths
                 are checked against
  duplication    the duplicate groups in every arid report; green when
                 none, else red. Fails when there is no arid report, or
                 one arid did not complete, rather than show 0.
  ruff           ruff's findings; green when none, else red. Fails when
                 there are no findings written, rather than show 0.
Each shows at its left the logo of the tool that measured it, from docs/.

Options:
  -h    Show this help

Example:
  PYTHONPATH=src python bin/write_badges.py"""

BADGES = ROOT / "reports" / "badges"
ARID_REPORTS = ROOT / "reports" / "arid"
RUFF_FINDINGS = ROOT / "reports" / "ruff" / "findings.json"
# {tool: its logo}, each badge showing at its left the logo of the tool
# that measured it: path_coverage's umbrella; arid's own icon, copied from
# github.com/sponge-b0b/arid's assets/arid-feather-solid.svg; and ruff's,
# copied from the logoSvg of github.com/astral-sh/ruff's
# assets/badge/v2.json.
LOGOS = {
    "path_coverage": ROOT / "docs" / "umbrella.svg",
    "arid": ROOT / "docs" / "arid-feather.svg",
    "ruff": ROOT / "docs" / "ruff-logo.svg",
}


def badges(reports, logos):
    """{file name: shields.io endpoint JSON} of the four badges, from
    reports, {tool: what it reported}: path_coverage's JSON report, arid's
    JSON reports, one per tree it scanned, and ruff's findings. Each shows
    the logo, of logos, {tool: SVG}, of the tool that measured it."""
    taken, possible = reports["path_coverage"]["totals"]["groups"]["code"][
        "combined"
    ]
    duplicates = _duplicate_groups(reports["arid"])
    findings = len(reports["ruff"])
    shown = {
        "path-coverage.json": (
            "path-coverage",
            f"{100 * taken // possible}%",
            _colour(taken == possible),
            "path_coverage",
        ),
        "max-paths.json": (
            "max-paths",
            str(reports["path_coverage"]["max_paths"]),
            "blue",
            "path_coverage",
        ),
        "duplication.json": (
            "duplication",
            str(duplicates),
            _colour(duplicates == 0),
            "arid",
        ),
        "ruff.json": ("ruff", str(findings), _colour(findings == 0), "ruff"),
    }
    return {
        name: _badge(label, message, colour, logos[tool])
        for name, (label, message, colour, tool) in shown.items()
    }


def _duplicate_groups(arid_reports):
    """How many duplicate groups arid_reports hold between them. Refuses
    none at all, and any report of a scan arid did not complete, as either
    would show a 0 no scan found."""
    if not arid_reports:
        raise SystemExit(
            f"No arid report in {ARID_REPORTS}:"
            " run bin/check_duplicate_code.sh first"
        )
    incomplete = [
        report["path"] for report in arid_reports if not report["complete"]
    ]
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
    return {
        "schemaVersion": 1,
        "label": label,
        "message": message,
        "color": colour,
        "logoSvg": logo,
    }


def _reports():
    """{tool: what it reported}, as the checks wrote it: path_coverage's
    report, arid's reports, each with its path, and ruff's findings. A
    missing path_coverage report or ruff findings fails to read."""
    arid = [
        {**json.loads(path.read_text()), "path": str(path)}
        for path in sorted(ARID_REPORTS.glob("*.json"))
    ]
    return {
        "path_coverage": json.loads(REPORT.read_text()),
        "arid": arid,
        "ruff": json.loads(RUFF_FINDINGS.read_text()),
    }


def main(args):
    """Writes the badges of the reports the checks wrote, or prints the
    help for -h; returns the exit status."""
    if args[:1] == ["-h"]:
        print(HELP)
        return 0
    else:
        BADGES.mkdir(parents=True, exist_ok=True)
        logos = {tool: path.read_text() for tool, path in LOGOS.items()}
        for name, badge in badges(_reports(), logos).items():
            (BADGES / name).write_text(json.dumps(badge) + "\n")
            print(f"{BADGES / name}: {badge['label']}: {badge['message']}")
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
