import importlib
import json
import platform
import socket
import sys
import threading
import types
from contextlib import contextmanager
from pathlib import Path

import pytest

import path_coverage
from path_coverage import inserted_records
from schema_urls import RUN_SCHEMA
from sources import (
    SAVE,
    SHIP_EXPRESS,
    SHIP_RATE_DEFAULT,
    TOTAL,
    source_of,
)
from tallies import UNTESTED_TESTS, listed_untested

PROJECTS = Path(__file__).parent / "projects"
NEVER_IMPORTED = PROJECTS / "never_imported"
SINGLE_AND = PROJECTS / "single_and"
# The cover globs of each project, as its tests' runs cover it.
COVERS = {NEVER_IMPORTED: ["src/*.py"], SINGLE_AND: ["src/**/*.py"]}


def _covering(project, coverage_dir, **more):
    """The settings of a run covering project, rooted there, as COVERS
    has it, its reports going into coverage_dir, with more besides."""
    return {
        "root": project,
        "cover": COVERS[project],
        "coverage_dir": coverage_dir,
        **more,
    }


def _imported(project, module_name):
    """module_name imported from project's src/, which is then taken off
    sys.path and out of sys.modules so no other test sees it."""
    src = str(project / "src")
    sys.path.insert(0, src)
    try:
        return __import__(module_name)
    finally:
        sys.path.remove(src)
        sys.modules.pop(module_name, None)


@contextmanager
def _measured(start, *args, **settings):
    """A run of the with-block's code, started by start, path_coverage's
    start or start_from_env, with args and settings, yielding what start
    returns; on leaving, measuring stops and the one exit report runs."""
    exits = []
    started = start(*args, **settings, on_exit=exits.append)
    try:
        yield started
    finally:
        path_coverage.stop()
    [report] = exits
    report()


def _main_run(**settings):
    """The exit of a main run started with settings and stopped at once,
    so that it reaches nothing itself. Calling the exit adds the parts its
    workers wrote since, then writes the report."""
    exits = []
    path_coverage.start(**settings, on_exit=exits.append)
    path_coverage.stop()
    [report] = exits
    return report


def _report_json(coverage_dir, name="path_coverage.json"):
    """The parsed JSON report name, the run's own or a part's, written
    into coverage_dir."""
    return json.loads((coverage_dir / name).read_text())


def _refusal(error, **settings):
    """The message of the error start raises for settings, for runs refused
    before anything is measured, so with no exit report to run."""
    with pytest.raises(error) as refused:
        path_coverage.start(**settings, on_exit=lambda report: None)
    return str(refused.value)


def _env(project, cover, coverage_dir, **more):
    """The PATH_COVERAGE_* variables start_from_env reads for a run of
    project covering cover into coverage_dir, each of more added, its key
    the variable's name less PATH_COVERAGE_."""
    return {
        "PATH_COVERAGE_ROOT": str(project),
        "PATH_COVERAGE_COVER": cover,
        "PATH_COVERAGE_DIR": str(coverage_dir),
        **{f"PATH_COVERAGE_{name}": value for name, value in more.items()},
    }


def _written_src(root, name, text):
    """A project under root of the one module name in root's new src/
    dir, its source text, for tests that spell out the code they
    measure."""
    (root / "src").mkdir()
    (root / "src" / name).write_text(text, encoding="utf-8")


def _measured_written(root, **settings):
    """A _measured run of a project _written_src wrote under root, started
    with _written's settings."""
    return _measured(path_coverage.start, **_written(root, **settings))


def _written(root, **settings):
    """The settings of a run of a project _written_src wrote under root,
    reporting into root, covering src/*.py and printing nothing unless
    settings, the rest of start's settings, give another cover or
    report."""
    return {
        "root": root,
        "cover": ["src/*.py"],
        "coverage_dir": root,
        "report": [],
        **settings,
    }


def _written_rereport(root, into, **settings):
    """The JSON report report writes into root's dir into, printing
    nothing, of the one run a _measured_written run saved in root's run
    dir, covering src/*.py, with settings, eg loops, as report takes
    them."""
    runs = [root / "run" / "path_coverage.json"]
    path_coverage.report(
        root=root,
        cover=["src/*.py"],
        coverage_dir=root / into,
        runs=runs,
        report=[],
        **settings,
    )
    return _report_json(root / into)


@contextmanager
def _measured_trails(coverage_dir, **settings):
    """single_and_trails, imported inside a _measured run of single_and
    covering src/**/*.py, started with settings and reporting into
    coverage_dir, for the tests that call is_new themselves."""
    run = _covering(SINGLE_AND, coverage_dir, **settings)
    with _measured(path_coverage.start, **run):
        yield _imported(SINGLE_AND, "single_and_trails")


# Modules of several functions, main calling each, as {case: (source,
# {qualname a cover keeps alone: (its decisions, its defs)})}, each named
# by its line:col in src/several.py. A def's default is evaluated by the
# code around the def, so it is no decision of the def's own.
SEVERAL = {
    "two functions": (
        source_of(
            "def is_late(due, today=5):",
            "    return due < today and today > 0",
            "",
            "def label(express):",
            "    if express:",
            "        return 'rush'",
            "    return 'standard'",
            "",
            "def main():",
            "    return [is_late(3), is_late(9), label(True)]",
        ),
        {
            "is_late": (["2:23"], ["1:0"]),
            "label": (["5:4"], ["4:0"]),
            "main": ([], ["9:0"]),
        },
    ),
    "methods": (
        source_of(
            "class Shop:",
            "    def ship(self, fast):",
            "        return 2 if fast else 1",
            "",
            "    def pay(self, card, cash):",
            "        if card or cash:",
            "            return True",
            "        return False",
            "",
            "def main():",
            "    shop = Shop()",
            "    return [shop.ship(True), shop.pay(None, 5)]",
        ),
        {
            "Shop.ship": (["3:17"], ["2:4"]),
            "Shop.pay": (["6:8", "6:16"], ["5:4"]),
            "main": ([], ["10:0"]),
        },
    ),
    "nested": (
        source_of(
            "def outer(items):",
            "    def keep(item):",
            "        return item and item > 1",
            "    if items:",
            "        return [x for x in items if keep(x)]",
            "    return []",
            "",
            "def other(flag):",
            "    while flag:",
            "        flag = False",
            "    return flag",
            "",
            "def main():",
            "    return [outer([0, 2]), outer([]), other(True)]",
        ),
        {
            "outer": (["3:20", "4:4", "5:33"], ["1:0", "2:4"]),
            "other": ([], ["8:0"]),
            "main": ([], ["13:0"]),
        },
    ),
    "decorated and async": (
        source_of(
            "import asyncio",
            "import functools",
            "",
            "@functools.cache",
            "def rate(member):",
            "    return 5 if member else 10",
            "",
            "async def fetch(cached):",
            "    if cached:",
            "        return 1",
            "    return 2",
            "",
            "def main(fast=True if rate(True) else False):",
            "    return [rate(False), fast, asyncio.run(fetch(True))]",
        ),
        {
            "rate": (["6:13"], ["5:0"]),
            "fetch": (["9:4"], ["8:0"]),
            "main": ([], ["13:0"]),
        },
    ),
}


def _several_report(root, into, events, cover):
    """A run's JSON report, written into root's dir into. The run is of
    the several module _written_src wrote under root, in events mode,
    covering cover, while its main is called once."""
    coverage_dir = root / into
    settings = {"coverage_dir": coverage_dir, "events": events}
    with _measured_written(root, cover=[cover], **settings):
        _imported(root, "several").main()
    return _report_json(coverage_dir)


@pytest.mark.parametrize("events", ["monitoring", "rewrite"])
@pytest.mark.parametrize(
    ("source", "qualname", "decisions", "defs"),
    [
        pytest.param(source, qualname, *kept[qualname], id=f"{case}-{qualname}")
        for case, (source, kept) in SEVERAL.items()
        for qualname in kept
    ],
)
def test_e5a70c49(tmp_path, events, source, qualname, decisions, defs):
    """Example: each function of a module of several, covered alone by its
    ::qualname, in each events mode, the module's main calling them all.
    A cover keeping one function reports its decisions and flows alone,
    each as a run covering the whole file reports it: no other function's
    code is analysed, so none can break the run."""
    _written_src(tmp_path, "several.py", source)
    whole = _several_report(tmp_path, "whole", events, "src/several.py")
    alone = _several_report(
        tmp_path, "alone", events, f"src/several.py::{qualname}"
    )
    named = [f"src/several.py:{each}" for each in decisions]
    flows = [f"src/several.py:{each}" for each in defs]
    assert (alone["paths"], alone["flows"]) == (
        {name: whole["paths"][name] for name in named},
        {name: whole["flows"][name] for name in flows},
    )


INNER_SCOPES = {
    "a class body": (
        source_of(
            "def make(fast):",
            "    class Box:",
            "        SIZE = 1 if fast else 2",
            "    return Box.SIZE",
        ),
        [1, 2],
    ),
    "a lambda": (
        source_of(
            "def make(fast):",
            "    rate = lambda n: n if fast else -n",
            "    return rate(3)",
        ),
        [3, -3],
    ),
    "a generator expression": (
        source_of(
            "def make(fast):",
            "    return sum(1 if fast else 2 for _ in range(3))",
        ),
        [3, 6],
    ),
}


@pytest.mark.parametrize("events", ["monitoring", "rewrite"])
@pytest.mark.parametrize(
    ("source", "made"), INNER_SCOPES.values(), ids=INNER_SCOPES.keys()
)
def test_e5a70c4a(tmp_path, events, source, made):
    """Example: make, a def whose conditional on fast is in a scope of its
    own inside it, called with fast true and with fast false.
    The conditional is a row of make's flow, but its own frame runs it,
    so it forks none of make's ways: make has 1 way, and both calls
    cover it, leaving no gap, whichever kind of scope holds it."""
    _written_src(tmp_path, "inner.py", source)
    with _measured_written(tmp_path, events=events):
        inner = _imported(tmp_path, "inner")
        assert [inner.make(True), inner.make(False)] == made
    flow = _report_json(tmp_path)["flows"]["src/inner.py:1:0"]
    assert (flow["ways"], flow["gaps"]) == (1, [])


FEE = source_of(
    "def fee(express):",
    "    if express:",
    "        return 9",
    "    return 4",
)


