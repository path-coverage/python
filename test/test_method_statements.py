from pathlib import Path

from path_coverage import method_statements
from path_coverage.source_file import File
from listings import SHOP_PATHS
from sources import SHOP, source_of
from tallies import untested


def _statements(source):
    """{def decision: its statements' rows} for source, as if it were k.py."""
    return method_statements.of(File.whole("k.py", source))


def _placed(source, decision="k.py:1:0"):
    """The (line, column, top) of each row of the def at decision in source."""
    return [
        (row.line, row.column, row.top) for row in _statements(source)[decision]
    ]


SHIP = source_of(
    "def ship(order):",
    '    """Packs order, sealing a fragile one."""',
    "    box = order.pack()",
    "    box.seal() if order.fragile else None",
    "    return box",
)
# The paths of SHIP's ternary, its then taken twice, its else never.
SHIP_SEALED = {
    "k.py:4:15": [
        {"path": [True], "tests": untested(2)},
        {"path": [False], "tests": untested(0)},
    ]
}

# ship, an if packing a paid order, then a return.
SHIP_IF_PAID = source_of(
    "def ship(order):",
    "    if order.paid:",
    "        order.pack()",
    "    return order",
)

# ship, an if returning a paid order packed, then a return.
SHIP_RETURNING_PACKED = source_of(
    "def ship(order):",
    "    if order.paid:",
    "        return order.pack()",
    "    return order",
)

# ship, a write then an if returning early, and RATE outside every function.
SHIP_RETURNING_EARLY = source_of(
    "RATE = 2",
    "def ship(order):",
    '    """Ships order."""',
    "    box = order.pack()",
    "    if box.empty:",
    "        return None",
    "    return box",
)

# class Shop's __init__, on two lines, then a blank line; a test appends ship.
SHOP_INIT = source_of(
    "class Shop:",
    "    def __init__(self):",
    "        self.orders = []",
    "",
)


def test_b47e3a02():
    """Example: refuse, logging then raising, and first, returning.
    A raise is a row, raise, as it leaves the function; the log call is
    none, its one path telling the reader nothing.
    A return is a row, return."""
    source = source_of(
        "def refuse(order):",
        "    order.log('refused')",
        "    raise ValueError('refused')",
        "",
        "def first(items):",
        "    return items[0]",
    )
    tops = {
        decision: [row.top for row in rows]
        for decision, rows in _statements(source).items()
    }
    assert tops == {"k.py:1:0": ["raise"], "k.py:5:0": ["return"]}


def test_b47e3a03():
    """Example: a class whose __init__ is a docstring alone
    __init__ has no statement that runs, so no rows."""
    source = source_of(
        "class Feed:",
        "    def __init__(self):",
        '        """Starts empty."""',
    )
    assert _statements(source) == {"k.py:2:4": []}


def test_b47e3a04():
    """Example: ship, an if statement then a return.
    The if is a decision, so its row is named by its operator, if.
    It is at the if keyword, as decision mode names it.
    Its then's statement, a call, is no row."""
    assert _placed(SHIP_IF_PAID) == [(2, 4, "if"), (4, 4, "return")]


def test_b47e3a05():
    """Example: label, writing a conditional expression's value.
    A write is looked through, so its row is the ternary's.
    It is at the ternary's if, where decision mode names it."""
    source = source_of(
        "def label(items):",
        "    text = 'some' if items else 'none'",
        "    return text",
    )
    assert _placed(source) == [(2, 18, "ternary"), (3, 4, "return")]


def test_b47e3a06():
    """Example: discount, adding two ternaries' values
    + imposes no flow, so it is looked through, as is the write.
    Each ternary is a row, in the order they run."""
    source = source_of(
        "def discount(big, member):",
        "    total = (10 if big else 0) + (5 if member else 0)",
        "    return total",
    )
    assert _placed(source) == [
        (2, 16, "ternary"),
        (2, 36, "ternary"),
        (3, 4, "return"),
    ]


