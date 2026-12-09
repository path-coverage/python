import signal
import pytest

import compiled_owners
import corpus
from path_coverage import within_methods, manifest, method_statements
from listings import SHOP_PATHS, then_taken
from path_coverage.source_file import File
from path_coverage.tally import Tally
from sources import BACKOFFS_LOOP, RESTOCK, SHOP, TOTAL, source_of
from tallies import untested


def test_d3c9a129():
    """Example: total, a for over orders holding an if on paid, loops off;
    test_a called it on a paid and an unpaid order, test_b on one paid
    order.
    A static way witnessed by several calls' ways counts each call's
    tests: the paid way both tests', the unpaid way test_a's alone."""
    file = File.whole("k.py", TOTAL)
    decisions = file.decisions
    paths = {decision: then_taken(0) for decision in decisions}
    paid, unpaid = (("k.py:4:8", (True,)),), (("k.py:4:8", (False,)),)
    both = (
        ("k.py:3:4", ("2+ items",), frozenset({paid, unpaid})),
        ("k.py:6:4",),
    )
    one = (("k.py:3:4", ("1 item",), frozenset({paid})), ("k.py:6:4",))
    test_a, test_b = "test/test_total.py::test_a", "test/test_total.py::test_b"
    ways = {"k.py:1:0": {both: Tally({test_a: 1}), one: Tally({test_b: 1})}}
    files = {"k.py": file}
    flow = within_methods.of(files, paths, (None, ways))["k.py:1:0"]
    assert flow["covered"] == [
        {
            "way": [{"at": "4:08", "path": [True]}, {"at": "6:04"}],
            "tests": Tally({test_a: 1, test_b: 1}),
        },
        {
            "way": [{"at": "4:08", "path": [False]}, {"at": "6:04"}],
            "tests": Tally({test_a: 1}),
        },
    ]


def test_d3c9a12a():
    """Example: class Shop, whose body sets RATE by a conditional and
    holds class Box, whose body sets SIZE by one; TAX, set by one at the
    top of the file.
    A top flow is titled by the code that runs it: RATE's by Shop's body,
    SIZE's by Box's, TAX's by the module's, so file."""
    source = source_of(
        "class Shop:",
        "    RATE = 2 if A else 1",
        "    class Box:",
        "        SIZE = 1 if FAST else 2",
        "    LIMIT = 3",
        "TAX = 1 if B else 0",
    )
    flows = _never_run(source)
    assert {name: flow["name"] for name, flow in flows.items()} == {
        "k.py:2:13": "Shop",
        "k.py:4:17": "Box",
        "k.py:6:8": "file",
    }


def _listed(source, paths, reached):
    """The listed flows of source, as if it were k.py, from paths and
    reached, with no ways taken."""
    files = {"k.py": File.whole("k.py", source)}
    return within_methods.of(files, paths, (reached, {}))


def _never_run_flow(source):
    """The one flow of source, as _never_run lists it: for a top level
    whose ways are counted."""
    [flow] = _never_run(source).values()
    return flow


def _never_run(source):
    """The listed flows of source, as if it were k.py, none of its
    decisions' paths taken."""
    paths = {
        decision: then_taken(0)
        for decision in manifest.decisions(source, "k.py")
    }
    return _listed(source, paths, None)


# save, an if on dry_run whose arm returns, a for loop, an if on not
# dry_run, a return.
SAVE = source_of(
    "def save(records, dry_run, db):",
    "    if dry_run:",
    "        return 0",
    "    for record in records:",
    "        db.append(record)",
    "    if not dry_run:",
    "        db.append('done')",
    "    return len(db)",
)


def _save_listing(**options):
    """(ways, covered, gaps, impossible) of _save_flow, listed with
    options."""
    flow = _save_flow(**options)
    return (flow["ways"], flow["covered"], flow["gaps"], flow["impossible"])