@pytest.mark.parametrize("events", ["monitoring", "rewrite"])
def test_e5a70c4b(tmp_path, events):
    """A module the cover glob matches, written only once the run has
    started, imports as it is and is not measured: a run measures the
    files its cover matched as it started, and reports only those."""
    _written_src(tmp_path, "fee.py", FEE)
    with _measured_written(tmp_path, events=events):
        (tmp_path / "src" / "late.py").write_text(FEE, encoding="utf-8")
        charged = _imported(tmp_path, "late").fee(True)
    flows = _report_json(tmp_path)["flows"]
    assert (charged, sorted(flows)) == (9, ["src/fee.py:1:0"])


@pytest.mark.parametrize("events", ["monitoring", "rewrite"])
def test_e5a70c4c(tmp_path, events):
    """A covered module imported through a symlink to its directory is
    measured, named by the file under root that the cover matched."""
    _written_src(tmp_path, "fee.py", FEE)
    (tmp_path / "linked").symlink_to(tmp_path / "src")
    with _measured_written(tmp_path, events=events):
        sys.path.insert(0, str(tmp_path / "linked"))
        try:
            charged = __import__("fee").fee(True)
        finally:
            sys.path.remove(str(tmp_path / "linked"))
            sys.modules.pop("fee", None)
    flow = _report_json(tmp_path)["flows"]["src/fee.py:1:0"]
    untaken = [{"at": "2:04", "path": [False]}, {"at": "4:04"}]
    assert (charged, flow["ways"], flow["gaps"]) == (9, 2, [untaken])


NEW = '`trails[trail_id]["new"]`'
LEAVES = [["6:19", "6:37"], ["6:42", "6:65"]]


def _taken(tt, tf, f):
    """single_and_trails' decision's paths, taken tt, tf and f times."""
    return [
        {"path": [True, True], "tests": listed_untested(tt)},
        {"path": [True, False], "tests": listed_untested(tf)},
        {"path": [False, None], "tests": listed_untested(f)},
    ]


def test_e5a70c01(tmp_path, capsys):
    """Example: trail_id in trails and trails[trail_id]["new"], called
    with a new trail, then with no trails.
    A covered module imported after start is instrumented.
    The report at exit writes every decision's counts and paths as JSON,
    with every covered file listed with the sha256 of its text, as shasum
    gives it. Each path has its count, and each leaf its line:col span.
    It names the kinds measured, as runs measuring others differ.
    It lists each flow, is_new's here, a row for its and, its 3 ways and
    its 2 calls, and how each flow's rows nest: the and at the top, inside
    no other decision.
    is_new's entry is reached on each call, and so is its return, its
    statement counted though its row is a decision.
    It prints the one path never taken: true, then false."""
    with _measured_trails(tmp_path) as trails:
        assert trails.is_new("T1", {"T1": {"new": True}}) is True
        assert trails.is_new("T2", {}) is False
    decision = "src/single_and_trails.py:6:38"
    ternary = "src/single_and_trails.py:6:16"
    then, otherwise = (
        {"at": "6:16", "path": [True]},
        {"at": "6:16", "path": [False]},
    )
    new = {
        "way": [{"at": "6:38", "path": [True, True]}, then],
        "tests": listed_untested(1),
    }
    absent = {
        "way": [{"at": "6:38", "path": [False, None]}, otherwise],
        "tests": listed_untested(1),
    }
    assert _report_json(tmp_path) == {
        "$schema": RUN_SCHEMA,
        "files": {
            "src/single_and_trails.py": (
                "2b016c5c43115897e8396f96e11de8e9"
                "f047a281c8f16418b109c7426a42f8a2"
            )
        },
        "decisions": {
            ternary: [
                {"truthy": listed_untested(1), "falsy": listed_untested(1)}
            ],
            decision: [
                {"truthy": listed_untested(1), "falsy": listed_untested(1)},
                {"truthy": listed_untested(1), "falsy": listed_untested(0)},
            ],
        },
        "paths": {
            ternary: {
                "leaves": [["6:19", "6:65"]],
                "taken": [
                    {"path": [True], "tests": listed_untested(1)},
                    {"path": [False], "tests": listed_untested(1)},
                ],
            },
            decision: {"leaves": LEAVES, "taken": _taken(1, 0, 1)},
        },
        "kinds": ["block", "case", "chain", "choice"],
        "measured_by": {
            "python": platform.python_version(),
            "path_coverage": path_coverage.__version__,
        },
        "events": "monitoring",
        "reached": {
            "src/single_and_trails.py:4:0": listed_untested(2),
            "src/single_and_trails.py:6:4": listed_untested(2),
        },
        "loops": False,
        "max_paths": 4096,
        "totals": {"alone": [4, 5], "combined": [4, 5]},
        "flows": {
            "src/single_and_trails.py:4:0": {
                "name": "is_new",
                "first": 4,
                "last": 6,
                "ways": 3,
                "calls": listed_untested(2),
                "rows": [
                    {
                        "at": "6:16",
                        "top": "ternary",
                        "paths": 2,
                        "taken": 2,
                        "decision": ternary,
                    },
                    {
                        "at": "6:38",
                        "top": "and",
                        "paths": 3,
                        "taken": 2,
                        "decision": decision,
                    },
                ],
                "taken": [absent, new],
                "passes": {},
                "covered": [new, absent],
                "gaps": [[{"at": "6:38", "path": [True, False]}, otherwise]],
                "impossible": [],
                "impossible_taken": [],
            }
        },
        "tree": {
            "src/single_and_trails.py": {
                "4:0": {
                    "6:16": {
                        "parent": None,
                        "in": None,
                        "on": None,
                        "leaf": None,
                        "gives": None,
                    },
                    "6:38": {
                        "parent": "6:16",
                        "in": None,
                        "on": [0, 1],
                        "leaf": 0,
                        "gives": [True, False, False],
                    },
                }
            }
        },
        "tests": UNTESTED_TESTS,
    }
    assert capsys.readouterr().out == (
        f"{decision} path never taken: `trail_id in trails` true, {NEW} false\n"
    )


def test_e5a70c02(tmp_path, capsys):
    """start_from_env takes root, comma-separated cover globs and the
    coverage dir from PATH_COVERAGE_* variables."""
    project = SINGLE_AND
    with _measured(
        path_coverage.start_from_env,
        _env(project, "lib/*.py,src/**/*.py", tmp_path),
    ) as started:
        trails = _imported(project, "single_and_trails")
        assert trails.is_new("T3", {"T3": {"new": False}}) is False
    assert started is True
    decision = "src/single_and_trails.py:6:38"
    report = _report_json(tmp_path)
    assert report["paths"][decision]["taken"] == _taken(0, 1, 0)
    assert capsys.readouterr().out == (
        "src/single_and_trails.py:6:16 path never taken: "
        f"`trail_id in trails and {NEW[1:-1]}` true\n"
        f"{decision} path never taken: `trail_id in trails` true, {NEW} true\n"
        f"{decision} path never taken: `trail_id in trails` false\n"
    )


def test_e5a70c47(tmp_path, capsys):
    """Example: an xdist worker's part listing single_and_trails.py with
    other text than the main run reads at exit, as when it is edited while
    the run goes on.
    The part's decisions may not be the file's now, so the main run
    refuses to add it, naming the part and the file, and writes no
    report."""
    settings = _covering(SINGLE_AND, tmp_path)
    main_exit = _main_run(**settings)
    with _measured(path_coverage.start, **settings, part="gw0"):
        _imported(SINGLE_AND, "single_and_trails").is_new("T2", {})
    part = tmp_path / "path_coverage.gw0.json"
    report = json.loads(part.read_text())
    report["files"] = {"src/single_and_trails.py": "0" * 64}
    part.write_text(json.dumps(report))
    with pytest.raises(ValueError) as refused:
        main_exit()
    assert (
        str(refused.value)
        == f"{part} measured other files: src/single_and_trails.py"
    )
    assert not (tmp_path / "path_coverage.json").exists()
    assert capsys.readouterr().out == ""


def test_e5a70c04(tmp_path, capsys):
    """Example: an xdist worker taking two of the and's paths, and the
    main run none.
    A part run writes only its own part file, naming its events mode
    and the statements it reached.
    The main run clears stale parts as it starts.
    At exit it adds every part's counts, paths and ways to its own.
    Then it writes the report and prints the one path left untaken."""
    stale = tmp_path / "path_coverage.gw7.json"
    stale.parent.mkdir(exist_ok=True)
    stale.write_text('{"decisions": {}}')
    settings = _covering(SINGLE_AND, tmp_path)
    main_exit = _main_run(**settings)
    assert not stale.exists()
    with _measured(path_coverage.start, **settings, part="gw0"):
        trails = _imported(SINGLE_AND, "single_and_trails")
        assert trails.is_new("T4", {"T4": {"new": True}}) is True
        assert trails.is_new("T5", {"T5": {"new": False}}) is False
    assert capsys.readouterr().out == ""
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "path_coverage.gw0.json"
    ]
    part = _report_json(tmp_path, "path_coverage.gw0.json")
    reached = ["src/single_and_trails.py:4:0", "src/single_and_trails.py:6:4"]
    assert (part["events"], sorted(part["reached"])) == ("monitoring", reached)
    main_exit()
    assert sorted(_report_json(tmp_path)["reached"]) == reached
    decision = "src/single_and_trails.py:6:38"
    report = _report_json(tmp_path)
    assert report["decisions"] == {
        "src/single_and_trails.py:6:16": [
            {"truthy": listed_untested(1), "falsy": listed_untested(1)}
        ],
        decision: [
            {"truthy": listed_untested(2), "falsy": listed_untested(0)},
            {"truthy": listed_untested(1), "falsy": listed_untested(1)},
        ],
    }
    assert report["paths"][decision]["taken"] == _taken(1, 1, 0)
    assert report["flows"]["src/single_and_trails.py:4:0"]["taken"] == [
        {
            "way": [
                {"at": "6:38", "path": [True, False]},
                {"at": "6:16", "path": [False]},
            ],
            "tests": listed_untested(1),
        },
        {
            "way": [
                {"at": "6:38", "path": [True, True]},
                {"at": "6:16", "path": [True]},
            ],
            "tests": listed_untested(1),
        },
    ]
    assert capsys.readouterr().out == (
        f"{decision} path never taken: `trail_id in trails` false\n"
    )