def test_b47e3a07():
    """Example: price, returning 0 if free, else its cost.
    A return is looked through, so its row is the ternary's."""
    source = source_of(
        "def price(item):",
        "    return 0 if item.free else item.cost",
    )
    assert _placed(source) == [(2, 13, "ternary")]


def test_b47e3a08():
    """Example: ship, writing an and, an if, then a return.
    A decision's row has as many paths as decision mode gives it.
    An and of two operands whose value is written, not tested, has 2, as
    its last operand's truth decides nothing; an if 2.
    A return has 1."""
    source = source_of(
        "def ship(order):",
        "    ready = order.paid and order.packed",
        "    if ready:",
        "        order.send_off()",
        "    return order",
    )
    rows = _statements(source)["k.py:1:0"]
    assert [(row.top, row.paths) for row in rows] == [
        ("and", 2),
        ("if", 2),
        ("return", 1),
    ]


def test_b47e3a09():
    """Example: fee, a write, four ifs, then a return.
    Its rows are the four ifs and the return.
    Its size is the sum of its rows' paths, 2+2+2+2+1 = 9.
    Its complexity is their product, 2*2*2*2*1 = 16.
    Each path of one row goes on to each of the next."""
    source = source_of(
        "def fee(user, order):",
        "    total = order.total",
        "    if user.member:",
        "        total -= 5",
        "    if order.big:",
        "        total -= 10",
        "    if order.express:",
        "        total += 3",
        "    if order.gift:",
        "        total += 1",
        "    return total",
    )
    rows = _statements(source)["k.py:1:0"]
    assert [
        method_statements.size(rows),
        method_statements.complexity(rows),
    ] == [9, 16]


def test_b47e3a10():
    """Example: ship, an if then a return, its then taken twice.
    A decision's row names its decision.
    Its taken is how many of the decision's paths were taken: 1 of 2.
    The return names no decision.
    Its taken is None, not known, without reaches."""
    rows = _statements(SHIP_IF_PAID)["k.py:1:0"]
    paths = {
        "k.py:2:4": [
            {"path": [True], "tests": untested(2)},
            {"path": [False], "tests": untested(0)},
        ]
    }
    assert [row.decision for row in rows] == ["k.py:2:4", None]
    assert method_statements.taken(rows, paths) == [1, None]


def test_b47e3a11():
    """Example: labels, a comprehension, and tally, a for loop.
    A comprehension's element runs once for each item.
    The ternary in it is a row, though the write holding it is none.
    A for loop's body runs once for each item too.
    So tally's for is no row, but each decision in its body is one."""
    source = source_of(
        "def labels(items):",
        "    names = ['sale' if i.sale else 'full' for i in items]",
        "    return names",
        "",
        "def tally(items):",
        "    for item in items:",
        "        if item.sale:",
        "            item.count()",
    )
    assert _placed(source) == [(2, 20, "ternary"), (3, 4, "return")]
    assert _placed(source, "k.py:5:0") == [(7, 8, "if")]


def test_b47e3a12():
    """Example: load, reading a file in a try, rescuing a missing one.
    The try is no row, nor is its write, but a decision in any of its parts
    is one: its handler's too, as a raise runs them."""
    source = source_of(
        "def load(path, fallback):",
        "    try:",
        "        text = read(path)",
        "    except OSError:",
        "        text = fallback if fallback else ''",
        "    return text",
    )
    assert _placed(source) == [(5, 24, "ternary"), (6, 4, "return")]


def test_b47e3a14():
    """Example: a class with __init__ and an async ship.
    Each def's name, by its decision, for its flow's title."""
    source = SHOP_INIT + source_of(
        "    async def ship(self, order):",
        "        await order.pack()",
    )
    assert method_statements.names(File.whole("k.py", source)) == {
        "k.py:2:4": "__init__",
        "k.py:5:4": "ship",
    }