def _save_flow(**options):
    """save's flow, as within_methods.of lists it with options (loops,
    max_paths), after two calls with dry_run false and 2+ records."""
    file = File.whole("k.py", SAVE)
    taken = (
        ("k.py:2:4", (False,)),
        ("k.py:4:4", ("2+ items",), frozenset({()})),
        ("k.py:6:4", (True,)),
        ("k.py:8:4",),
    )
    counted = ({"k.py:1:0": untested(2)}, {"k.py:1:0": {taken: untested(2)}})
    paths = {
        "k.py:2:4": [
            {"path": [True], "tests": untested(0)},
            {"path": [False], "tests": untested(2)},
        ],
        "k.py:6:4": [
            {"path": [True], "tests": untested(2)},
            {"path": [False], "tests": untested(0)},
        ],
    }
    files = {"k.py": file}
    return within_methods.of(files, paths, counted, **options)["k.py:1:0"]


def test_d3c9a101():
    """Example: SHOP, RATE's then taken, SIZE's never, ship's and once.
    Each flow is listed as its page draws it: its name, its first and
    last lines, and the ways one call can go through it. It also gives how
    many times it was called, never here, none for a top flow, and a row
    per statement.
    A row has its line:col, its top, its paths, how many were taken,
    and its decision.
    A top flow is named for its first decision, its name the class holding
    it, or file when none does."""
    assert _listed(SHOP, SHOP_PATHS, {}) == {
        "k.py:2:0": {
            "name": "ship",
            "first": 2,
            "last": 3,
            "ways": 3,
            "calls": untested(0),
            "rows": [
                {
                    "at": "3:21",
                    "top": "and",
                    "paths": 3,
                    "taken": 1,
                    "decision": "k.py:3:21",
                }
            ],
            "taken": [],
            "passes": {},
            "covered": [],
            "gaps": [
                [{"at": "3:21", "path": [True, True]}],
                [{"at": "3:21", "path": [True, False]}],
                [{"at": "3:21", "path": [False, None]}],
            ],
            "impossible": [],
            "impossible_taken": [],
        },
        "k.py:1:9": {
            "name": "file",
            "first": 1,
            "last": 1,
            "ways": 2,
            "calls": None,
            "rows": [
                {
                    "at": "1:09",
                    "top": "ternary",
                    "paths": 2,
                    "taken": 1,
                    "decision": "k.py:1:9",
                }
            ],
        },
        "k.py:5:13": {
            "name": "Shop",
            "first": 5,
            "last": 5,
            "ways": 2,
            "calls": None,
            "rows": [
                {
                    "at": "5:13",
                    "top": "ternary",
                    "paths": 2,
                    "taken": 0,
                    "decision": "k.py:5:13",
                }
            ],
        },
    }


def test_d3c9a103():
    """Example: SHOP's tree.
    How each flow's rows nest is listed for ship's flow and for each top
    flow, RATE's and Shop's, each by its line:col, a top flow's its first
    decision's; each row here at the top, inside no other decision."""
    top = {"parent": None, "in": None, "on": None, "leaf": None, "gives": None}
    file = File.whole("k.py", SHOP)
    tree = within_methods.tree({"k.py": file})
    assert tree == {
        "k.py": {
            "2:0": {"3:21": top},
            "1:9": {"1:9": top},
            "5:13": {"5:13": top},
        }
    }


def test_d3c9a102():
    """Example: ship, a write then a return, the return reached.
    The write is no row. The return is a row that has no decision, and its
    taken is 1 when reached. Without reached, its taken is None, not
    known."""
    source = source_of(
        "def ship(order):",
        "    box = order.pack()",
        "    return box",
    )
    rows = [
        [
            row["taken"]
            for row in _listed(source, {}, reached)["k.py:1:0"]["rows"]
        ]
        for reached in ({"k.py:3:4": untested(1)}, None)
    ]
    assert rows == [[1], [None]]
    assert [
        row["decision"] for row in _listed(source, {}, {})["k.py:1:0"]["rows"]
    ] == [None]