def test_e5a70c05(tmp_path, capsys):
    """start_from_env passes a part name through to start. The part file
    is written into PATH_COVERAGE_DIR, made with any missing parent."""
    parts = tmp_path / "reports" / "parts"
    with _measured(
        path_coverage.start_from_env,
        _env(SINGLE_AND, "src/**/*.py", parts),
        part="gw3",
    ):
        pass
    assert capsys.readouterr().out == ""
    assert [p.name for p in parts.iterdir()] == ["path_coverage.gw3.json"]


def test_e5a70c06(tmp_path, capsys):
    """A covered file the run never imported is still reported, every decision
    in it as never reached."""
    _is_public_twice(path_coverage.start, **_covering(NEVER_IMPORTED, tmp_path))
    assert (
        capsys.readouterr().out
        == "src/never_imported_policies.py:6:29 never reached\n"
    )


def test_e5a70c07(tmp_path, capsys):
    """report=[] writes the JSON report and the ways lines, and prints
    nothing."""
    with _measured_trails(tmp_path, report=[]) as trails:
        assert trails.is_new("T6", {}) is False
    assert capsys.readouterr().out == ""
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "path_coverage.json",
        "path_coverage.ways.txt",
    ]


def test_e5a70c08(tmp_path):
    """An unknown reporter is refused by name, listing the known ones, eg
    html, as the package writes JSON only."""
    refusal = _refusal(
        ValueError, **_covering(SINGLE_AND, tmp_path, report=["gaps", "html"])
    )
    assert refusal == (
        "unknown reporter 'html'; the reporters are: gaps, post, summary, ways"
    )


def test_e5a70c09(tmp_path, capsys):
    """start_from_env takes the reporters, comma-separated, from
    PATH_COVERAGE_REPORT: summary alone prints the totals, none of the 5
    paths taken, the conditional expression's 2 and its and's 3, as
    nothing was imported, and no gaps."""
    with _measured(
        path_coverage.start_from_env,
        _env(SINGLE_AND, "src/**/*.py", tmp_path, REPORT="summary"),
    ):
        pass
    assert capsys.readouterr().out == (
        "Paths alone: 0 / 5 (0.00%)\nPaths combined: 0 / 5 (0.00%)\n"
    )


def _member_fee_report(coverage_dir, **settings):
    """The JSON report of a run of two_decisions covering src/*.py, started
    with settings, fee called once with member and not big, so its gaps
    are member false and big true, measured into coverage_dir."""
    project = PROJECTS / "two_decisions"
    with _measured(
        path_coverage.start,
        root=project,
        cover=["src/*.py"],
        coverage_dir=coverage_dir,
        **settings,
    ):
        assert _imported(project, "two_decisions_shop").fee(True, False) == 95
    return _report_json(coverage_dir)


def test_e5a70c0a(tmp_path, capsys):
    """Example: fee, a write, if member, if big and a return, called once
    with member and not big.
    Each call of fee is counted, as its entry reached, and each run of
    each statement of fee, so the tests that run any of its lines are
    known: big's arm's write is never run, so not reached.
    The report prints each if's own path never taken, as a decision.
    The JSON totals are [taken, possible]: alone [2, 4], one of each if's
    two paths, and combined [3, 5], fee's flow: 1+1+1 of 2+2+1."""
    report = _member_fee_report(tmp_path)
    assert capsys.readouterr().out == (
        "src/two_decisions_shop.py:7:4 path never taken: `member` false\n"
        "src/two_decisions_shop.py:9:4 path never taken: `big` true\n"
    )
    assert report["reached"] == {
        "src/two_decisions_shop.py:4:0": listed_untested(1),
        "src/two_decisions_shop.py:6:4": listed_untested(1),
        "src/two_decisions_shop.py:7:4": listed_untested(1),
        "src/two_decisions_shop.py:8:8": listed_untested(1),
        "src/two_decisions_shop.py:9:4": listed_untested(1),
        "src/two_decisions_shop.py:11:4": listed_untested(1),
    }
    assert report["totals"] == {"alone": [2, 4], "combined": [3, 5]}


def test_e5a70c0b(tmp_path):
    """Example: measure=["decisions", "methods"].
    Every run measures paths alone and combined.
    So there is no measure to choose, and the setting is refused."""
    measure = ["decisions", "methods"]
    refusal = _refusal(
        TypeError, **_covering(SINGLE_AND, tmp_path, measure=measure)
    )
    assert refusal == (
        "Settings.__init__() got an unexpected keyword argument 'measure'"
    )


@contextmanager
def _collector(runs):
    """The url of a collector serving on a free local port, saving each run
    POSTed to it into runs, a dir it makes; on leaving, it is shut down."""
    from path_coverage.collector import serve

    runs.mkdir()
    server = socket.create_server(("127.0.0.1", 0))
    stop = threading.Event()
    thread = threading.Thread(
        target=serve, args=(server, runs, stop), daemon=True
    )
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.getsockname()[1]}/runs"
    finally:
        stop.set()
        thread.join(5)
        server.close()


def test_e5a70c0c(tmp_path, capsys):
    """Example: report=["post"] to a collector, then report of the runs it
    saved.
    At exit the run POSTs its JSON report to the collector, printing
    nothing.
    report merges every saved run's counts and reaches, then runs the
    reporters as a run would: here big's gap, and the combined total."""
    runs = tmp_path / "runs"
    project = PROJECTS / "two_decisions"
    settings = {"root": project, "cover": ["src/*.py"]}
    with _collector(runs) as collector:
        for member in (True, False):
            run = {
                "coverage_dir": tmp_path / f"run-{member}",
                "report": ["post"],
                "collector": collector,
            }
            with _measured(path_coverage.start, **settings, **run):
                assert _imported(project, "two_decisions_shop").fee(
                    member, False
                ) in (95, 100)
    assert capsys.readouterr().out == ""
    saved = sorted(runs.glob("*.json"))
    assert [path.name for path in saved] == ["run-0001.json", "run-0002.json"]
    path_coverage.report(
        **settings, coverage_dir=tmp_path / "merged", runs=saved
    )
    assert capsys.readouterr().out == (
        "src/two_decisions_shop.py:9:4 path never taken: `big` true\n"
    )
    report = _report_json(tmp_path / "merged")
    assert report["reached"] == {
        "src/two_decisions_shop.py:4:0": listed_untested(2),
        "src/two_decisions_shop.py:6:4": listed_untested(2),
        "src/two_decisions_shop.py:7:4": listed_untested(2),
        "src/two_decisions_shop.py:8:8": listed_untested(1),
        "src/two_decisions_shop.py:9:4": listed_untested(2),
        "src/two_decisions_shop.py:11:4": listed_untested(2),
    }
    assert report["totals"] == {"alone": [3, 4], "combined": [4, 5]}


def _unknown_trail_run(coverage_dir, **settings):
    """The path of the JSON report of a run of single_and, started with
    settings, is_new called once on trail T2 of no trails, so its and
    false, measured into coverage_dir."""
    with _measured_trails(coverage_dir, **settings) as trails:
        trails.is_new("T2", {})
    return coverage_dir / "path_coverage.json"


def _rewritten_run_refusal(tmp_path, field, value):
    """The saved run, and the message report refuses it with, of an
    _unknown_trail_run whose JSON field is then set to value, as a run
    measured some other way would write it."""
    run = _unknown_trail_run(tmp_path / "run")
    report = json.loads(run.read_text())
    report[field] = value
    run.write_text(json.dumps(report))
    with pytest.raises(ValueError) as refused:
        path_coverage.report(
            **_covering(SINGLE_AND, tmp_path / "merged"), runs=[run]
        )
    return run, str(refused.value)


def test_e5a70c12(tmp_path, capsys):
    """Example: report of a run whose JSON names kinds chain, choice and
    contains, as written by a version measuring contains.
    Runs measuring other kinds list a decision's paths differently.
    So report refuses it, naming the run, and writes no report."""
    run, refusal = _rewritten_run_refusal(
        tmp_path, "kinds", ["chain", "choice", "contains"]
    )
    capsys.readouterr()
    assert refusal == f"{run} measured other kinds"
    assert not (tmp_path / "merged").exists()


TRAILS_SHA256 = (
    "2b016c5c43115897e8396f96e11de8e9f047a281c8f16418b109c7426a42f8a2"
)


@pytest.mark.parametrize(
    ("files", "differing"),
    [
        ({"src/single_and_trails.py": "0" * 64}, "src/single_and_trails.py"),
        ({}, "src/single_and_trails.py"),
        (
            {"src/single_and_trails.py": TRAILS_SHA256, "src/fee.py": "1" * 64},
            "src/fee.py",
        ),
    ],
)
def test_e5a70c46(tmp_path, capsys, files, differing):
    """Example: report of a run whose JSON lists other files than those
    covered now: single_and_trails.py with other text, as when it was
    edited after the run; no files; or one more file, as a run of another
    cover writes it.
    Its decisions may not be the files' decisions now, so report refuses
    it, naming the run and each file that differs, and writes no
    report."""
    run, refusal = _rewritten_run_refusal(tmp_path, "files", files)
    capsys.readouterr()
    assert refusal == f"{run} measured other files: {differing}"
    assert not (tmp_path / "merged").exists()


def test_e5a70c1a(tmp_path, capsys):
    """Example: the JSON report of a run names, under "measured_by", each
    tool that parsed or measured it and its version: Python and
    path_coverage. A change to either can list a file's decisions or paths
    differently, so their runs are never merged."""
    report = json.loads(_unknown_trail_run(tmp_path).read_text())
    capsys.readouterr()
    assert report["measured_by"] == {
        "python": platform.python_version(),
        "path_coverage": path_coverage.__version__,
    }


def test_e5a70c1b(tmp_path, capsys):
    """Example: report of a run whose JSON names Python 3.12.0 under
    "measured_by", as another Python would write it.
    Another version of a tool can find a file's decisions or paths
    differently, so report refuses it, naming the run, rather than credit
    one path's count to another, and writes no report."""
    run, refusal = _rewritten_run_refusal(
        tmp_path, "measured_by", {"python": "3.12.0", "path_coverage": "0.0.1"}
    )
    capsys.readouterr()
    assert refusal == f"{run} was measured by other tools"
    assert not (tmp_path / "merged").exists()


def test_e5a70c35(tmp_path, capsys):
    """Example: the JSON report of a run started with no events mode.
    It names the mode its events came from, "monitoring", the default, as
    each mode can count a decision's paths differently."""
    report = json.loads(_unknown_trail_run(tmp_path).read_text())
    capsys.readouterr()
    assert report["events"] == "monitoring"