def test_b47e3a15():
    """Example: ship, a write, a ternary, then a return
    ship's entry is reached, named by its def's decision, so its calls are
    counted. Each row that is no decision, the return, is reached where its
    statement starts. The write is no row, so not reached; the ternary is
    a decision, its paths already counted."""
    assert method_statements.reaches(File.whole("k.py", SHIP)) == [
        "k.py:1:0",
        "k.py:5:4",
    ]


def test_b47e3a19():
    """Example: ship, a write, a ternary, then a return.
    Each statement of ship that is not reached is counted where it starts,
    the write and the ternary's, so the tests that run any line of ship are
    known. The return is reached, so not counted too."""
    assert method_statements.counted(File.whole("k.py", SHIP)) == [
        "k.py:3:4",
        "k.py:4:4",
    ]


def test_b47e3a16():
    """Example: outer, defining inner, then returning it.
    A nested def is no row of outer's, nor is it looked through, as its
    body runs when it is called.
    inner has its own flow, its rows its own."""
    source = source_of(
        "def outer(rate):",
        "    def inner(x):",
        "        return x * rate if rate else x",
        "    return inner",
    )
    assert _placed(source) == [(4, 4, "return")]
    assert _placed(source, "k.py:2:4") == [(3, 24, "ternary")]


def test_b47e3a17():
    """Example: ship, a write, a ternary, then a return, the return
    reached twice, the ternary's then taken.
    Each row is named by where it is.
    A row that is no decision is taken when its statement was reached.
    So the ternary's taken is 1, of 2, and the return's 1; never reached,
    the return's is 0."""
    rows = _statements(SHIP)["k.py:1:0"]
    assert [row.name for row in rows] == ["k.py:4:15", "k.py:5:4"]
    taken = [
        method_statements.taken(rows, SHIP_SEALED, reached)
        for reached in ({"k.py:5:4": 2}, {})
    ]
    assert taken == [[1, 1], [1, 0]]


def test_b47e3a18():
    """Example: ship, the ternary's then taken, the return reached.
    Its flow's total is [taken, size]: [2, 3].
    Without reaches, the return is not known.
    It counts as not taken: [1, 3], never more than it ran."""
    totals = [
        method_statements.totals(File.whole("k.py", SHIP), SHIP_SEALED, reached)
        for reached in ({"k.py:5:4": 1}, None)
    ]
    assert totals == [{"k.py:1:0": [2, 3]}, {"k.py:1:0": [1, 3]}]


def test_b47e3a20():
    """Example: a class with __init__, on two lines, and ship, on four.
    Each def's last line, by its decision, where its flow ends."""
    source = SHOP_INIT + source_of(
        "    def ship(self, order):",
        "        order.pack()",
        "        self.orders.append(order)",
        "        return order",
    )
    assert method_statements.lasts(File.whole("k.py", source)) == {
        "k.py:2:4": 3,
        "k.py:5:4": 8,
    }


def test_b47e3a21():
    """Example: drain, a while, a with, a match, an any, a class and
    a lambda.
    A while's test is looked through, so its row is the and.
    A with, a class and a pass are no rows, but each decision in a body is one.
    A match is a decision, its row at its keyword.
    Each body, and each case's, gives rows after its statement.
    A lambda's body gives a row for each decision in it, after its return."""
    source = source_of(
        "def drain(queue, path):",
        "    while queue.size and queue.open:",
        "        queue.pop() if queue.size else None",
        "    with open(path) as file:",
        "        late = any(line.late for line in file)",
        "    match late:",
        "        case True:",
        "            pass",
        "    class Box:",
        "        size = 1 if late else 2",
        "    return lambda: 1 if late else 2",
    )
    assert _placed(source) == [
        (2, 21, "and"),
        (3, 20, "ternary"),
        (5, 15, "any"),
        (6, 4, "match"),
        (10, 17, "ternary"),
        (11, 4, "return"),
        (11, 21, "ternary"),
    ]


