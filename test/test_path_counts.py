import json
import sys

import pytest

from path_coverage import path_counts

ACCESS = '''\
def access_level(user, org):
    """The level user has in org."""
    if user.is_admin:
        level = "admin"
    else:
        level = "member"
    if org.is_public:
        level += "-public"
    return level


def org_slug(org):
    """The slug of org."""
    return org.name.lower()
'''


# The table of ACCESS's counts, 4 and 1, up to the bucket of 2.
ACCESS_ROWS_UP_TO_2 = [
    "paths  functions      %",
    "    1          1   50.0  " + "#" * 60,
    "    2          0    0.0",
]


def _tree(root, files):
    """root holding files, {relative path: text}, each in its folders."""
    for relative, text in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


def test_765bd410(tmp_path, capsys):
    """Example: src/access.py, one function of two ifs in a row and one of
    no decision, counted with --json.
    Each function is listed with its file, its def's line, its name and
    its paths, 2 x 2 for the two ifs and 1 for no decision, no test run."""
    root = _tree(tmp_path, {"src/access.py": ACCESS})
    assert path_counts.main(["--json", str(root), "src"]) == 0
    assert json.loads(capsys.readouterr().out) == [
        {
            "file": "src/access.py",
            "line": 1,
            "function": "access_level",
            "paths": 4,
        },
        {
            "file": "src/access.py",
            "line": 12,
            "function": "org_slug",
            "paths": 1,
        },
    ]


def test_765bd420(tmp_path, capsys):
    """Example: src/access.py, functions of 4 paths and of 1, counted with
    no option.
    A table buckets the counts by powers of 2 up to the largest, each
    bucket its share and a bar; an empty bucket is a row too, so the rows
    of two runs line up."""
    root = _tree(tmp_path, {"src/access.py": ACCESS})
    assert path_counts.main([str(root), "src"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        *ACCESS_ROWS_UP_TO_2,
        "  3-4          1   50.0  " + "#" * 60,
    ]


def test_765bd430(tmp_path, capsys):
    """Example: src/access.py, functions of 4 paths and of 1, counted with
    --max-paths 2.
    The table ends with how many functions have more paths than max-paths
    allows, and their share."""
    root = _tree(tmp_path, {"src/access.py": ACCESS})
    assert path_counts.main(["--max-paths", "2", str(root), "src"]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == (
        "functions: 2  over 2: 1 (50.0%)"
    )


def test_765bd440(tmp_path, capsys):
    """Example: src/access.py, functions of 4 paths and of 1, counted with
    --buckets 1,2.
    Each bucket runs from just above the edge before it up to its own, and
    a last bucket holds the counts above the last edge."""
    root = _tree(tmp_path, {"src/access.py": ACCESS})
    assert path_counts.main(["--buckets", "1,2", str(root), "src"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        *ACCESS_ROWS_UP_TO_2,
        "   >2          1   50.0  " + "#" * 60,
    ]


def test_765bd450(tmp_path, capsys):
    """Example: src/access.py and src/scripts/run.py, counted with --omit
    src/scripts/**.
    A file an omit glob matches, as a run's skip globs match, is not
    counted."""
    root = _tree(
        tmp_path,
        {
            "src/access.py": ACCESS,
            "src/scripts/run.py": "def run():\n    pass\n",
        },
    )
    argv = ["--json", "--omit", "src/scripts/**", str(root), "src"]
    assert path_counts.main(argv) == 0
    assert [entry["file"] for entry in json.loads(capsys.readouterr().out)] == [
        "src/access.py",
        "src/access.py",
    ]


def test_765bd460(tmp_path, capsys):
    """Example: src/access.py and src/billing.py, counted naming the file
    src/access.py alone.
    A path naming a file counts that file, and only it."""
    root = _tree(
        tmp_path,
        {"src/access.py": ACCESS, "src/billing.py": "def bill():\n    pass\n"},
    )
    assert path_counts.main(["--json", str(root), "src/access.py"]) == 0
    found = json.loads(capsys.readouterr().out)
    assert [entry["function"] for entry in found] == [
        "access_level",
        "org_slug",
    ]


def test_765bd470():
    """Example: 121 functions of 1 path and one of 2.
    The table shows a lone function far out in the tail: a bucket holding
    any function has a bar of at least one #."""
    assert path_counts.table([1] * 121 + [2], [(1, 1), (2, 2)]) == [
        "paths  functions      %",
        "    1        121   99.2  " + "#" * 60,
        "    2          1    0.8  #",
    ]


def test_765bd480(monkeypatch, capsys):
    """Example: path_coverage_counts -h, its entry point run in this process.
    -h prints its usage, ending with an example, and exits 0."""
    monkeypatch.setattr(sys, "argv", ["path_coverage_counts", "-h"])
    with pytest.raises(SystemExit) as exited:
        path_counts.command()
    assert exited.value.code == 0
    out = capsys.readouterr().out
    assert out.startswith("usage: path_coverage_counts [-h] [--json]")
    assert out.endswith(
        "Example:\n"
        "  path_coverage_counts --max-paths 16 --omit 'src/scripts/**' . src\n"
    )