def test_d3c9a104():
    """Example: save, an if on dry_run whose arm returns, a for loop, an
    if on not dry_run, a return; called twice, dry_run false, 2+ records.
    A function flow lists the possible paths of its machine that some call
    witnessed, covered, each with how many calls did. It lists its gaps,
    those that no call witnessed, and its impossible paths, each giving the
    stable dry_run both outcomes, neither with a count. The for is a fork,
    0 or 1+ items; the calls' 2+ passes witness its 1+ items path. Its ways
    are its possible paths."""
    on = {"at": "2:04", "path": [False]}
    none, some = (
        {"at": "4:04", "path": ["0 items"]},
        {"at": "4:04", "path": ["1+ items"]},
    )
    assert _save_listing(loops=True) == (
        3,
        [
            {
                "way": [
                    on,
                    some,
                    {"at": "6:04", "path": [True]},
                    {"at": "8:04"},
                ],
                "tests": untested(2),
            }
        ],
        [
            [{"at": "2:04", "path": [True]}, {"at": "3:08"}],
            [on, none, {"at": "6:04", "path": [True]}, {"at": "8:04"}],
        ],
        [
            [on, loop, {"at": "6:04", "path": [False]}, {"at": "8:04"}]
            for loop in (none, some)
        ],
    )


def test_d3c9a105():
    """Example: half, an if whose condition is an or, then a return;
    called once, with a child.
    A call steps the or, decided first, before the if holding it, though
    the flow's tree lists the if first. The machine steps in that order
    too, so a taken way matches its possible path, and each gap lists its
    steps as a call would take them."""
    source = source_of(
        "def half(age, price):",
        "    if age < 16 or age >= 65:",
        "        price //= 2",
        "    return price",
    )
    file = File.whole("k.py", source)
    taken = (("k.py:2:16", (True, None)), ("k.py:2:4", (True,)), ("k.py:4:4",))
    counted = ({"k.py:1:0": untested(1)}, {"k.py:1:0": {taken: untested(1)}})
    paths = {
        "k.py:2:4": [
            {"path": [True], "tests": untested(1)},
            {"path": [False], "tests": untested(0)},
        ],
        "k.py:2:16": [
            {"path": [True, None], "tests": untested(1)},
            {"path": [False, True], "tests": untested(0)},
            {"path": [False, False], "tests": untested(0)},
        ],
    }
    files = {"k.py": file}
    flow = within_methods.of(files, paths, counted)["k.py:1:0"]
    assert flow["gaps"] == [
        [
            {"at": "2:16", "path": [False, True]},
            {"at": "2:04", "path": [True]},
            {"at": "4:04"},
        ],
        [
            {"at": "2:16", "path": [False, False]},
            {"at": "2:04", "path": [False]},
            {"at": "4:04"},
        ],
    ]


# A small function beside one with 2**40 ways: forty ternaries in a row.
HUGE = source_of(
    "def ok(a):",
    "    return 1 if a else 0",
    "def huge(c):",
    *(f"    v{i} = 1 if c[{i}] else 0" for i in range(40)),
)


def test_d3c9a110():
    """A file holding a function with 2**40 ways is listed within 5 seconds,
    that function's flow counting its ways."""
    # A listing still running at the alarm is interrupted, not left to hang.
    previous = signal.signal(signal.SIGALRM, signal.default_int_handler)
    signal.alarm(5)
    try:
        never = {
            decision: then_taken(0)
            for decision in manifest.decisions(HUGE, "k.py")
        }
        flows = _listed(HUGE, never, {})
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
    assert flows["k.py:3:0"]["ways"] == 2**40


def test_d3c9a120():
    """Example: retry, a for loop over BACKOFFS whose line says
    # path: impossible 0 items, called once with BACKOFFS empty.
    The call takes the 0 items way the comment declared impossible, so
    the flow lists that way as an impossible way taken."""
    source = (
        source_of(
            "BACKOFFS = ()",
            "def retry(call):",
        )
        + BACKOFFS_LOOP
    )
    file = File.whole("k.py", source)
    taken = (("k.py:3:4", ("0 items",)), ("k.py:5:4",))
    counted = ({"k.py:2:0": untested(1)}, {"k.py:2:0": {taken: untested(1)}})
    files = {"k.py": file}
    flow = within_methods.of(files, {}, counted, loops=True)["k.py:2:0"]
    assert flow["impossible_taken"] == [
        [{"at": "3:04", "path": ["0 items"]}, {"at": "5:04"}]
    ]