def test_e5a70c36(tmp_path, capsys):
    """Example: report,in monitoring mode, of a run whose JSON names
    "rewrite" under "events".
    Runs measured in different modes can count a decision's paths
    differently, so report refuses it, naming the run and its mode, and
    writes no report."""
    run, refusal = _rewritten_run_refusal(tmp_path, "events", "rewrite")
    capsys.readouterr()
    assert refusal == f"{run} was measured in rewrite mode, not monitoring"
    assert not (tmp_path / "merged").exists()


def test_e5a70c37(tmp_path):
    """Example: events="trace".
    An unknown events mode is refused by name, listing the modes."""
    refusal = _refusal(
        ValueError, **_covering(NEVER_IMPORTED, tmp_path, events="trace")
    )
    assert refusal == (
        "unknown events mode 'trace'; the events modes are: monitoring, rewrite"
    )


def _single_and_report(env, coverage_dir):
    """The JSON report of single_and_trails.is_new called three ways, its
    paths each taken once, measured as started from env, a run's own
    PATH_COVERAGE_* variables named as _env names them, into
    coverage_dir."""
    project = SINGLE_AND
    with _measured(
        path_coverage.start_from_env,
        _env(project, "src/**/*.py", coverage_dir, **env),
    ):
        trails = _imported(project, "single_and_trails")
        for trail_id, known in (
            ("T1", {}),
            ("T2", {"T2": {"new": True}}),
            ("T3", {"T3": {"new": False}}),
        ):
            trails.is_new(trail_id, known)
    return _report_json(coverage_dir)


def test_e5a70c38(tmp_path, capsys):
    """Example: single_and_trails.is_new called three ways, started from
    PATH_COVERAGE_EVENTS=rewrite, then with no PATH_COVERAGE_EVENTS.
    The rewrite mode's report names its mode, and, but for that, is the
    monitoring mode's: every count, path, flow and way the same."""
    rewritten = _single_and_report({"EVENTS": "rewrite"}, tmp_path / "rewrite")
    monitored = _single_and_report({}, tmp_path / "monitoring")
    capsys.readouterr()
    assert [rewritten.pop("events"), monitored.pop("events")] == [
        "rewrite",
        "monitoring",
    ]
    assert rewritten == monitored


def test_e5a70c3e(tmp_path):
    """Example: report of a saved run with max_paths=65537
    65536 paths keep analysing each function's paths to about 2 seconds
    and 120 MB of JSON, so a larger max_paths is refused before any
    report is written."""
    with pytest.raises(ValueError) as refused:
        path_coverage.report(
            **_covering(SINGLE_AND, tmp_path, max_paths=65537), runs=[]
        )
    assert str(refused.value) == (
        "max paths 65537 is more than 65536, the cap that keeps analysing"
        " each function's paths to about 2 seconds and 120 MB of JSON"
    )
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("limits", "named"),
    [({"loops": True, "max_paths": 8}, (True, 8)), ({}, (False, 4096))],
)
def test_e5a70c3f(tmp_path, capsys, limits, named):
    """Example: single_and_trails.is_new called once, its run reported
    on with loops on and max_paths 8, and with neither given.
    The report's JSON names the loops and max_paths that it was made
    with, by default loops off and max_paths 4096. So a reader of the
    JSON alone, a person or an AI, knows them."""
    run = _unknown_trail_run(tmp_path / "run", report=[])
    reported = _covering(SINGLE_AND, tmp_path / "reported", report=[])
    path_coverage.report(**reported, runs=[run], **limits)
    capsys.readouterr()
    reported = _report_json(tmp_path / "reported")
    assert (reported["loops"], reported["max_paths"]) == named


def test_e5a70c44(tmp_path):
    """Example: a run of shipping into reports/paths, neither dir there
    yet.
    The run makes both and writes path_coverage.json there, indented by
    2 for a person reading it."""
    _written_src(tmp_path, "shipping.py", SHIP_EXPRESS)
    coverage_dir = tmp_path / "reports" / "paths"
    with _measured_written(tmp_path, coverage_dir=coverage_dir):
        pass
    text = (coverage_dir / "path_coverage.json").read_text()
    assert text == json.dumps(json.loads(text), indent=2)


def test_e5a70c43(tmp_path, capsys):
    """Example: single_and_trails.is_new called once, its run reported
    on with a group, trails, of its file.
    The report's totals hold the group's own totals too: 2 of the file's
    5 paths taken."""
    run = _unknown_trail_run(tmp_path / "run", report=[])
    groups = {"trails": ["src/*_trails.py"]}
    reported = _covering(
        SINGLE_AND, tmp_path / "reported", report=[], groups=groups
    )
    path_coverage.report(**reported, runs=[run])
    capsys.readouterr()
    totals = _report_json(tmp_path / "reported")["totals"]
    assert totals["groups"] == {"trails": {"alone": [2, 5], "combined": [2, 5]}}


def test_e5a70c41(tmp_path):
    """Example: single_and_trails.is_new, 3 paths, called once by a run
    started with max_paths 1.
    A run's own report is made with the max_paths it was started with,
    naming it, and a function with more paths lists none of its ways."""
    reported = json.loads(
        _unknown_trail_run(tmp_path, report=[], max_paths=1).read_text()
    )
    flow = reported["flows"]["src/single_and_trails.py:4:0"]
    assert (reported["max_paths"], flow["ways"], "covered" in flow) == (
        1,
        3,
        False,
    )


@pytest.mark.parametrize("events", ["monitoring", "rewrite"])
def test_e5a70c40(tmp_path, events):
    """Example: ship, an if on express, then an if on log.verbose between
    # path: disable and # path: enable, then a return, called once,
    express and verbose, measured in each events mode.
    Lines between the comments are not analysed, though they run: the
    report has no decision there, ship's flow no row there, and its 2
    ways are its first if's, the call covering the true one."""
    _written_src(
        tmp_path,
        "shipping.py",
        SHIP_EXPRESS,
    )
    with _measured_written(tmp_path, events=events):
        log = types.SimpleNamespace(verbose=True, lines=[])
        order = _imported(tmp_path, "shipping").ship(
            {"id": "A7", "express": True}, log
        )
    assert (order["days"], log.lines) == (1, ["A7"])
    report = _report_json(tmp_path)
    flow = report["flows"]["src/shipping.py:1:0"]
    express, returned = {"at": "2:04", "path": [True]}, {"at": "9:04"}
    assert (
        list(report["decisions"]),
        [row["at"] for row in flow["rows"]],
        flow["ways"],
    ) == (
        ["src/shipping.py:2:4"],
        ["2:04", "9:04"],
        2,
    )
    assert (flow["covered"], flow["gaps"]) == (
        [{"way": [express, returned], "tests": listed_untested(1)}],
        [[{"at": "2:04", "path": [False]}, returned]],
    )


def test_e5a70c3b(tmp_path, capsys):
    """Example: shop, a package, its module fees holding a ternary on
    member, imported as shop.fees and called once for a member.
    A covered module inside a package is found where its package says,
    so it is measured: its one path not taken is the gap, not a
    decision never reached."""
    (tmp_path / "src" / "shop").mkdir(parents=True)
    (tmp_path / "src" / "shop" / "__init__.py").write_text("")
    (tmp_path / "src" / "shop" / "fees.py").write_text(
        source_of("def fee(member):", "    return 5 if member else 10")
    )
    sys.path.insert(0, str(tmp_path / "src"))
    try:
        with _measured_written(
            tmp_path, cover=["src/shop/fees.py"], report=["gaps"]
        ):
            assert importlib.import_module("shop.fees").fee(True) == 5
    finally:
        sys.path.remove(str(tmp_path / "src"))
        sys.modules.pop("shop.fees", None)
        sys.modules.pop("shop", None)
    assert (
        capsys.readouterr().out
        == "src/shop/fees.py:2:13 path never taken: `member` false\n"
    )


def test_e5a70c3c(tmp_path):
    """Example: a run of shipping started with max_paths=65536, the cap
    itself.
    Only a max_paths above the cap is refused; the cap is accepted, and
    the run's report names it."""
    _written_src(tmp_path, "shipping.py", SHIP_EXPRESS)
    with _measured_written(tmp_path, max_paths=65536):
        pass
    assert _report_json(tmp_path)["max_paths"] == 65536


def test_e5a70c42(tmp_path, capsys):
    """Example: another import hook first in sys.meta_path, one loading
    modules plainly, then shipping imported and ship called once,
    express. path_coverage's finder goes before every other, so shipping is
    measured: its one path not taken is the gap, not a decision never
    reached."""
    _written_src(tmp_path, "shipping.py", SHIP_EXPRESS)
    plain = importlib.machinery.PathFinder
    sys.meta_path.insert(0, plain)
    try:
        with _measured_written(tmp_path, report=["gaps"]):
            log = types.SimpleNamespace(verbose=False, lines=[])
            _imported(tmp_path, "shipping").ship(
                {"id": "A7", "express": True}, log
            )
    finally:
        sys.meta_path.remove(plain)
    assert (
        capsys.readouterr().out
        == "src/shipping.py:2:4 path never taken: `order['express']` false\n"
    )


def test_e5a70c0d(tmp_path):
    """Example: report=["post"] with no collector.
    The post reporter needs a collector to send to, so it is refused."""
    refusal = _refusal(
        ValueError, **_covering(SINGLE_AND, tmp_path, report=["post"])
    )
    assert refusal == "the post reporter needs a collector url"


def test_e5a70c0e(tmp_path, capsys):
    """Example: cover src/*.py, skip src/*_policies.py, once as skip=,
    once as PATH_COVERAGE_SKIP.
    A file a skip glob matches is not covered, though a cover glob
    matches it too.
    So never_imported_policies.py is not reported, not even as never
    reached; never_imported_flows.py still is."""
    skipped = _covering(NEVER_IMPORTED, tmp_path, skip=["src/*_policies.py"])
    starts = [
        (path_coverage.start, [], skipped),
        (
            path_coverage.start_from_env,
            [
                _env(
                    NEVER_IMPORTED,
                    "src/*.py",
                    tmp_path,
                    SKIP="src/*_rules.py,src/*_policies.py",
                )
            ],
            {},
        ),
    ]
    for start, args, settings in starts:
        with _measured(start, *args, **settings):
            pass
        assert (
            capsys.readouterr().out
            == "src/never_imported_flows.py:6:26 never reached\n"
        )


