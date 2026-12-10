"""Checks the facts test/compiled_owners.py rests on, over every module of
the running Python's standard library: for each decision path_coverage
finds, the flow the compiled code names is the flow the grammar names, and
the compiled code never names two. Instruction positions are a CPython
detail, so this is rerun on each new CPython, not assumed."""

import ast
import json
import multiprocessing
import sys
import sysconfig
import tokenize
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import compiled_owners
from path_coverage.source_file import File

HELP = """Usage: bin/check_owner_invariants.py [OPTIONS] RUN_DIR

For every .py file of the running Python's standard library (not
site-packages), checks each decision path_coverage finds in it: the flow
its compiled code names (compiled_owners.Source.compiled) is one flow,
the one the grammar names (Source.grammar). Each file is checked in its
own process, its result written to RUN_DIR/results/ as it ends; a file
whose check breaks is recorded as broken, its traceback in this run's
output, and the others go on. Given a RUN_DIR holding results, only the
files without one are checked. It needs src/ and test/ on PYTHONPATH.

Prints the totals, each disagreement, and each decision no instruction
runs, by the statement holding it, for review. Exits 1 when any decision
names two flows or flows that disagree, or any file's check broke.

Options:
  -h            Show this help
  --one FILE OUT
                Check FILE alone and write its result to OUT, as each
                process of a run does

Example:
  PYTHONPATH=src:test .venv/bin/python \\
      bin/check_owner_invariants.py reports/owners/run-2"""

# Each file's check runs in a fresh process, started anew rather than
# forked, so no check sees what another left behind.
SPAWN = multiprocessing.get_context("spawn")


def main(args):
    """Runs the check as args, the command line without the program, ask."""
    if args in (["-h"], ["--help"]):
        print(HELP)
        return 0
    if len(args) == 3 and args[0] == "--one":
        _check_one(Path(args[1]), Path(args[2]))
        return 0
    if len(args) != 1 or args[0].startswith("-"):
        print(HELP, file=sys.stderr)
        return 2
    return _run(Path(args[0]))


def stdlib_files():
    """The .py files of the running Python's standard library, sorted, those
    under site-packages left out, as they are no part of it."""
    top = Path(sysconfig.get_paths()["stdlib"])
    return sorted(
        path for path in top.rglob("*.py") if "site-packages" not in path.parts
    )


def _run(run_dir):
    """Checks each stdlib file without a result in run_dir, each in its own
    process, then reports on every result there: the exit status."""
    results = run_dir / "results"
    results.mkdir(parents=True, exist_ok=True)
    files = stdlib_files()
    waiting = [
        (path, results / _result_name(path))
        for path in files
        if not (results / _result_name(path)).exists()
    ]
    print(f"{len(files)} files, {len(waiting)} to check")
    with ThreadPoolExecutor() as pool:
        list(pool.map(lambda job: _check_in_process(*job), waiting))
    return _report([_read(results / _result_name(path)) for path in files])


def _result_name(path):
    """The name of the result file of path, a stdlib file: its path, made a
    single file name."""
    return "__".join(path.parts[1:]) + ".json"


def _check_in_process(path, out):
    """Checks path in a fresh process of its own, which writes out. A
    process that dies before writing out is recorded there as broken, with
    its exit code; what it printed is in the run's own output."""
    process = SPAWN.Process(target=_check_one, args=(path, out))
    process.start()
    process.join()
    if not out.exists():
        error = f"its process ended with exit code {process.exitcode}"
        _write(out, {"file": str(path), "status": "broken", "error": error})


def _check_one(path, out):
    """Checks path, writing its result to out: one process's whole work."""
    _write(out, _checked(path))


def _checked(path):
    """The result of checking path, read in the encoding its coding comment
    names, as Python reads it: each decision whose compiled flows are two
    or more, or one that the grammar's is not, and each no instruction
    runs. A file that Python cannot parse is unparsable. Any other failure
    raises, ending the process, which the run records as broken."""
    try:
        with tokenize.open(path) as opened:
            text = opened.read()
        compile(text, str(path), "exec", dont_inherit=True)
    except (SyntaxError, UnicodeDecodeError, ValueError) as error:
        return {"file": str(path), "status": "unparsable", "error": repr(error)}
    return _decisions_checked(path, text)


def _decisions_checked(path, text):
    """The result of checking each decision of text, path's source."""
    file = File.whole(str(path), text)
    source = compiled_owners.Source(text)
    result = {
        "file": str(path),
        "status": "checked",
        "decisions": len(file.decisions),
        "many": [],
        "disagree": [],
        "unrun": [],
    }
    for decision in file.decisions:
        node = source.node(file.nodes[decision])
        flows = sorted(source.compiled(node))
        grammar = source.grammar(node)
        if len(flows) > 1:
            result["many"].append([decision, flows])
        elif flows and flows[0] != grammar:
            result["disagree"].append([decision, flows[0], grammar])
        elif not flows:
            result["unrun"].append([decision, _holder(source, node)])
    return result


def _holder(source, node):
    """The kind of the statement holding node, and of the statements holding
    that, outward: what says why no instruction runs node."""
    kinds = []
    up = node
    while up is not source.tree:
        up = source.parents[up]
        if isinstance(up, ast.stmt):
            kinds.append(type(up).__name__)
    return "<".join(kinds)


def _report(results):
    """Prints the totals of results, each disagreement and each decision no
    instruction runs, counted by its holders: 1 when any decision names
    two flows or disagrees, or any check broke, else 0."""
    statuses = Counter(each["status"] for each in results)
    checked = [each for each in results if each["status"] == "checked"]
    print("files:", dict(statuses))
    print("decisions:", sum(each["decisions"] for each in checked))
    failed = False
    for kind in ("many", "disagree"):
        found = [(each["file"], *row) for each in checked for row in each[kind]]
        print(f"{kind}: {len(found)}")
        for row in found:
            print("  ", *row)
        failed = failed or bool(found)
    for each in results:
        if each["status"] == "broken":
            print("broken:", each["file"])
            print(each["error"])
            failed = True
    unrun = Counter(holder for each in checked for _, holder in each["unrun"])
    print(f"unrun: {sum(unrun.values())}")
    for holder, count in unrun.most_common():
        print(f"  {count:6} {holder}")
    return 1 if failed else 0


def _read(path):
    """The result written to path."""
    return json.loads(path.read_text())


def _write(path, result):
    """Writes result to path, as JSON."""
    path.write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
