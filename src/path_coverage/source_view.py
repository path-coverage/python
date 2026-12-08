"""The path_coverage_source command: writes the source report of a saved
run, what drawing each covered file's code needs, run after the run
rather than in it."""

import json
import sys
from pathlib import Path

from . import source_report
from .kernel import named_groups
from .source_file import File

HELP = """\
Usage: path_coverage_source [--groups GROUPS] SOURCE_ROOT RUN_JSON OUT_JSON

Writes OUT_JSON, the source report of the saved run RUN_JSON: each
file it covered, its lines coloured, and the fold of each decision
it reports, what drawing the code needs. Run it after the run.

  SOURCE_ROOT  the directory holding the covered source
  RUN_JSON     the run's path_coverage.json
  OUT_JSON     the file it writes the source report into

Options:
  -h               Show this help
  --groups GROUPS  comma-separated name:glob entries, as PATH_COVERAGE_GROUPS
                   has them, listing each group's files

Example:
  path_coverage_source /app report/path_coverage.json report/source.json
"""


def main(argv):
    """Writes the source report of the run argv names, [--groups GROUPS]
    SOURCE_ROOT RUN_JSON OUT_JSON: each file the run lists, read under
    SOURCE_ROOT, keeping the decisions the run reports, with GROUPS'
    files listed; -h prints HELP. Returns the exit status, 0."""
    if argv[:1] == ["-h"]:
        print(HELP, end="")
        return 0
    groups = {}
    if argv[:1] == ["--groups"]:
        groups, argv = named_groups(argv[1].split(",")), argv[2:]
    write(*argv, groups)
    return 0


def write(source_root, run_json, out_json, groups):
    """Writes into out_json the source report of the saved run at
    run_json. It shows the run's files, read under source_root, with
    the decisions the run reports, and the files of groups, {name:
    [glob, ...]}. A file read that is not the one the run measured is
    refused, as File.same_files has it, and nothing is written."""
    run = json.loads(Path(run_json).read_text())
    files = {
        path: File.whole(path, (Path(source_root) / path).read_text()).kept(
            run["paths"]
        )
        for path in run["files"]
    }
    File.same_files(run_json, files, run["files"])
    paths = {
        decision: found["taken"] for decision, found in run["paths"].items()
    }
    Path(out_json).write_text(
        json.dumps(source_report.of(files, paths, run["flows"], groups))
    )


def command():
    """The installed path_coverage_source script's entry point."""
    sys.exit(main(sys.argv[1:]))
