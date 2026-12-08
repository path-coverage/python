import json
import shutil
import sys

import pytest

import path_coverage
from path_coverage import source_view
from schema_urls import SOURCE_SCHEMA
from sources import source_of
from test_kernel import (
    NEVER_IMPORTED,
    SINGLE_AND,
    _measured,
    _covering,
    _measured_trails,
    _ordered,
)
from test_runs_report import _saved_run


def _viewed(root, coverage_dir, *options):
    """The source report path_coverage_source writes, given options, of
    the run reported into coverage_dir, its files under root."""
    out = coverage_dir / "source.json"
    run = coverage_dir / "path_coverage.json"
    assert source_view.main([*options, str(root), str(run), str(out)]) == 0
    return json.loads(out.read_text())


def test_3b8f1d06(tmp_path):
    """Example: a run of never_imported covering src/*.py but skipping
    src/*_flows.py.
    The source report shows the files the run covered, as its JSON report
    lists them, so a file the run skipped is not among them."""
    skipped = _covering(
        NEVER_IMPORTED, tmp_path, skip=["src/*_flows.py"], report=[]
    )
    with _measured(path_coverage.start, **skipped):
        pass
    assert list(_viewed(NEVER_IMPORTED, tmp_path)["files"]) == [
        "src/never_imported_policies.py",
        "src/never_imported_rules.py",
    ]


def test_3b8f1d07(tmp_path, capsys):
    """Example: a run of single_and, then its single_and_trails.py edited,
    a comment added, before the source report is written.
    The file read is not the one the run measured, so its decisions may
    not be the run's: path_coverage_source refuses, naming the run and the
    file, and writes no report."""
    with _measured_trails(tmp_path / "run") as trails:
        trails.is_new("T2", {})
    capsys.readouterr()
    edited = tmp_path / "edited"
    shutil.copytree(SINGLE_AND, edited)
    trails_py = edited / "src" / "single_and_trails.py"
    trails_py.write_text(trails_py.read_text() + source_of("# edited"))
    run = tmp_path / "run" / "path_coverage.json"
    out = tmp_path / "source.json"
    with pytest.raises(ValueError) as refused:
        source_view.main([str(edited), str(run), str(out)])
    assert (
        str(refused.value)
        == f"{run} measured other files: src/single_and_trails.py"
    )
    assert not out.exists()


def test_3b8f1d03(tmp_path, capsys):
    """Example: trail_id in trails and trails[trail_id]["new"], called
    with a new trail.
    The source report holds each covered file's lines, all 6 of
    single_and_trails.py's, and its decisions, each flow row's top
    coloured, and each decision's tree folded under it, coloured as code."""
    with _measured_trails(tmp_path) as trails:
        assert trails.is_new("T1", {"T1": {"new": True}}) is True
    capsys.readouterr()
    source = _viewed(SINGLE_AND, tmp_path)
    file = source["files"]["src/single_and_trails.py"]
    assert len(file["lines"]) == 6
    assert list(file["decisions"]) == [
        "src/single_and_trails.py:6:16",
        "src/single_and_trails.py:6:38",
    ]
    assert source["labels"] == {
        "and": {"text": "and", "tokens": [[0, 3, "k"]]},
        "ternary": {"text": "ternary", "tokens": []},
    }
    leaf = file["decisions"]["src/single_and_trails.py:6:38"]["fold"][2][
        "label"
    ]
    assert leaf == {
        "text": 'trails[trail_id]["new"]',
        "tokens": [[17, 22, "s"]],
    }


def test_3b8f1d05(tmp_path):
    """Example: --groups 'flows:src/*_flows.py,policies:src/*_policies.py',
    of a run of never_imported, which imports neither file.
    The source report lists each group's files, the groups given as
    PATH_COVERAGE_GROUPS gives them."""
    with _measured(
        path_coverage.start, **_covering(NEVER_IMPORTED, tmp_path, report=[])
    ):
        pass
    groups = ["--groups", "flows:src/*_flows.py,policies:src/*_policies.py"]
    assert _viewed(NEVER_IMPORTED, tmp_path, *groups)["groups"] == {
        "flows": ["src/never_imported_flows.py"],
        "policies": ["src/never_imported_policies.py"],
    }


