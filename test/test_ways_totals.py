from path_coverage.ways_totals import failed, lines, over
from tallies import untested

WAY = [{"at": "4:08", "path": [True]}, {"at": "6:04"}]
# price, more paths than max_paths 8 allows, so listing no way, and a top
# flow, which no call runs.
PRICE = {"name": "price", "ways": 27, "taken": []}
TOP = {"name": "<module>", "ways": 2}


def _flow(name, ways, covered, gaps, impossible=()):
    """The flow of the function name, of ways ways, WAY covered covered
    times, gaps the ways no test took, and impossible the ways taken that
    were declared impossible."""
    return {
        "name": name,
        "ways": ways,
        "taken": [],
        "covered": [{"way": WAY, "tests": untested(1)}] * covered,
        "gaps": gaps,
        "impossible_taken": list(impossible),
    }


def _beside_price(total):
    """A report made with max_paths 8 of total, in src/a.py, beside PRICE
    and TOP in src/b.py."""
    return {
        "max_paths": 8,
        "flows": {
            "src/a.py:1:0": total,
            "src/b.py:3:0": PRICE,
            "src/b.py:1:0": TOP,
        },
    }


def test_b81f4a01():
    """Example: a report of total, 3 ways, 2 covered, and price, more
    paths than max_paths 8 allows, beside a top flow, reported with
    max_paths 8.
    The totals are read from the report's JSON alone: the ways covered
    out of every listed function's ways, then how many functions have
    more paths than max_paths, naming its value. A top flow, which no
    call runs, counts in neither."""
    report = _beside_price(_flow("total", 3, 2, [WAY]))
    assert lines(report) == [
        "Paths: 2 / 3 (66.67%)",
        "Functions over --max-paths=8: 1",
    ]


def test_b81f4a02():
    """Example: reports with no function over max_paths 8: total, 3 ways,
    2 covered, its other way a gap; total with all 3 covered; no function
    at all; two functions, all covered; and two, one with a gap.
    A report with a path no test took fails, as one with a function over
    max_paths does; one with every path taken does not, nor one with no
    function."""
    gapped = _flow("total", 3, 2, [WAY])
    tested = _flow("total", 3, 3, [])
    listings = [[gapped], [tested], [], [tested, tested], [tested, gapped]]
    reports = [
        {
            "max_paths": 8,
            "flows": {
                f"src/a.py:{line}:0": flow for line, flow in enumerate(flows, 1)
            },
        }
        for flows in listings
    ]
    assert [failed(report) for report in reports] == [
        True,
        False,
        False,
        False,
        True,
    ]


def test_b81f4a03():
    """Example: a report of retry with every possible path taken, but with a
    call taking a path that its # path: impossible comment declared impossible.
    A report fails when a call took a path declared impossible: the
    declaration is wrong, and the worklist says to remove it."""
    retry = _flow("retry", 1, 1, [], impossible=[WAY])
    assert (
        failed({"max_paths": 8, "flows": {"src/retry.py:2:0": retry}}) is True
    )


def test_b81f4a04():
    """Example: a report of total, 3 ways, all covered, and price, more
    paths than max_paths 8 allows, beside a top flow, reported with
    max_paths 8.
    The functions over max_paths are price alone, by where it is: total
    lists its ways, and a top flow, which no call runs, is no function."""
    report = _beside_price(_flow("total", 3, 3, []))
    assert over(report) == {"src/b.py:3:0": PRICE}