def _is_public_twice(start, *args, **settings):
    """A run, started by start with args and settings, that imports
    never_imported_flows.py, calls is_public twice, taking two of its
    three paths, and then reports. never_imported_policies.py is never
    imported."""
    with _measured(start, *args, **settings):
        flows = _imported(NEVER_IMPORTED, "never_imported_flows")
        assert flows.is_public({"public": False, "owner": "everyone"}) is True
        assert flows.is_public({"public": True, "owner": "kosli"}) is True


def test_e5a70c0f(tmp_path, capsys):
    """Example: report=["summary"], no groups, flows taking both of its 2
    paths and policies neither of its 2, each an and/or returned, so its
    last operand no leaf.
    The summary reporter prints the paths taken of all possible alone,
    then combined, over every covered file."""
    _is_public_twice(
        path_coverage.start,
        **_covering(NEVER_IMPORTED, tmp_path, report=["summary"]),
    )
    assert capsys.readouterr().out == (
        "Paths alone: 2 / 4 (50.00%)\nPaths combined: 2 / 4 (50.00%)\n"
    )


def test_e5a70c10(tmp_path, capsys):
    """Example: groups flows and policies, report summary, once as
    groups=, once as PATH_COVERAGE_GROUPS.
    The summary prints each group as a heading, its totals indented under
    it, with no total over every group.
    The JSON report's totals hold each group's own totals too.
    A PATH_COVERAGE_GROUPS name ends at its entry's first colon, so a
    glob may hold one, as src/*[_:]flows.py does."""
    groups = {"flows": ["src/*_flows.py"], "policies": ["src/*_policies.py"]}
    env = _env(
        NEVER_IMPORTED,
        "src/*.py",
        tmp_path,
        REPORT="summary",
        GROUPS="flows:src/*[_:]flows.py,policies:src/*_policies.py",
    )
    settings = _covering(
        NEVER_IMPORTED, tmp_path, report=["summary"], groups=groups
    )
    starts = [
        (path_coverage.start, [], settings),
        (path_coverage.start_from_env, [env], {}),
    ]
    for start, args, settings in starts:
        _is_public_twice(start, *args, **settings)
        assert capsys.readouterr().out == (
            "flows:\n"
            "  Paths alone: 2 / 2 (100.00%)\n"
            "  Paths combined: 2 / 2 (100.00%)\n"
            "policies:\n"
            "  Paths alone: 0 / 2 (0.00%)\n"
            "  Paths combined: 0 / 2 (0.00%)\n"
        )
        report = _report_json(tmp_path)
        assert report["totals"] == {
            "alone": [2, 4],
            "combined": [2, 4],
            "groups": {
                "flows": {"alone": [2, 2], "combined": [2, 2]},
                "policies": {"alone": [0, 2], "combined": [0, 2]},
            },
        }


def test_e5a70c11(tmp_path):
    """Example: group shop, fee called once.
    Each group's JSON totals have a combined total too."""
    report = _member_fee_report(
        tmp_path, report=[], groups={"shop": ["src/*_shop.py"]}
    )
    assert report["totals"]["groups"] == {
        "shop": {"alone": [2, 4], "combined": [3, 5]},
    }


def test_e5a70c18(tmp_path, capsys):
    """Example: return "café" if a and b else "x", é one character of two
    bytes, called once.
    Every column that the reports give counts characters, as the leaf
    spans do. The conditional is named at its if, column 18, the and at
    its keyword, column 23, and the return's two rows, its two decisions,
    are at the same columns."""
    _written_src(
        tmp_path,
        "cafe_label.py",
        source_of(
            "def label(a, b):",
            '    return "café" if a and b else "x"',
        ),
    )
    with _measured_written(tmp_path):
        assert _imported(tmp_path, "cafe_label").label(True, True) == "café"
    report = _report_json(tmp_path)
    assert sorted(report["decisions"]) == [
        "src/cafe_label.py:2:18",
        "src/cafe_label.py:2:23",
    ]
    rows = report["flows"]["src/cafe_label.py:1:0"]["rows"]
    assert [row["at"] for row in rows] == ["2:18", "2:23"]
    assert list(report["tree"]["src/cafe_label.py"]["1:0"]) == ["2:18", "2:23"]


def test_e5a70c19(tmp_path):
    """Example: match kata: case _ if started: return "ready", then return
    "waiting", called once started and once not.
    A last case of _ with a guard does not match anything: when its guard
    is false no case is taken, a path of its own. So both paths are taken
    once, including the one where nothing matched, and there are no gaps."""
    _written_src(
        tmp_path,
        "guarded_gate.py",
        source_of(
            "def state(kata, started):",
            "    match kata:",
            "        case _ if started:",
            '            return "ready"',
            '    return "waiting"',
        ),
    )
    with _measured_written(tmp_path):
        gate = _imported(tmp_path, "guarded_gate")
        states = [gate.state("K5", True), gate.state("K5", False)]
    report = _report_json(tmp_path)
    assert [states, report["paths"]["src/guarded_gate.py:2:4"]["taken"]] == [
        ["ready", "waiting"],
        [
            {"path": [True, True], "tests": listed_untested(1)},
            {"path": [True, False], "tests": listed_untested(1)},
        ],
    ]


ORDERS = source_of(
    "class Order:",
    "    def ship(self, express, paid):",
    "        def carrier(heavy):",
    '            return "truck" if heavy else "van"',
    "        if express and paid:",
    "            return carrier(True)",
    "        return carrier(False)",
    "",
    "    def total(self, items, vip):",
    "        return sum(items) if vip or items else 0",
    "",
    "",
    "def refund(order, late):",
    "    return 10 if late else 0",
)

# The statements of ORDERS reached in the scope of Order.ship, its
# nested carrier included, when _ordered calls ship once.
SHIP_SCOPE_REACHED = {
    "src/orders.py:2:4": listed_untested(1),
    "src/orders.py:3:8": listed_untested(1),
    "src/orders.py:4:12": listed_untested(1),
    "src/orders.py:5:8": listed_untested(1),
    "src/orders.py:6:12": listed_untested(1),
}


def _ordered(
    tmp_path, report, covers=("src/orders.py::Order.ship",), **settings
):
    """The JSON report of a run covering covers, globs of ORDERS's file
    src/orders.py, with the reporters report and settings, the rest of
    start's settings, eg groups. The run makes one call each of ship (an
    express paid order, so carrier's truck), total and refund."""
    _written_src(tmp_path, "orders.py", ORDERS)
    with _measured_written(
        tmp_path, cover=list(covers), report=report, **settings
    ):
        orders = _imported(tmp_path, "orders")
        assert orders.Order().ship(True, True) == "truck"
        assert orders.Order().total([1], False) == 1
        assert orders.refund(None, True) == 10
    return _report_json(tmp_path)


def test_e5a70c1c(tmp_path):
    """Example: cover src/orders.py::Order.ship of ORDERS, an Order whose
    ship holds a nested carrier, beside Order.total and a function refund.
    A cover glob's ::qualname keeps only the decisions and flows inside
    that scope, a def nested in it included: ship's if and and, and
    carrier's conditional. total's and refund's are not measured, nor
    counted in the totals: 3 of ship's 7 paths alone, 4 of its 9
    combined, as a file holding ship alone gives. The JSON's paths, the
    statements reached, and the flows in its tree, are of that scope
    only."""
    report = _ordered(tmp_path, [])
    kept = ["src/orders.py:4:27", "src/orders.py:5:19", "src/orders.py:5:8"]
    assert [
        sorted(report["decisions"]),
        sorted(report["paths"]),
        sorted(report["flows"]),
        report["totals"],
        report["reached"],
        sorted(report["tree"]["src/orders.py"]),
    ] == [
        kept,
        kept,
        ["src/orders.py:2:4", "src/orders.py:3:8"],
        {"alone": [3, 7], "combined": [4, 9]},
        SHIP_SCOPE_REACHED,
        ["2:4", "3:8"],
    ]


def test_e5a70c48(tmp_path, capsys):
    """Example: cover src/ship.py::ship, a def whose default rate is
    2 if FAST else 1, called once with fast true.
    The default is evaluated once, by the module's code as it runs the
    def, never by a call of ship, so it is no decision of ship's. It is
    neither measured nor reported, and the one gap is in ship's body."""
    _written_src(tmp_path, "ship.py", SHIP_RATE_DEFAULT)
    with _measured_written(
        tmp_path, cover=["src/ship.py::ship"], report=["gaps"]
    ):
        assert _imported(tmp_path, "ship").ship(True) == 2
    assert sorted(_report_json(tmp_path)["decisions"]) == ["src/ship.py:3:16"]
    assert (
        capsys.readouterr().out
        == "src/ship.py:3:16 path never taken: `fast` false\n"
    )


def test_e5a70c45(tmp_path):
    """Example: two covers of src/orders.py, ::Order.ship and ::refund.
    The file's measured lines are those of both scopes: ship's and
    carrier's decisions, and refund's, but not total's."""
    report = _ordered(
        tmp_path,
        [],
        covers=["src/orders.py::Order.ship", "src/orders.py::refund"],
    )
    assert sorted(report["decisions"]) == [
        "src/orders.py:14:14",
        "src/orders.py:4:27",
        "src/orders.py:5:19",
        "src/orders.py:5:8",
    ]


def test_e5a70c23(tmp_path, capsys):
    """Example: cover src/orders.py::Order.ship of ORDERS.
    The gaps printed are ship's and carrier's only."""
    _ordered(tmp_path, ["gaps"])
    assert capsys.readouterr().out == (
        "src/orders.py:4:27 path never taken: `heavy` false\n"
        "src/orders.py:5:8 path never taken: `express and paid` false\n"
        "src/orders.py:5:19 path never taken: `express` true, `paid` false\n"
        "src/orders.py:5:19 path never taken: `express` false\n"
    )


def test_e5a70c24(tmp_path, capsys):
    """Example: cover src/orders.py::Order.ship of ORDERS.
    The summary's totals count ship's and carrier's paths only."""
    _ordered(tmp_path, ["summary"])
    assert capsys.readouterr().out == (
        "Paths alone: 3 / 7 (42.86%)\nPaths combined: 4 / 9 (44.44%)\n"
    )