def test_b47e3a23():
    """Example: fee, an if, an elif and an else, then a return.
    An elif is a row of the else before it, its top elif. The if's else is
    that elif, so the if is labelled if; the elif has an else of its own,
    so it is labelled elif/else. The writes in their arms are no rows."""
    source = source_of(
        "def fee(user):",
        "    if user.member:",
        "        rate = 5",
        "    elif user.trial:",
        "        rate = 2",
        "    else:",
        "        rate = 9",
        "    return rate",
    )
    assert _placed(source) == [
        (2, 4, "if"),
        (4, 4, "elif/else"),
        (8, 4, "return"),
    ]


def test_b47e3a24():
    """Example: size, a match of two cases.
    Each case's statements are rows after the match, case by case."""
    source = source_of(
        "def size(box):",
        "    match box.kind:",
        '        case "big":',
        "            return 3",
        "        case _:",
        "            return 1 if box.full else 0",
    )
    assert _placed(source) == [
        (2, 4, "match"),
        (4, 12, "return"),
        (6, 21, "ternary"),
    ]


def test_b47e3a25():
    """Example: ready, an and holding a ternary, and ship, an if whose
    predicate holds one.
    A decision inside a decision's leaf is a decision of its own.
    So it is a row too. Rows on one line are in the order they are named:
    the ternary, at its if, before the and, at its keyword."""
    source = source_of(
        "def ready(order):",
        "    return valid(order.code if order.code else None) and order.paid",
        "",
        "def ship(order):",
        "    if send(order.fast if order.paid else None):",
        "        order.done()",
    )
    assert _placed(source) == [(2, 28, "ternary"), (2, 53, "and")]
    assert _placed(source, "k.py:4:0") == [(5, 4, "if"), (5, 23, "ternary")]


def test_b47e3a26():
    """Example: ship, an if returning a paid order packed, then a return.
    A row in an arm that is no decision, the first return, is reached where it
    starts too, after ship's entry."""
    assert method_statements.reaches(
        File.whole("k.py", SHIP_RETURNING_PACKED)
    ) == ["k.py:1:0", "k.py:3:8", "k.py:4:4"]


def test_b47e3a22():
    """Example: ship, an if returning a paid order packed, then a return.
    The if is counted where it starts, so a test running only its test is
    known; the returns are reached, so not counted too."""
    assert method_statements.counted(
        File.whole("k.py", SHIP_RETURNING_PACKED)
    ) == ["k.py:2:4"]


def test_b47e3a27():
    """Example: a ternary at the top, ship, and one in class Shop.
    A decision outside every function is on no function's flow.
    Each is a top row, for the flow of its own lines, in order.
    ship's and is on its flow, so it is no top row."""
    rows = method_statements.top_rows(File.whole("k.py", SHOP))
    assert [(row.line, row.column, row.top, row.paths) for row in rows] == [
        (1, 9, "ternary", 2),
        (5, 13, "ternary", 2),
    ]
    assert [row.decision for row in rows] == ["k.py:1:9", "k.py:5:13"]


def test_b47e3a28():
    """Example: SHOP, RATE's then taken, SIZE's never, ship's and once.
    The top level's total is [taken, possible] of its top rows' paths.
    ship's and is on its own flow, so it is not in it: [1, 4]."""
    file = File.whole("k.py", SHOP)
    assert method_statements.top_level(file, SHOP_PATHS) == [
        1,
        4,
    ]


def test_b47e3a29():
    """Example: SHOP's flows.
    Each file's top level has a total too, named for line 0.
    No function is on line 0, so every decision is in some total."""
    files = {"k.py": File.whole("k.py", SHOP)}
    flows = method_statements.flows(files, SHOP_PATHS, None)
    assert flows == {"k.py:2:0": [1, 3], "k.py:0:0": [1, 4]}


