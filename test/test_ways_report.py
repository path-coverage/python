import pytest

from path_coverage import ways_report
from path_coverage.tally import Tally


@pytest.mark.parametrize(
    ("name", "label"),
    [("k.py:4:8", "4:08"), ("k.py:12:16", "12:16"), ("src/a:b.py:3:4", "3:04")],
)
def test_4e7a1b01(name, label):
    """Example: rows named k.py:4:8, k.py:12:16 and src/a:b.py:3:4.
    A row's line:column is read from the end of its name, its column two
    digits, so a colon in its path is no part of it."""
    assert ways_report.at(name) == label


def test_4e7a1b02():
    """Example: the ways listed for ship's entry, src/a:b.py:1:0, its path
    holding a colon: one way, its if at 2:04 true, then its return at
    4:08, taken once by test_ship.
    Each step is named in the file of the unit listing it, read from the
    front of the unit's name, colon and all."""
    listed = {"src/a:b.py:1:0": [{"way": [{"at": "2:04", "path": [True]}, {"at": "4:08"}], "tests": {"t1": 1}}]}
    assert ways_report.unlisted(listed, {"t1": "test/test_ship.py::test_ship"}) == {
        "src/a:b.py:1:0": {
            (("src/a:b.py:2:4", (True,)), ("src/a:b.py:4:8",)): Tally({"test/test_ship.py::test_ship": 1}),
        },
    }