def test_e5a70c25(tmp_path):
    """Example: cover src/orders.py::Order.ship of ORDERS, in a group
    orders of src/orders.py.
    A group's totals count only the scope's paths: ship's and carrier's,
    3 of 7 alone, 4 of 9 combined, as the run's own totals do."""
    report = _ordered(tmp_path, [], groups={"orders": ["src/orders.py"]})
    assert report["totals"]["groups"] == {
        "orders": {"alone": [3, 7], "combined": [4, 9]}
    }


@pytest.mark.parametrize(
    ("cover", "refusal"),
    [
        (
            "src/orders.py:Order.ship",
            "cover 'src/orders.py:Order.ship' matches no file",
        ),
        ("Order.total", "cover 'Order.total' matches no file"),
        (
            " src/orders.py::Order.ship",
            "cover ' src/orders.py::Order.ship' matches no file",
        ),
        ("src/orders.py::", "cover 'src/orders.py::': '' is not a qualname"),
        (
            "src/orders.py::Order::ship",
            "cover 'src/orders.py::Order::ship': "
            "'Order::ship' is not a qualname",
        ),
        (
            "src/orders.py::Order.",
            "cover 'src/orders.py::Order.': 'Order.' is not a qualname",
        ),
        (
            "src/orders.py:: Order.ship",
            "cover 'src/orders.py:: Order.ship': "
            "' Order.ship' is not a qualname",
        ),
    ],
)
def test_e5a70c28(tmp_path, cover, refusal):
    """Example: covers mistyped beside src/orders.py of ORDERS.
    A cover whose glob matches no file, or whose qualname is not names
    joined by dots, is refused at start, naming it, never measuring less
    than asked. The mistyped covers hold one colon, a stray name after a
    comma, a space, or an empty or ::-joined or dot-ended qualname."""
    _written_src(tmp_path, "orders.py", ORDERS)
    assert (
        _refusal(
            ValueError,
            **_written(tmp_path, cover=["src/orders.py::Order.ship", cover]),
        )
        == refusal
    )


@pytest.mark.parametrize("skip", ["src/migrations/*.py", "lib/*.py"])
def test_e5a70c29(tmp_path, skip):
    """Example: cover src/*.py of ORDERS in src/orders.py, beside
    lib/rates.py, with a skip of a missing dir or of an uncovered file.
    A skip glob matching no covered file is refused at start, naming it,
    as it skips nothing, so is a mistake."""
    _written_src(tmp_path, "orders.py", ORDERS)
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "rates.py").write_text(source_of("VAT = 20"))
    refusal = _refusal(ValueError, **_written(tmp_path, skip=[skip]))
    assert refusal == f"skip {skip!r} matches no covered file"


def test_e5a70c2a(tmp_path):
    """Example: cover src/*.py of ORDERS in src/orders.py, with a group
    billing of src/billing/*.py.
    A group glob matching no covered file is refused at start, naming the
    group and the glob, as the group could only ever total 0 / 0."""
    _written_src(tmp_path, "orders.py", ORDERS)
    groups = {"billing": ["src/billing/*.py"]}
    refusal = _refusal(ValueError, **_written(tmp_path, groups=groups))
    assert (
        refusal == "group 'billing': 'src/billing/*.py' matches no covered file"
    )


@pytest.mark.parametrize(
    ("variable", "value", "refusal"),
    [
        (
            "PATH_COVERAGE_COVER",
            "src/*.py,",
            "PATH_COVERAGE_COVER has an empty entry: 'src/*.py,'",
        ),
        (
            "PATH_COVERAGE_SKIP",
            "src/*_policies.py,",
            "PATH_COVERAGE_SKIP has an empty entry: 'src/*_policies.py,'",
        ),
        ("PATH_COVERAGE_SKIP", "", "PATH_COVERAGE_SKIP has an empty entry: ''"),
        (
            "PATH_COVERAGE_REPORT",
            "gaps,,summary",
            "PATH_COVERAGE_REPORT has an empty entry: 'gaps,,summary'",
        ),
        (
            "PATH_COVERAGE_GROUPS",
            "flows:src/*_flows.py,",
            "PATH_COVERAGE_GROUPS has an empty entry: 'flows:src/*_flows.py,'",
        ),
        (
            "PATH_COVERAGE_GROUPS",
            "flows",
            "PATH_COVERAGE_GROUPS entry 'flows' is not name:glob",
        ),
        (
            "PATH_COVERAGE_GROUPS",
            "flows:",
            "PATH_COVERAGE_GROUPS entry 'flows:' is not name:glob",
        ),
        (
            "PATH_COVERAGE_GROUPS",
            ":src/*_flows.py",
            "PATH_COVERAGE_GROUPS entry ':src/*_flows.py' is not name:glob",
        ),
    ],
)
def test_e5a70c2b(tmp_path, variable, value, refusal):
    """Example: PATH_COVERAGE_* lists mistyped, over never_imported.
    A list variable set with an empty entry (a stray or trailing comma,
    or set to ''), or a group entry that is not a name and a glob, is
    refused at start, naming the variable and its value. It is never
    dropped."""
    env = _env(NEVER_IMPORTED, "src/*.py", tmp_path)
    with pytest.raises(ValueError) as refused:
        path_coverage.start_from_env(
            {**env, variable: value}, on_exit=lambda report: None
        )
    assert str(refused.value) == refusal


@pytest.mark.parametrize(
    ("settings", "refusal"),
    [
        ({"cover": []}, "cover is empty, so nothing would be measured"),
        (
            {"cover": ["src/*.py", ""]},
            "cover has an empty entry: ['src/*.py', '']",
        ),
        ({"skip": [""]}, "skip has an empty entry: ['']"),
        ({"groups": {"flows": []}}, "group 'flows' has no globs"),
        (
            {"groups": {"": ["src/*_flows.py"]}},
            "a group has an empty name: {'': ['src/*_flows.py']}",
        ),
        ({"groups": {"flows": [""]}}, "group 'flows' has an empty entry: ['']"),
    ],
)
def test_e5a70c2c(tmp_path, settings, refusal):
    """Example: start's lists mistyped, over never_imported.
    An empty cover, an empty entry in cover, skip or a group's globs, a
    group with no globs, or a group with no name, is refused at start,
    naming it, as each would quietly measure or total less than asked."""
    assert (
        _refusal(
            ValueError,
            **_covering(NEVER_IMPORTED, tmp_path, **settings),
        )
        == refusal
    )


def test_e5a70c26(tmp_path):
    """Example: report,covering src/orders.py::Order.ship, the JSON
    report of a run that covered ORDERS whole, calling ship, total and
    refund.
    The merged report keeps only the scope: its decisions, totals and
    reached are ship's and carrier's, though the run counted total's and
    refund's too."""
    _ordered(tmp_path, [], covers=["src/orders.py"])
    path_coverage.report(
        **_written(
            tmp_path,
            cover=["src/orders.py::Order.ship"],
            coverage_dir=tmp_path / "merged",
        ),
        runs=[tmp_path / "path_coverage.json"],
    )
    merged = _report_json(tmp_path / "merged")
    assert [
        sorted(merged["decisions"]),
        merged["totals"],
        merged["reached"],
    ] == [
        ["src/orders.py:4:27", "src/orders.py:5:19", "src/orders.py:5:8"],
        {"alone": [3, 7], "combined": [4, 9]},
        SHIP_SCOPE_REACHED,
    ]


# An Order whose property size has a getter and a setter, both defs named
# size, beside a def total.
SIZE_PROPERTY = source_of(
    "class Order:",
    "    @property",
    "    def size(self):",
    '        return "big" if self.big else "small"',
    "",
    "    @size.setter",
    "    def size(self, weight):",
    "        self.big = weight > 5 and weight < 50",
    "",
    "    def total(self, items, vip):",
    "        return sum(items) if vip or items else 0",
)


def test_e5a70c1d(tmp_path):
    """Example: cover src/orders.py::Order.size, where size is a property
    whose getter and setter are both defs named size.
    A ::qualname naming two defs keeps both: the getter's conditional and
    the setter's and, and their two flows. total's are not measured."""
    _written_src(tmp_path, "orders.py", SIZE_PROPERTY)
    with _measured_written(tmp_path, cover=["src/orders.py::Order.size"]):
        order = _imported(tmp_path, "orders").Order()
        order.size = 10
        assert [order.size, order.total([1], False)] == ["big", 1]
    report = _report_json(tmp_path)
    assert [sorted(report["decisions"]), sorted(report["flows"])] == [
        ["src/orders.py:4:21", "src/orders.py:8:30"],
        ["src/orders.py:3:4", "src/orders.py:7:4"],
    ]


# An Order whose one def, ship, holds one conditional and no nested def.
AIR_OR_SEA = source_of(
    "class Order:",
    "    def ship(self, express):",
    '        return "air" if express else "sea"',
)


def test_e5a70c1e(tmp_path):
    """A cover whose ::qualname names nothing in a file its glob matches is
    refused at start, naming the cover, the deepest def or class found,
    and the name it lacks, eg Order.post in an orders.py whose Order has
    only ship."""
    _written_src(tmp_path, "orders.py", AIR_OR_SEA)
    cover = ["src/orders.py::Order.post"]
    refusal = _refusal(ValueError, **_written(tmp_path, cover=cover))
    assert refusal == (
        "cover 'src/orders.py::Order.post': "
        "class Order in src/orders.py has no post"
    )


def test_e5a70c1f(tmp_path):
    """A cover whose glob matches two files, only one of them holding
    its ::qualname, is refused at start, naming the cover, the file
    without it and the name it lacks, eg Order.ship over orders.py and
    refunds.py."""
    _written_src(tmp_path, "orders.py", AIR_OR_SEA)
    (tmp_path / "src" / "refunds.py").write_text(
        source_of("def refund(order, late):", "    return 10 if late else 0")
    )
    cover = ["src/*.py::Order.ship"]
    refusal = _refusal(ValueError, **_written(tmp_path, cover=cover))
    assert (
        refusal == "cover 'src/*.py::Order.ship': src/refunds.py has no Order"
    )


def test_e5a70c20(tmp_path):
    """A cover whose ::qualname goes deeper than a file's defs is refused
    at start, naming the deepest def found and the name it lacks, eg
    Order.ship.helper when ship holds no helper."""
    _written_src(tmp_path, "orders.py", AIR_OR_SEA)
    cover = ["src/orders.py::Order.ship.helper"]
    refusal = _refusal(ValueError, **_written(tmp_path, cover=cover))
    assert refusal == (
        "cover 'src/orders.py::Order.ship.helper': "
        "def Order.ship in src/orders.py has no helper"
    )