def test_b47e3a30():
    """Example: every file of this repo's src and test.
    Each decision is a row of a function's flow, or a top row."""
    root = Path(__file__).parent.parent
    missed = {}
    for found in sorted(
        [*root.glob("src/**/*.py"), *root.glob("test/**/*.py")]
    ):
        file = File.whole(found.relative_to(root).as_posix(), found.read_text())
        in_flows = {
            row.decision
            for rows in method_statements.of(file).values()
            for row in rows
        }
        tops = {row.decision for row in method_statements.top_rows(file)}
        missed[file.path] = sorted(set(file.decisions) - in_flows - tops)
    assert missed == {path: [] for path in missed}


def test_b47e3a33():
    """Example: note, whose first statement is a call holding a ternary,
    log(1 if a else 2).
    A first statement that is an expression but no string is no
    docstring, so it runs, and its ternary is a row."""
    source = source_of("def note(a):", "    log(1 if a else 2)")
    assert _placed(source) == [(2, 10, "ternary")]


def test_b47e3a31():
    """Example: ship, a write, a for over its items, a call, an if with an
    else, a return, and a raise in the else.
    A row that is no decision and has one path tells the reader nothing, so a
    flow has no row for it: the write, the for and the call are dropped,
    though the for's body still gives rows. A return or a raise stays, as it
    cuts a path short. An if with an else is labelled if/else."""
    source = source_of(
        "def ship(order):",
        "    box = order.pack()",
        "    for item in order.items:",
        "        item.check()",
        "        if item.big:",
        "            return box",
        "        else:",
        "            raise ValueError(item)",
    )
    assert _placed(source) == [
        (5, 8, "if/else"),
        (6, 12, "return"),
        (8, 12, "raise"),
    ]


def test_b47e3a32():
    """Example: ship, a write then an if returning early, and RATE outside
    every function.
    Each row that is no decision, a return here, is reached where it starts.
    So is each function's entry, named by its def's decision: it is reached
    where its body starts, so its calls can be counted."""
    file = File.whole("k.py", SHIP_RETURNING_EARLY)
    assert method_statements.reaches(file) == [
        "k.py:2:0",
        "k.py:6:8",
        "k.py:7:4",
    ]


def test_b47e3a35():
    """Example: ship, a write then an if returning early, and RATE outside
    every function.
    Each statement of a function that is not reached is counted, its
    docstring aside, as it runs no code. RATE's write, outside every
    function, is not counted."""
    file = File.whole("k.py", SHIP_RETURNING_EARLY)
    assert method_statements.counted(file) == [
        "k.py:4:4",
        "k.py:5:4",
    ]


def test_b47e3a36():
    """Example: ship, a try packing order, logging a failure, and a def of
    seal inside it.
    The try, its write and the except arm's call are counted, as ship's
    frame runs them. The def is not, its place naming seal's entry, which
    is reached. The write in seal's body is counted for seal, its own
    frame, after ship's."""
    source = source_of(
        "def ship(order, log):",
        "    try:",
        "        box = order.pack()",
        "    except ValueError:",
        "        log.warn(order)",
        "    def seal(box):",
        "        box.sealed = True",
        "    seal(box)",
    )
    expected = ["k.py:2:4", "k.py:3:8", "k.py:5:8", "k.py:8:4", "k.py:7:8"]
    assert method_statements.counted(File.whole("k.py", source)) == expected


def test_b47e3a37():
    """Example: ship, holding a def label, then pack, its writes and calls
    no rows, then bill, starting on line 10.
    Functions come in source order, a nested def straight after the def
    holding it, line 10 after line 5; so do the statements counted."""
    source = source_of(
        "def ship(order):",
        "    def label(item):",
        "        return item.name",
        "    return label(order)",
        "def pack(order):",
        "    box = order.box()",
        "    box.fill(order.items)",
        "    box.seal()",
        "    return box",
        "def bill(order):",
        "    return order.total",
    )
    file = File.whole("k.py", source)
    assert list(method_statements.names(file).items()) == [
        ("k.py:1:0", "ship"),
        ("k.py:2:4", "label"),
        ("k.py:5:0", "pack"),
        ("k.py:10:0", "bill"),
    ]
    assert method_statements.counted(File.whole("k.py", source)) == [
        "k.py:6:4",
        "k.py:7:4",
        "k.py:8:4",
    ]