def test_3b8f1d04(tmp_path):
    """Example: a run covering src/orders.py::Order.ship of ORDERS.
    The source report shows all 14 of the file's lines, but only the
    decisions the run reports, ship's and carrier's, so total's and
    refund's show as plain code."""
    _ordered(tmp_path, [])
    file = _viewed(tmp_path, tmp_path)["files"]["src/orders.py"]
    assert [len(file["lines"]), sorted(file["decisions"])] == [
        14,
        ["src/orders.py:4:27", "src/orders.py:5:19", "src/orders.py:5:8"],
    ]


def test_3b8f1d01(tmp_path):
    """Example: path_coverage_source ROOT RUN OUT, of a saved run of
    total, a for loop whose body holds an if.
    The run itself writes no source report. The command writes it, from
    the saved run and the source it covers: total's lines, coloured, and
    its if's fold."""
    run = _saved_run(tmp_path)
    assert sorted(path.name for path in run.parent.iterdir()) == [
        "path_coverage.json",
        "path_coverage.ways.txt",
    ]
    out = tmp_path / "source.json"
    assert source_view.main([str(tmp_path), str(run), str(out)]) == 0
    keyword, string = "k", "s"
    assert json.loads(out.read_text()) == {
        "$schema": SOURCE_SCHEMA,
        "schema": 1,
        "ignored": [],
        "groups": {},
        "labels": {
            "if": {"text": "if", "tokens": [[0, 2, keyword]]},
            "return": {"text": "return", "tokens": [[0, 6, keyword]]},
        },
        "files": {
            "src/loop_orders.py": {
                "lines": [
                    {"text": "def total(orders):", "tokens": [[0, 3, keyword]]},
                    {"text": "    amount = 0", "tokens": [[13, 14, "n"]]},
                    {
                        "text": "    for order in orders:",
                        "tokens": [[4, 7, keyword], [14, 16, keyword]],
                    },
                    {
                        "text": "        if order['paid']:",
                        "tokens": [[8, 10, keyword], [17, 23, string]],
                    },
                    {
                        "text": "            amount += order['amount']",
                        "tokens": [[28, 36, string]],
                    },
                    {"text": "    return amount", "tokens": [[4, 10, keyword]]},
                ],
                "decisions": {
                    "src/loop_orders.py:4:8": {
                        "span": [4, 4],
                        "fold": [
                            {
                                "kind": "decision",
                                "branch": "",
                                "label": {
                                    "text": "if",
                                    "tokens": [[0, 2, keyword]],
                                },
                                "at": [4, 8, 5, 37],
                                "else": None,
                            },
                            {
                                "kind": "operand",
                                "branch": "lhs",
                                "label": {
                                    "text": "order['paid']",
                                    "tokens": [[6, 12, string]],
                                },
                                "at": [4, 11, 4, 24],
                                "cells": [["T", None, None], ["F", None, None]],
                            },
                        ],
                    },
                },
            },
        },
    }


@pytest.mark.parametrize("args", [["-h"], ["-h", "src"]])
def test_3b8f1d02(monkeypatch, capsys, args):
    """Example: path_coverage_source -h, and -h src, its entry point run in
    this process.
    -h first prints its usage, with an example, and exits 0, whatever
    follows it."""
    monkeypatch.setattr(sys, "argv", ["path_coverage_source", *args])
    with pytest.raises(SystemExit) as exited:
        source_view.command()
    assert exited.value.code == 0
    assert capsys.readouterr().out == (
        "Usage: path_coverage_source [--groups GROUPS]"
        " SOURCE_ROOT RUN_JSON OUT_JSON\n"
        "\n"
        "Writes OUT_JSON, the source report of the saved run RUN_JSON: each\n"
        "file it covered, its lines coloured, and the fold of each decision\n"
        "it reports, what drawing the code needs. Run it after the run.\n"
        "\n"
        "  SOURCE_ROOT  the directory holding the covered source\n"
        "  RUN_JSON     the run's path_coverage.json\n"
        "  OUT_JSON     the file it writes the source report into\n"
        "\n"
        "Options:\n"
        "  -h               Show this help\n"
        "  --groups GROUPS  comma-separated name:glob entries,"
        " as PATH_COVERAGE_GROUPS\n"
        "                   has them, listing each group's files\n"
        "\n"
        "Example:\n"
        "  path_coverage_source /app report/path_coverage.json"
        " report/source.json\n"
    )
