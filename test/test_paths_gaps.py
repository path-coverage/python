from path_coverage.paths_gaps import lines


def _return_row(at):
    """The row of a return at at, a statement on its one path, taken."""
    return {"at": at, "top": "return", "paths": 1, "taken": 1, "decision": None}


def _flow(name, rows, gaps, **more):
    """A function flow named name, of rows, its untested ways gaps, with no
    way taken, and none taken that was declared impossible, unless more
    says otherwise."""
    return {
        "name": name,
        "rows": rows,
        "taken": [],
        "gaps": gaps,
        "impossible_taken": [],
        **more,
    }


FLOW = "source/fee.py:5:0"
ROWS = [
    {
        "at": "8:04",
        "top": "if",
        "paths": 2,
        "taken": 2,
        "decision": "source/fee.py:8:4",
    },
    {
        "at": "8:19",
        "top": "and",
        "paths": 3,
        "taken": 2,
        "decision": "source/fee.py:8:19",
    },
    {
        "at": "10:04",
        "top": "if",
        "paths": 2,
        "taken": 2,
        "decision": "source/fee.py:10:4",
    },
    _return_row("12:04"),
]
TEXTS = {
    "source/fee.py:8:4": ["user.member and order.paid"],
    "source/fee.py:8:19": ["user.member", "order.paid"],
    "source/fee.py:10:4": ["order.big"],
}
PARENTS = {"source/fee.py:8:19": "source/fee.py:8:4"}
# fee's way with user.member false, so order.paid never tested, then
# order.big true.
NOT_MEMBER_BIG = [
    {"at": "8:19", "path": [False, None]},
    {"at": "8:04", "path": [False]},
    {"at": "10:04", "path": [True]},
    {"at": "12:04"},
]


def test_a3c95e12():
    """Example: a file's top flow, then fee with one untested path, then
    ship, its 40 paths more than --max-paths allows, then bill, its rows
    and its one untested path as fee's.
    A top flow, run by no call, adds no lines and the flows after it still
    do; each function's lines follow those of the one before."""
    flows = {
        "source/fee.py:0:0": {"name": "fee.py", "rows": []},
        FLOW: _flow("fee", ROWS, [NOT_MEMBER_BIG]),
        "source/fee.py:20:0": {
            "name": "ship",
            "rows": [],
            "taken": [],
            "ways": 40,
        },
        "source/fee.py:30:0": _flow("bill", ROWS, [NOT_MEMBER_BIG]),
    }
    assert lines(flows, TEXTS, PARENTS) == [
        "source/fee.py:5 fee() has 1 untested path.",
        "Add tests that take each of these paths:",
        "  1. line 8 `user.member` false, then line 10 `order.big` true",
        "source/fee.py:20 ship() has 40 paths, more than --max-paths allows.",
        "Split it into smaller functions.",
        "source/fee.py:30 bill() has 1 untested path.",
        "Add tests that take each of these paths:",
        "  1. line 8 `user.member` false, then line 10 `order.big` true",
    ]


def test_a3c95e01():
    """Example: fee, which has an if on an and, then an if on order.big; its
    flow has 4 of its 6 paths untested.
    One heading for the function, then each untested path as a numbered
    line of its choices, in order, each leaf by its text. An if whose
    test is an and repeats the and's choice, so only the and is named;
    a step with no choice, eg a return, is left out."""
    gaps = [
        [
            {"at": "8:19", "path": [True, True]},
            {"at": "8:04", "path": [True]},
            {"at": "10:04", "path": [False]},
            {"at": "12:04"},
        ],
        [
            {"at": "8:19", "path": [True, False]},
            {"at": "8:04", "path": [False]},
            {"at": "10:04", "path": [True]},
            {"at": "12:04"},
        ],
        [
            {"at": "8:19", "path": [True, False]},
            {"at": "8:04", "path": [False]},
            {"at": "10:04", "path": [False]},
            {"at": "12:04"},
        ],
        NOT_MEMBER_BIG,
    ]
    flows = {FLOW: _flow("fee", ROWS, gaps)}
    assert lines(flows, TEXTS, PARENTS) == [
        "source/fee.py:5 fee() has 4 untested paths.",
        "Add tests that take each of these paths:",
        "  1. line 8 `user.member` true, `order.paid` true,"
        " then line 10 `order.big` false",
        "  2. line 8 `user.member` true, `order.paid` false,"
        " then line 10 `order.big` true",
        "  3. line 8 `user.member` true, `order.paid` false,"
        " then line 10 `order.big` false",
        "  4. line 8 `user.member` false, then line 10 `order.big` true",
    ]


def test_a3c95e02():
    """Example: fee with every path tested, beside a flow with one gap.
    A function with no untested path gets no lines at all; one with a
    single untested path says path, not paths."""
    flows = {
        FLOW: _flow("fee", ROWS, []),
        "source/fee_copy.py:5:0": _flow("fee", ROWS, [NOT_MEMBER_BIG]),
    }
    assert lines(flows, TEXTS, PARENTS) == [
        "source/fee_copy.py:5 fee() has 1 untested path.",
        "Add tests that take each of these paths:",
        "  1. line 8 `user.member` false, then line 10 `order.big` true",
    ]


def test_a3c95e03():
    """Example: left_in, a list comprehension whose loop ran no items.
    A loop has no row, so its step is named by its line, and how many
    items it ran."""
    gap = [{"at": "6:04"}, {"at": "6:14", "path": ["0 items"]}]
    flows = {
        "src/nested.py:4:0": _flow("left_in", [_return_row("6:04")], [gap])
    }
    assert lines(flows, {}, {}) == [
        "src/nested.py:4 left_in() has 1 untested path.",
        "Add tests that take each of these paths:",
        "  1. line 6 loop: 0 items",
    ]


def test_a3c95e10():
    """Example: retry, every possible path tested, whose for loop's line
    declares # path: impossible 0 items, yet a call gave it no items.
    One heading for the function, then each impossible path that a call took,
    numbered, as the choices it made: the comment is wrong."""
    took = [{"at": "3:04", "path": ["0 items"]}, {"at": "5:04"}]
    flows = {
        "src/retry.py:2:0": _flow(
            "retry", [_return_row("5:04")], [], impossible_taken=[took]
        )
    }
    assert lines(flows, {}, {}) == [
        "src/retry.py:2 retry() took 1 path declared impossible.",
        "Remove the # path: impossible comment that declares it:",
        "  1. line 3 loop: 0 items",
    ]


def test_a3c95e11():
    """Example: price, a function with 6912 paths, more than max paths, so
    its flow has taken ways but no gaps, beside a top flow.
    A function with more paths than --max-paths allows fails: it is
    named, with how many it has, and what to do, never left out as if
    every path were tested. A top flow, which no call runs, still gets
    no lines."""
    price = {"name": "price", "rows": ROWS, "ways": 6912, "taken": []}
    top = {"name": "<module>", "rows": ROWS, "ways": 6}
    flows = {"source/price.py:5:0": price, "source/price.py:1:0": top}
    assert lines(flows, TEXTS, PARENTS) == [
        "source/price.py:5 price() has 6912 paths,"
        " more than --max-paths allows.",
        "Split it into smaller functions.",
    ]
