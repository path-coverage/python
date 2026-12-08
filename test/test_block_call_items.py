import pytest

from measured_runs import measured_run
from path_coverage import monitor, rewrite
from sources import source_of

# The generators of a block call's generator expression: one for, a for
# with a filter dropping some items, two fors, and two fors with a filter
# on each.
GENERATORS = {
    "one for": "for o in names",
    "a filter": "for o in names if o != 'b'",
    "two fors": "for o in names for p in names",
    "two filters": "for o in names if o for p in names if p != o",
}

# The lists of names each run is called with, so a filter drops none,
# some or all of the items, and an answer stops it early or never.
NAMES = ([], ["a"], ["b"], ["a", "b"], ["b", "a"], ["", "a"], ["b", "b"])


def _source(block, generators):
    """The source of run, returning block, any or all, of o == 'a' over
    generators."""
    return source_of(
        "def run(names):",
        f"    return {block}(o == 'a' {generators})",
    )


def _each_names(namespace):
    """Calls the run namespace defines with each of NAMES."""
    for names in NAMES:
        namespace["run"](names)


def _counted(instrument, source):
    """{decision: {path: runs}} of source measured by instrument, monitor's
    or rewrite's, its run called with each of NAMES."""
    found = measured_run(instrument, source, _each_names)
    return {
        decision: {path: tally.total for path, tally in paths.items()}
        for decision, paths in found.decision_paths.items()
    }


def test_7d4e9a01():
    """Example: any(o == 'a' for o in names if o != 'b'), called with no
    names, with a, with b, with a and b, with b and a, with '' and a, and
    with b twice.
    A block call is given only the items its filters keep: b is dropped,
    so names of b alone, or b twice, give it no item at all."""
    source = _source("any", GENERATORS["a filter"])
    assert _counted(rewrite.instrument, source)["k.py:2:11"] == {
        ("0 items", None): 3,
        ("1 item", True): 3,
        ("2+ items", True): 1,
    }


@pytest.mark.parametrize("generators", GENERATORS.values(), ids=GENERATORS)
@pytest.mark.parametrize("block", ["any", "all"])
def test_7d4e9a02(block, generators):
    """Example: any and all over one for, a filter, two fors, and two
    filters, called with each of NAMES.
    Rewrite mode counts a block call's items as monitoring mode does: one
    for each item its generator expression gives, after every filter and
    for every for."""
    source = _source(block, generators)
    assert _counted(rewrite.instrument, source) == _counted(
        monitor.instrument, source
    )


# Sources whose block call is also part of something else: the element of
# another block call, or the subject of a match.
HOLDERS = {
    "element": source_of(
        "def run(names):",
        "    return all(any(o == 'a' for o in names) for _ in names)",
    ),
    "subject": source_of(
        "def run(names):",
        "    match any(o == 'a' for o in names):",
        "        case True:",
        "            return 1",
        "    return 0",
    ),
}


def test_7d4e9a04():
    """Example: if any(o == 'a' for o in names), called with each of
    NAMES.
    Rewrite mode steps each way as monitoring mode does: the block call
    ends before the if's test of its answer is decided."""
    source = source_of(
        "def run(names):",
        "    if any(o == 'a' for o in names):",
        "        return 1",
        "    return 0",
    )
    assert (
        measured_run(rewrite.instrument, source, _each_names).ways
        == measured_run(monitor.instrument, source, _each_names).ways
    )


@pytest.mark.parametrize("source", HOLDERS.values(), ids=HOLDERS)
def test_7d4e9a03(source):
    """Example: any(...) as the element of all(...), and as a match's
    subject, called with each of NAMES.
    Rewrite mode counts a block call that is part of something else as
    monitoring mode does: both what it is and what it is part of are
    recorded."""
    assert _counted(rewrite.instrument, source) == _counted(
        monitor.instrument, source
    )