def test_b47e3a38():
    """Example: restock, a for over shelves, then a return of a list
    comprehension over orders.
    Its loops are the for and the comprehension's generator, in order."""
    source = source_of(
        "def restock(shelves, orders):",
        "    for shelf in shelves:",
        "        shelf.tidy()",
        "    return [order.sku for order in orders]",
    )
    assert method_statements.loops(File.whole("k.py", source)) == {
        "k.py:1:0": ["k.py:2:4", "k.py:4:22"]
    }


def test_b47e3a3c():
    """Example: rushed, a list comprehension over orders whose second for
    assigns o.rush to m, filtered on m.
    Its one loop is the first for: Python compiles the second, over one
    item, to an assignment."""
    source = source_of(
        "def rushed(orders):",
        "    return [m for o in orders for m in (o.rush,) if m]",
    )
    assert method_statements.loops(File.whole("k.py", source)) == {
        "k.py:1:0": ["k.py:2:14"]
    }


def test_b47e3a39():
    """Example: SHOP's top rows, its path holding a colon, src/a:b.py.
    A top row's line and column are read from the end of its name, so a
    colon in the path is no part of them."""
    rows = method_statements.top_rows(File.whole("src/a:b.py", SHOP))
    assert [(row.line, row.column, row.decision) for row in rows] == [
        (1, 9, "src/a:b.py:1:9"),
        (5, 13, "src/a:b.py:5:13"),
    ]


def test_b47e3a3a():
    """Example: class Shop, its body an if on FAST then an elif on SLOW.
    A top row's keyword is read where its decision starts, so an indented
    elif is an elif; the if's else arm is that elif, so it is no if/else."""
    source = source_of(
        "class Shop:",
        "    if FAST:",
        "        RATE = 2",
        "    elif SLOW:",
        "        RATE = 1",
    )
    rows = method_statements.top_rows(File.whole("k.py", source))
    assert [(row.line, row.column, row.top) for row in rows] == [
        (2, 4, "if"),
        (4, 4, "elif"),
    ]


def test_b47e3a3b():
    """Example: keep, returning a list comprehension whose filter is an
    and; pick, a for over a filtered list comprehension, its body an if.
    A filter and the and that is its test are two rows, the filter at its
    if keyword first. A for's rows are its head's, then its body's."""
    sources = [
        source_of(
            "def keep(xs, strict):",
            "    return [x for x in xs if x and strict]",
        ),
        source_of(
            "def pick(rows, fast):",
            "    for row in [r for r in rows if r]:",
            "        if fast:",
            "            return row",
        ),
    ]
    found = [
        [
            (row.line, row.column, row.top, row.paths, row.decision)
            for row in method_statements.of(File.whole("k.py", source))[
                "k.py:1:0"
            ]
        ]
        for source in sources
    ]
    assert found == [
        [
            (2, 4, "return", 1, None),
            (2, 26, "filter", 2, "k.py:2:26"),
            (2, 31, "and", 3, "k.py:2:31"),
        ],
        [
            (2, 32, "filter", 2, "k.py:2:32"),
            (3, 8, "if", 2, "k.py:3:8"),
            (4, 12, "return", 1, None),
        ],
    ]


def test_b47e3a34():
    """Example: settle, an assert of a list comprehension over orders, then
    a for over orders.
    Nothing in an assert is measured, so its comprehension is no loop of
    settle's; the for is its one loop."""
    source = source_of(
        "def settle(orders):",
        "    assert [o for o in orders]",
        "    for order in orders:",
        "        order.close()",
    )
    assert method_statements.loops(File.whole("k.py", source)) == {
        "k.py:1:0": ["k.py:3:4"]
    }
