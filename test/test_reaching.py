import pytest

from path_coverage.reaching import reached_by
from saved_report import KERNEL, MANIFEST, MONITOR, PATH, REPORT, SOURCE


def test_4b7e2a01():
    """A line of a simple statement gets the tests that reached it."""
    assert reached_by(REPORT, PATH, SOURCE, [3]) == {MANIFEST, MONITOR}


def test_4b7e2a02():
    """A statement's continuation line gets the tests that reached the
    statement, which is keyed only at its first line."""
    assert reached_by(REPORT, PATH, SOURCE, [6]) == {MANIFEST, MONITOR}


def test_4b7e2a03():
    """A line holding an if and its arm gets the if's tests, which hold
    those of its arm: the arm's own tests alone could miss a mutant of the
    condition."""
    assert reached_by(REPORT, PATH, SOURCE, [4]) == {MANIFEST}


def test_4b7e2a04():
    """A line in a nested def's body gets that body statement's tests, not
    those of the def holding it."""
    assert reached_by(REPORT, PATH, SOURCE, [12]) == {MONITOR}


def test_4b7e2a05():
    """Lines of several statements get every test reaching any of them."""
    assert reached_by(REPORT, PATH, SOURCE, [4, 13]) == {MANIFEST, KERNEL}


def test_4b7e2a06():
    """A def line gets the tests that called the function; what ran outside
    every test, the def's own execution at import, is no test to run."""
    assert reached_by(REPORT, PATH, SOURCE, [9]) == {KERNEL}


def test_4b7e2a07():
    """A docstring has no tally in the report, so its line gets no tests,
    and a mutant there reads as untested rather than killed."""
    assert reached_by(REPORT, PATH, SOURCE, [10]) == set()


def test_4b7e2a08():
    """A line inside no statement is refused, naming the file and line, as
    no mutant can change one and a caller asking for it has lost track."""
    with pytest.raises(
        ValueError, match=r"src/path_coverage/tally.py:7 is in no statement"
    ):
        reached_by(REPORT, PATH, SOURCE, [7])