def test_d3c9a121():
    """Example: save, an if on dry_run whose arm returns, a for loop, an
    if on not dry_run, a return; called twice, dry_run false, 2+ records,
    listed with loops as they are by default, off.
    With loops off the for is no fork: no way, covered, gap or impossible,
    steps at it, and the flow has one way fewer than with it a fork."""
    on = {"at": "2:04", "path": [False]}
    assert _save_listing() == (
        2,
        [
            {
                "way": [on, {"at": "6:04", "path": [True]}, {"at": "8:04"}],
                "tests": untested(2),
            }
        ],
        [[{"at": "2:04", "path": [True]}, {"at": "3:08"}]],
        [[on, {"at": "6:04", "path": [False]}, {"at": "8:04"}]],
    )


def test_d3c9a122():
    """Example: save, an if on dry_run whose arm returns, a for loop, an
    if on not dry_run, a return; called twice, listed with max_paths 1.
    A function with more paths than max_paths is not checked: its flow
    lists no covered and no gaps, so the worklist names it as too many
    to check."""
    flow = _save_flow(max_paths=1)
    assert ("covered" in flow, "gaps" in flow) == (False, False)


def test_d3c9a123():
    """Example: restock, a for loop whose body breaks on a sold-out item,
    else reorders a low one, then a return; never called, listed with
    max_paths 3.
    Whether a function has more paths than max_paths is told by counting
    the very paths it lists: a break ends its pass, so restock has 3, not
    over 3, and its flow lists them, each a gap."""
    file = File.whole("k.py", RESTOCK)
    files = {"k.py": file}
    counted = ({}, {})
    never = [
        {"path": [True], "tests": untested(0)},
        {"path": [False], "tests": untested(0)},
    ]
    paths = {"k.py:3:8": never, "k.py:5:8": never}
    flow = within_methods.of(files, paths, counted, max_paths=3)["k.py:1:0"]
    assert (flow["ways"], len(flow["gaps"])) == (3, 3)


def test_d3c9a124():
    """Example: READY, outside every function, an any over ORDERS whose
    generator's element is an and; never run.
    A top flow's ways are counted as a function's are: the and runs in
    the generator's frame, so adds no way; READY's ways are its any's 5,
    0 items, 1 or 2+ giving true or false."""
    flow = _never_run_flow(
        source_of("READY = any(o.paid and o.packed for o in ORDERS)")
    )
    assert flow["ways"] == 5


def test_d3c9a125():
    """Example: PAID, outside every function, a list comprehension over
    ORDERS whose filter is an and; never run.
    A filter whose test is a decision decides on it: the filter keeps the
    item on the and's 1 path giving true, drops it on its 2 giving false,
    so PAID's ways are 3."""
    flow = _never_run_flow(
        source_of("PAID = [o for o in ORDERS if o.paid and o.sent]")
    )
    assert flow["ways"] == 3


def test_d3c9a127():
    """Example: RATE, outside every function, a conditional expression
    whose predicate is a list comprehension over YS filtered on y; never
    run.
    A top flow counts no loop as a fork: the filter's 2 ways times the
    conditional expression's 2, so RATE's ways are 4."""
    flow = _never_run_flow(source_of("RATE = 1 if [y for y in YS if y] else 2"))
    assert flow["ways"] == 4


def test_d3c9a128():
    """Example: PAID, outside every function, a list comprehension over
    ORDERS filtered on o.paid; never run.
    A filter decides on its test, keeping the item or dropping it, so
    PAID's ways are 2."""
    flow = _never_run_flow(source_of("PAID = [o for o in ORDERS if o.paid]"))
    assert flow["ways"] == 2


def test_d3c9a12b():
    """Example: an if outside every function whose test is PAID or FREE,
    setting FEE in each arm; never run.
    A top flow's if statement decides on its test, as a function's does:
    the or's 2 paths giving true and its 1 giving false, so its ways are
    3."""
    flow = _never_run_flow(
        source_of(
            "if PAID or FREE:",
            "    FEE = 0",
            "else:",
            "    FEE = 5",
        )
    )
    assert flow["ways"] == 3