def test_e5a70c21(tmp_path):
    """Example: cover src/text.py::newline, where newline is defined once
    in an if and once in its else.
    A ::qualname names defs inside an if as it names any other: both
    newlines' conditionals are kept, and their flows; width's are not."""
    _written_src(
        tmp_path,
        "text.py",
        source_of(
            "import sys",
            "",
            'if sys.platform == "win32":',
            "    def newline(raw):",
            '        return "\\n" if raw else "\\r\\n"',
            "else:",
            "    def newline(raw):",
            '        return "\\r" if raw else "\\n"',
            "",
            "",
            "def width(text, wide):",
            "    return 2 if wide else 1",
        ),
    )
    with _measured_written(tmp_path, cover=["src/text.py::newline"]):
        text = _imported(tmp_path, "text")
        assert [text.newline(False), text.width("ab", False)] == ["\n", 1]
    report = _report_json(tmp_path)
    assert [sorted(report["decisions"]), sorted(report["flows"])] == [
        ["src/text.py:5:20", "src/text.py:8:20"],
        ["src/text.py:4:4", "src/text.py:7:4"],
    ]


def test_e5a70c22(tmp_path):
    """Example: cover src/orders.py::Order.carrier, carrier a @property,
    beside Order.total.
    Code outside a ::qualname's scope runs as plain Python: total gets no
    monitoring events and no leaf of it is wrapped. carrier, decorated,
    gets both, its scope starting at its decorator."""
    _written_src(
        tmp_path,
        "orders.py",
        source_of(
            "class Order:",
            "    express = True",
            "    paid = True",
            "",
            "    @property",
            "    def carrier(self):",
            "        return True if self.express and self.paid else False",
            "",
            "    def total(self, items, vip):",
            "        return sum(items) if vip or items else 0",
        ),
    )
    path_coverage.start(
        **_written(tmp_path, cover=["src/orders.py::Order.carrier"]),
        on_exit=lambda report: None,
    )
    try:
        order = _imported(tmp_path, "orders").Order
        tool = path_coverage.monitor._tool
        carrier, total = order.carrier.fget.__code__, order.total.__code__
        seen = [
            sys.monitoring.get_local_events(tool, carrier) != 0,
            sys.monitoring.get_local_events(tool, total),
            inserted_records.NAME in carrier.co_names,
            inserted_records.NAME in total.co_names,
        ]
    finally:
        path_coverage.stop()
    assert seen == [True, 0, True, False]


def test_e5a70c2d(tmp_path, capsys):
    """Example: save called as a dry run, then twice for real.
    Each flow lists the ways its calls took, whole: each step a decision
    row's path or a statement row reached, in the order taken, with how
    many calls took that way."""
    _written_src(tmp_path, "saving.py", SAVE)
    with _measured_written(tmp_path):
        saving = _imported(tmp_path, "saving")
        saved = [
            saving.save("R1", True, [], []),
            saving.save("R2", False, [], []),
            saving.save("R3", False, [], []),
        ]
    report = _report_json(tmp_path)
    assert [
        capsys.readouterr().out,
        saved,
        report["flows"]["src/saving.py:1:0"]["taken"],
    ] == [
        "would save R1\n",
        [None, 1, 1],
        [
            {
                "way": [
                    {"at": "2:04", "path": [False]},
                    {"at": "6:04", "path": [True]},
                    {"at": "8:04"},
                ],
                "tests": listed_untested(2),
            },
            {
                "way": [{"at": "2:04", "path": [True]}, {"at": "4:08"}],
                "tests": listed_untested(1),
            },
        ],
    ]


def test_e5a70c2e(tmp_path, capsys):
    """Example: a module setting MODE by a conditional, then save, called
    as a dry run and for real; that run's JSON report reported on.
    The merged report lists the same ways save's calls took, read back
    from the report's flows; the top flow, which no call runs, lists none."""
    _written_src(
        tmp_path,
        "saving.py",
        source_of(
            "MODE = 'cli' if __name__ == '__main__' else 'lib'",
            "",
            "",
        )
        + SAVE,
    )
    with _measured_written(tmp_path, coverage_dir=tmp_path / "run"):
        saving = _imported(tmp_path, "saving")
        saving.save("R1", True, [], [])
        saving.save("R2", False, [], [])
    capsys.readouterr()
    flows = _written_rereport(tmp_path, "merged")["flows"]
    assert [
        flows["src/saving.py:4:0"]["taken"],
        "taken" in flows["src/saving.py:1:13"],
    ] == [
        [
            {
                "way": [
                    {"at": "5:04", "path": [False]},
                    {"at": "9:04", "path": [True]},
                    {"at": "11:04"},
                ],
                "tests": listed_untested(1),
            },
            {
                "way": [{"at": "5:04", "path": [True]}, {"at": "7:08"}],
                "tests": listed_untested(1),
            },
        ],
        False,
    ]


def test_e5a70c2f(tmp_path):
    """Example: two generators of steps, one fast and one not, resumed in
    turn, each suspended before its if.
    A generator's call is one way however often it resumes: each lists its
    own if's path, never the other's."""
    _written_src(
        tmp_path,
        "stepping.py",
        source_of(
            "def steps(fast):",
            "    yield 'start'",
            "    if fast:",
            "        yield 'skip'",
            "    yield 'done'",
        ),
    )
    with _measured_written(tmp_path):
        stepping = _imported(tmp_path, "stepping")
        fast, slow = stepping.steps(True), stepping.steps(False)
        firsts = [next(fast), next(slow)]
        rests = [list(slow), list(fast)]
    report = _report_json(tmp_path)
    assert [firsts, rests, report["flows"]["src/stepping.py:1:0"]["taken"]] == [
        ["start", "start"],
        [["done"], ["skip", "done"]],
        [
            {
                "way": [{"at": "3:04", "path": [False]}],
                "tests": listed_untested(1),
            },
            {
                "way": [{"at": "3:04", "path": [True]}],
                "tests": listed_untested(1),
            },
        ],
    ]


def test_e5a70c30(tmp_path):
    """Example: total of 3 orders, paid, unpaid, paid; then of 1 paid
    order; then of none.
    A call's way holds its for once, as 0, 1 or 2+ items, however many
    passes it made; the flow lists each pass's own way under its for, so
    the ways kept never grow with the passes made."""
    amounts = _totalled(tmp_path, tmp_path)
    flow = _report_json(tmp_path)["flows"]["src/totals.py:1:0"]
    assert [amounts, flow["taken"], flow["passes"]] == [[60, 30, 0], *TOTALLED]


def test_e5a70c31(tmp_path):
    """Example: total of 3 orders, then of 1, then of none; that run's
    JSON report reported on.
    The merged report lists the same passes of total's for, read back
    from the report's flows."""
    _totalled(tmp_path, tmp_path / "run")
    flow = _written_rereport(tmp_path, "merged")["flows"]["src/totals.py:1:0"]
    assert [flow["taken"], flow["passes"]] == TOTALLED


def test_e5a70c32(tmp_path):
    """Example: first_late of a prompt order, a late one, then another
    prompt one, returning inside its for; then of 1 prompt order.
    A loop left by a return still counts its passes: the call's way ends
    on it, 2+ items, its last pass ending on the return."""
    _written_src(
        tmp_path,
        "lateness.py",
        source_of(
            "def first_late(orders):",
            "    for order in orders:",
            "        if order['late']:",
            "            return order['id']",
            "    return None",
        ),
    )
    with _measured_written(tmp_path):
        lateness = _imported(tmp_path, "lateness")
        prompt, late = {"id": "O1", "late": False}, {"id": "O2", "late": True}
        found = [
            lateness.first_late([prompt, late, prompt]),
            lateness.first_late([prompt]),
        ]
    flow = _report_json(tmp_path)["flows"]["src/lateness.py:1:0"]
    prompt, late = (
        [{"at": "3:08", "path": [False]}],
        [{"at": "3:08", "path": [True]}, {"at": "4:12"}],
    )
    assert [found, flow["taken"], flow["passes"]] == [
        ["O2", None],
        [
            {
                "way": [
                    {"at": "2:04", "path": ["1 item"], "passes": [prompt]},
                    {"at": "5:04"},
                ],
                "tests": listed_untested(1),
            },
            {
                "way": [
                    {
                        "at": "2:04",
                        "path": ["2+ items"],
                        "passes": [prompt, late],
                    }
                ],
                "tests": listed_untested(1),
            },
        ],
        {
            "2:04": [
                {
                    "way": [{"at": "3:08", "path": [False]}],
                    "tests": listed_untested(2),
                },
                {
                    "way": [{"at": "3:08", "path": [True]}, {"at": "4:12"}],
                    "tests": listed_untested(1),
                },
            ]
        },
    ]


def test_e5a70c33(tmp_path):
    """Example: insides of 3 spans, each spanned, its None a -1, by a
    generator expression, then tested within (1, 9).
    A finished call's frame id, reused by a generator expression's frame,
    takes none of its steps: each of span's and within's ways holds its
    own call's steps alone."""
    _written_src(
        tmp_path,
        "spans.py",
        source_of(
            "def within(inner, outer):",
            "    return outer[0] <= inner[0] and inner[1] <= outer[1]",
            "",
            "def span(parts):",
            "    return tuple(-1 if part is None else part for part in parts)",
            "",
            "def insides(spans, outer):",
            "    return [within(span(parts), outer) for parts in spans]",
        ),
    )
    with _measured_written(tmp_path):
        found = _imported(tmp_path, "spans").insides(
            [(2, 5), (0, None), (4, 12)], (1, 9)
        )
    flows = _report_json(tmp_path)["flows"]
    assert [
        found,
        flows["src/spans.py:1:0"]["taken"],
        flows["src/spans.py:4:0"]["taken"],
    ] == [
        [True, False, False],
        [
            {
                "way": [{"at": "2:32", "path": [False]}],
                "tests": listed_untested(1),
            },
            {
                "way": [{"at": "2:32", "path": [True]}],
                "tests": listed_untested(2),
            },
        ],
        [{"way": [{"at": "5:04"}], "tests": listed_untested(3)}],
    ]


def test_e5a70c34(tmp_path):
    """Example: paid_amounts, a list comprehension with a filter, of 3
    orders, paid, unpaid, paid; then of 1 paid order; then of none.
    A list comprehension is a loop as a for is: the call's way holds it
    once, as 0, 1 or 2+ items, and each item's own way, its filter's
    path, is counted under it."""
    _written_src(
        tmp_path,
        "amounts.py",
        source_of(
            "def paid_amounts(orders):",
            "    return [order['amount'] for order in orders if order['paid']]",
        ),
    )
    with _measured_written(tmp_path):
        amounts = _imported(tmp_path, "amounts")
        paid, unpaid = (
            {"paid": True, "amount": 30},
            {"paid": False, "amount": 12},
        )
        found = [
            amounts.paid_amounts([paid, unpaid, paid]),
            amounts.paid_amounts([paid]),
            amounts.paid_amounts([]),
        ]
    flow = _report_json(tmp_path)["flows"]["src/amounts.py:1:0"]
    paid, unpaid = (
        [{"at": "2:48", "path": [True]}],
        [{"at": "2:48", "path": [False]}],
    )
    assert [found, flow["taken"], flow["passes"]] == [
        [[30, 30], [30], []],
        [
            {
                "way": [
                    {"at": "2:04"},
                    {"at": "2:28", "path": ["0 items"], "passes": []},
                ],
                "tests": listed_untested(1),
            },
            {
                "way": [
                    {"at": "2:04"},
                    {"at": "2:28", "path": ["1 item"], "passes": [paid]},
                ],
                "tests": listed_untested(1),
            },
            {
                "way": [
                    {"at": "2:04"},
                    {
                        "at": "2:28",
                        "path": ["2+ items"],
                        "passes": [unpaid, paid],
                    },
                ],
                "tests": listed_untested(1),
            },
        ],
        {
            "2:28": [
                {
                    "way": [{"at": "2:48", "path": [False]}],
                    "tests": listed_untested(1),
                },
                {
                    "way": [{"at": "2:48", "path": [True]}],
                    "tests": listed_untested(3),
                },
            ]
        },
    ]


# The taken ways, then the passes, of total's flow, called on 3 orders,
# paid, unpaid, paid, then on 1 paid order, then on none.
PAID_PASS, UNPAID_PASS = (
    [{"at": "4:08", "path": [True]}],
    [{"at": "4:08", "path": [False]}],
)

TOTALLED = [
    [
        {
            "way": [
                {"at": "3:04", "path": ["0 items"], "passes": []},
                {"at": "6:04"},
            ],
            "tests": listed_untested(1),
        },
        {
            "way": [
                {"at": "3:04", "path": ["1 item"], "passes": [PAID_PASS]},
                {"at": "6:04"},
            ],
            "tests": listed_untested(1),
        },
        {
            "way": [
                {
                    "at": "3:04",
                    "path": ["2+ items"],
                    "passes": [UNPAID_PASS, PAID_PASS],
                },
                {"at": "6:04"},
            ],
            "tests": listed_untested(1),
        },
    ],
    {
        "3:04": [
            {
                "way": [{"at": "4:08", "path": [False]}],
                "tests": listed_untested(1),
            },
            {
                "way": [{"at": "4:08", "path": [True]}],
                "tests": listed_untested(3),
            },
        ]
    },
]


def _totalled(project, coverage_dir):
    """The amounts total gives, written as TOTAL in project's src/, called
    on 3 orders, paid, unpaid, paid, then on 1 paid order, then on none,
    measured into coverage_dir."""
    _written_src(project, "totals.py", TOTAL)
    with _measured_written(project, coverage_dir=coverage_dir):
        totals = _imported(project, "totals")
        paid, unpaid = (
            {"paid": True, "amount": 30},
            {"paid": False, "amount": 12},
        )
        amounts = [
            totals.total([paid, unpaid, paid]),
            totals.total([paid]),
            totals.total([]),
        ]
    return amounts


def test_e5a70c13(tmp_path):
    """Example: fee never called.
    The JSON report says no statement was reached: reached is {}.
    So fee's rows are known, and not taken: combined [0, 5]."""
    with _measured(
        path_coverage.start,
        root=PROJECTS / "two_decisions",
        cover=["src/*.py"],
        coverage_dir=tmp_path,
        report=[],
    ):
        pass
    report = _report_json(tmp_path)
    assert report["reached"] == {}
    assert report["totals"] == {"alone": [0, 4], "combined": [0, 5]}


def test_e5a70c14(tmp_path):
    """Example: fee called with member and not big, its report's reached
    then dropped, as a run that counted no statement writes it, then
    report of that report.
    So report cannot say fee's return, a row that is no decision, was reached.
    It counts as not taken: combined [2, 5], never more than ran.
    Its merged report has no reached either."""
    unreached = _member_fee_report(tmp_path / "run", report=[])
    del unreached["reached"]
    saved = tmp_path / "run" / "path_coverage.json"
    saved.write_text(json.dumps(unreached))
    path_coverage.report(
        root=PROJECTS / "two_decisions",
        cover=["src/*.py"],
        coverage_dir=tmp_path / "merged",
        runs=[saved],
        report=[],
    )
    report = _report_json(tmp_path / "merged")
    assert "reached" not in report
    assert report["totals"] == {"alone": [2, 4], "combined": [2, 5]}


def test_e5a70c03():
    """Without PATH_COVERAGE_COVER, start_from_env starts nothing."""
    exits = []
    started = path_coverage.start_from_env(
        {"PATH_COVERAGE_ROOT": "/app"}, on_exit=exits.append
    )
    assert started is False
    assert exits == []


def test_e5a70c15(tmp_path):
    """Example: cover *.py and skip vendored.py under root, then imports of
    covered.py, vendored.py, lib/other.py, a namespace package, a module
    outside root, and one that does not exist.
    Only covered.py is instrumented, its run recorded. The others load as
    they would without path coverage: the skipped one, the one that no
    cover glob matches, the one outside root and the namespace package,
    which has no source. The missing one still fails to import."""
    root, outside = tmp_path / "root", tmp_path / "outside"
    for file in (
        root / "covered.py",
        root / "vendored.py",
        root / "lib" / "other.py",
        outside / "away.py",
    ):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(source_of("VALUE = 1"))
    (root / "spaced").mkdir()
    sys.path[:0] = [str(root), str(root / "lib"), str(outside)]
    path_coverage.start(
        root=root,
        cover=["*.py"],
        skip=["vendored.py"],
        coverage_dir=tmp_path,
        on_exit=lambda report: None,
    )
    try:
        imported = [
            __import__(name)
            for name in ("covered", "vendored", "other", "spaced", "away")
        ]
        with pytest.raises(ModuleNotFoundError):
            __import__("nowhere_at_all")
    finally:
        path_coverage.stop()
        del sys.path[:3]
        for name in ("covered", "vendored", "other", "spaced", "away"):
            sys.modules.pop(name)
    instrumented = [
        module.__name__
        for module in imported
        if "__path_coverage__" in vars(module)
    ]
    assert instrumented == ["covered"]


def test_e5a70c16(tmp_path, capsys):
    """Example: start_from_env with PATH_COVERAGE_COLLECTOR, a collector's
    url, and no PATH_COVERAGE_REPORT.
    The reporters default to post, so the exit report is sent to that
    collector, which saves it, and nothing is printed."""
    with _collector(tmp_path / "runs") as collector:
        env = _env(
            SINGLE_AND,
            "src/**/*.py",
            tmp_path / "coverage",
            COLLECTOR=collector,
        )
        with _measured(path_coverage.start_from_env, env):
            pass
    assert capsys.readouterr().out == ""
    assert [path.name for path in (tmp_path / "runs").iterdir()] == [
        "run-0001.json"
    ]


# The ways lines of is_new after _old_trail_run: its 2 untested paths.
OLD_TRAIL_WAYS = (
    "src/single_and_trails.py:4 is_new() has 2 untested paths.\n"
    "Add tests that take each of these paths:\n"
    f"  1. line 6 `trail_id in trails` true, {NEW} true\n"
    "  2. line 6 `trail_id in trails` false\n"
)


def _old_trail_run(coverage_dir, reporters):
    """A run of single_and started from env with PATH_COVERAGE_REPORT
    reporters, is_new called once on trail T3, known and not new, so
    leaving the 2 paths OLD_TRAIL_WAYS lists, reported into
    coverage_dir."""
    project = SINGLE_AND
    with _measured(
        path_coverage.start_from_env,
        _env(project, "src/**/*.py", coverage_dir, REPORT=reporters),
    ):
        trails = _imported(project, "single_and_trails")
        assert trails.is_new("T3", {"T3": {"new": False}}) is False


def test_e5a70c39(tmp_path, capsys):
    """The ways reporter prints each function's untested paths, each as
    the choices a test must make, the ternary left out as its and decides
    it."""
    _old_trail_run(tmp_path, "ways")
    assert capsys.readouterr().out == OLD_TRAIL_WAYS


def test_e5a70c3a(tmp_path, capsys):
    """Every run writes the ways lines to path_coverage.ways.txt in the
    coverage dir, whatever reporters print, so a later check can show
    them; ways itself prints them."""
    _old_trail_run(tmp_path, "summary")
    capsys.readouterr()
    assert (tmp_path / "path_coverage.ways.txt").read_text() == OLD_TRAIL_WAYS


def test_e5a70c3d(tmp_path):
    """Example: total, a for loop whose body holds an if, then a return,
    called on no orders and on one paid order, its run reported on
    with loops on.
    A run records its loops' passes whatever its own report makes of
    them, so report with loops on makes the for a fork: 0 items, or 1+
    items then the if true or false. The calls cover the first two."""
    _written_src(tmp_path, "loop_orders.py", TOTAL)
    with _measured_written(tmp_path, coverage_dir=tmp_path / "run"):
        loop_orders = _imported(tmp_path, "loop_orders")
        assert [
            loop_orders.total([]),
            loop_orders.total([{"paid": True, "amount": 12}]),
        ] == [0, 12]
    flow = _written_rereport(tmp_path, "reported", loops=True)["flows"][
        "src/loop_orders.py:1:0"
    ]
    none, some, returned = (
        {"at": "3:04", "path": ["0 items"]},
        {"at": "3:04", "path": ["1+ items"]},
        {"at": "6:04"},
    )
    assert (flow["ways"], flow["covered"], flow["gaps"]) == (
        3,
        [
            {"way": [none, returned], "tests": listed_untested(1)},
            {
                "way": [some, {"at": "4:08", "path": [True]}, returned],
                "tests": listed_untested(1),
            },
        ],
        [[some, {"at": "4:08", "path": [False]}, returned]],
    )