def test_d3c9a12c():
    """Example: FEE, outside every function, a conditional expression on
    VIP that starts on line 1, its if on line 2; never run.
    A top flow spans its decisions' lines, from the first, though its
    first decision is named where its if is, on line 2: so it is titled
    from line 1 to line 2."""
    flow = _never_run_flow(
        source_of(
            "FEE = (5",
            "       if VIP else 10)",
        )
    )
    assert (flow["first"], flow["last"]) == (1, 2)


def test_d3c9a12d():
    """Example: FEE, outside every function, an and on VIP and PAID split
    over two lines; never run.
    A top flow holds the statement its decisions are in, whatever lines
    the decisions cross: one flow, from line 1 to line 2."""
    flow = _never_run_flow(
        source_of(
            "FEE = (VIP",
            "       and PAID)",
        )
    )
    assert (flow["first"], flow["last"], len(flow["rows"])) == (1, 2, 1)


def test_d3c9a12e():
    """Example: Shop, a class whose base is a conditional expression on
    FAST, on its class line; never run.
    A top flow is titled by the code that runs its decisions: the module
    evaluates a class's bases, so the flow is the file's, not Shop's,
    though the base is on Shop's line."""
    flow = _never_run_flow(
        source_of(
            "class Shop(Base if FAST else Other):",
            "    pass",
        )
    )
    assert flow["name"] == "file"


TOP_FORMS = {
    "a def's default": (
        ["def ship(fast=1 if A else 2):", "    return fast"],
        {"k.py:1:16": ("file", 1, 1, 1)},
    ),
    "a method's default": (
        [
            "class Shop:",
            "    def price(self, rate=1 if A else 2):",
            "        return rate",
        ],
        {"k.py:2:27": ("Shop", 2, 2, 1)},
    ),
    "a decorator": (
        [
            "class Shop:",
            "    @cache(1 if A else 2)",
            "    def price(self):",
            "        return 1",
        ],
        {"k.py:2:13": ("Shop", 2, 2, 1)},
    ),
    "a nested class's base": (
        ["class Shop:", "    class Box(Big if A else Small):", "        pass"],
        {"k.py:2:18": ("Shop", 2, 2, 1)},
    ),
    "two statements on one line": (
        ["A = 1 if X else 2; B = 3 if Y else 4"],
        {"k.py:1:6": ("file", 1, 1, 1), "k.py:1:25": ("file", 1, 1, 1)},
    ),
    "a split or": (
        ["FEE = (VIP", "       or PAID)"],
        {"k.py:2:7": ("file", 1, 2, 1)},
    ),
    "two decisions in one statement": (
        ["FEE = 1 if A and B else 2"],
        {"k.py:1:8": ("file", 1, 1, 2)},
    ),
    "a nested def's default": (
        [
            "def outer():",
            "    def inner(rate=1 if A else 2):",
            "        return rate",
            "    return inner",
        ],
        {},
    ),
}


@pytest.mark.parametrize(
    ("lines", "expected"), TOP_FORMS.values(), ids=TOP_FORMS.keys()
)
def test_d3c9a130(lines, expected):
    """Example: each form a decision outside every function takes.
    Each statement outside every function holding decisions is one top
    flow, named by its first decision. It is titled by the code that runs
    it, over its decisions' lines. A decision a function runs, eg its
    nested def's default, is in no top flow."""
    source = source_of(*lines)
    paths = {
        decision: then_taken(0)
        for decision in manifest.decisions(source, "k.py")
    }
    flows = within_methods.top_flows(File.whole("k.py", source), paths)
    assert {
        name: (flow["name"], flow["first"], flow["last"], len(flow["rows"]))
        for name, flow in flows.items()
    } == expected


OWNED_SOURCES = {
    **{name: source_of(*lines) for name, (lines, _) in TOP_FORMS.items()},
    "a lambda in a default": source_of(
        "def ship(rule=lambda x: 1 if x else 2):",
        "    return rule",
    ),
    "a class in a def": source_of(
        "def make():",
        "    class Box:",
        "        SIZE = 1 if A else 2",
        "    return Box",
    ),
    "a comprehension in a decorator": source_of(
        "@cache([n for n in ALL if n])",
        "def ship():",
        "    return 1",
    ),
    "a loop body compiled away": source_of(
        "def ship():",
        "    while False:",
        "        size = 1 if A else 2",
        "    return 1",
    ),
    "a loop body compiled away in the second of two defs": source_of(
        "def weigh():",
        "    return 2",
        "@cached",
        "def ship():",
        "    def pack():",
        "        while False:",
        "            size = 1 if A else 2",
        "    return pack",
    ),
    "a top-level loop body compiled away": source_of(
        "while False:",
        "    SIZE = 1 if A else 2",
    ),
    "a def in an if's body": source_of(
        "def ship():",
        "    if FAST:",
        "        def pack():",
        "            return 1",
        "    return 0",
    ),
    "two defs in an if's body": source_of(
        "def ship():",
        "    if FAST:",
        "        def pack():",
        "            return 1",
        "        def weigh():",
        "            return 2",
        "    return 0",
    ),
    "defs in a match's cases": source_of(
        "def ship(order):",
        "    match order:",
        "        case [item]:",
        "            def pack():",
        "                return item",
        "        case _:",
        "            def weigh():",
        "                return 2",
        "    return 0",
    ),
    "an annotated def": source_of(
        "def ship(size: int) -> int:",
        "    return 1 if size else 2",
    ),
    "a def first, then a module annotation": source_of(
        "def ship():",
        "    return 1 if FAST else 2",
        "RATE: int = 2",
    ),
    "a def named __annotate__": source_of(
        "def __annotate__(format, /):",
        "    if format == 1:",
        "        return {}",
        "    return None",
    ),
    "two lambdas on one line": source_of(
        "RULES = (lambda x: 1 if x else 2, lambda y: 3 if y else 4)",
    ),
    "a decorated generic def": source_of(
        "@cached",
        "def ship[T](items: list[T]) -> T:",
        "    return items[0] if items else None",
    ),
    "an async def": source_of(
        "async def ship(orders):",
        "    return [o async for o in orders if o.paid]",
    ),
    "a filter on is None": source_of(
        "def unpaid(orders):",
        "    return [o for o in orders if o.paid is None]",
    ),
    **{
        path.name: path.read_text()
        for path in corpus.files("src/path_coverage/*.py")
    },
}


@pytest.mark.parametrize(
    "source", OWNED_SOURCES.values(), ids=OWNED_SOURCES.keys()
)
def test_d3c9a131(source):
    """Example: each top-level form, and each module of path_coverage.
    Each decision is a row of exactly one flow: that of the code Python
    compiles it into, as compiled_owners finds it. A def's own code gives
    its function's flow; the module's gives a top flow."""
    file = File.whole("k.py", source)
    paths = {decision: then_taken(0) for decision in file.decisions}
    flows = within_methods.of({"k.py": file}, paths, (None, {}))
    defs = {
        name: compiled_owners.def_key(node)
        for name, (node, _) in method_statements.collected(file).items()
    }
    rows = [
        (row["decision"], defs.get(name, compiled_owners.MODULE))
        for name, flow in flows.items()
        for row in flow["rows"]
        if row["decision"]
    ]
    nodes = {decision: file.nodes[decision] for decision in file.decisions}
    owners = compiled_owners.owners(source, nodes)
    assert sorted(rows) == sorted(owners.items())


def test_d3c9a126():
    """Example: FEE, outside every function, a conditional expression on
    PAID or FREE whose then is a conditional expression on VIP; never run.
    A top flow's decisions inside another are decided by it, not after
    it: the or's 2 true paths each take the inner one's 2, its false path
    the else, so FEE's ways are 5, not 3 times 2 times 2."""
    flow = _never_run_flow(
        source_of("FEE = (5 if VIP else 10) if PAID or FREE else 0")
    )
    assert (flow["ways"], len(flow["rows"])) == (5, 3)
