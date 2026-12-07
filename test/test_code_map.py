import ast
import dataclasses
import dis

from _pytest.assertion.rewrite import rewrite_asserts

from path_coverage import code_map, inserted_records, scopes, source_map
from path_coverage.evaluations import Evaluations, Shape
from path_coverage.source_file import File
from sources import COPIED, FIRST_SMALL, KIND, SIZE


def _said(action):
    """action as a tuple of its type's name then its fields, a Shape by its
    decision's name, so a test can read it."""
    fields = [
        getattr(action, field.name) for field in dataclasses.fields(action)
    ]
    return (
        type(action).__name__,
        *[
            field.name if isinstance(field, Shape) else field
            for field in fields
        ],
    )


def _rewritten(source):
    """(the source_map.Source of source, the file k.py, its tree as
    path_coverage rewrites it before compiling, each leaf manifest.wrapped
    names wrapped)."""
    found = source_map.Source(File.of("k.py", source), scopes.whole(source))
    return found, inserted_records.rewrite(
        ast.parse(source),
        found,
        inserted_records.Recorder(Evaluations()),
        "monitoring",
    )


def _module(source):
    """source, the file k.py, compiled as path_coverage compiles it."""
    return compile(_rewritten(source)[1], "k.py", "exec")


def _tables(source):
    """{code name: Table} for each code object compiled from source, a file
    k.py, as code_map maps them."""
    module = _module(source)
    return {
        code.co_name: table
        for code, table in code_map.tables(
            module,
            source_map.Source(File.of("k.py", source), scopes.whole(source)),
        ).items()
    }


def _branches(table):
    """table's branches in offset order, each (its left actions, its right
    actions). Each action is as _said gives it."""
    return [
        (
            [_said(a) for a in table.left[offset]],
            [_said(a) for a in table.right[offset][1]],
        )
        for offset in sorted(table.left)
    ]


def _marks(table):
    """table's instruction marks in offset order, each its actions as _said
    gives them."""
    return [
        [_said(a) for a in actions]
        for _, actions in sorted(table.marks.items())
    ]


FEE = (
    "def fee(user, order):\n"
    "    total = 100\n"
    "    if user.member and order.paid:\n"
    "        total -= 5\n"
    "    if order.big:\n"
    "        total -= 10\n"
    "    return total\n"
)


def test_7b20d401():
    """Example: fee, an if of an and, an if, and a return.
    Each branch gives its leaf's outcome, and the if's predicate's when it
    decides it. The and's last leaf, order.paid, is counted by the call
    around it, so its branch gives the if's predicate's alone. The return
    is reached, and fee's entry counted; each other statement is counted
    where it starts, as no step of fee's way."""
    fee = _tables(FEE)["fee"]
    assert _branches(fee) == [
        (
            [("Outcome", "k.py:3:19", 0, True)],
            [
                ("Outcome", "k.py:3:19", 0, False),
                ("Outcome", "k.py:3:4", 0, False),
            ],
        ),
        (
            [("Outcome", "k.py:3:4", 0, True)],
            [("Outcome", "k.py:3:4", 0, False)],
        ),
        (
            [("Outcome", "k.py:5:4", 0, True)],
            [("Outcome", "k.py:5:4", 0, False)],
        ),
    ]
    assert _marks(fee) == [
        [("Count", "k.py:2:4")],
        [("Count", "k.py:3:4")],
        [("Count", "k.py:4:8")],
        [("Count", "k.py:5:4")],
        [("Count", "k.py:6:8")],
        [("Reach", "k.py:7:4")],
    ]
    assert fee.entry == "k.py:1:0"


def test_7b20d402():
    """Example: fee's first branch.
    A right branch counts only when it goes where its jump goes, as
    Python 3.14 also reports a right branch from a loop's end it did not
    take."""
    module = _module(FEE)
    fee = module.co_consts[0]
    tables = code_map.tables(
        module, source_map.Source(File.of("k.py", FEE), scopes.whole(FEE))
    )
    jump = next(
        ins
        for ins in dis.get_instructions(fee)
        if ins.opname.startswith("POP_JUMP")
    )
    assert tables[fee].right[jump.offset][0] == jump.argval


CHECK = (
    "def check(items, x, w, t):\n"
    "    if not items:\n"
    "        return 1\n"
    "    if x is None:\n"
    "        return 2\n"
    "    if 0 < t < 3 or (w := x):\n"
    "        return 3\n"
    "    t = (0 < t < 3) or w\n"
    "    return t\n"
)


def test_7b20d403():
    """Example: if not items, if x is None, if 0 < t < 3 or (w := x), and
    t = (0 < t < 3) or w.
    A not flips the outcome its branch tests. An is None is tested as its
    own jump. A chained comparison tested as a jump tells from its first
    jump only when false, from its last both ways. One whose value is
    tested later, as an and/or's operand whose value is used, tells nothing
    from its first jump, as its value's own test tells the outcome once."""
    check = _tables(CHECK)["check"]
    assert _branches(check) == [
        (
            [("Outcome", "k.py:2:4", 0, True)],
            [("Outcome", "k.py:2:4", 0, False)],
        ),
        (
            [("Outcome", "k.py:4:4", 0, True)],
            [("Outcome", "k.py:4:4", 0, False)],
        ),
        ([], [("Outcome", "k.py:6:17", 0, False)]),
        (
            [("Outcome", "k.py:6:17", 0, False)],
            [
                ("Outcome", "k.py:6:17", 0, True),
                ("Outcome", "k.py:6:4", 0, True),
            ],
        ),
        (
            [("Outcome", "k.py:6:4", 0, True)],
            [("Outcome", "k.py:6:4", 0, False)],
        ),
        (
            [("Outcome", "k.py:8:20", 0, False)],
            [("Outcome", "k.py:8:20", 0, True)],
        ),
    ]


MEMBER = (
    "def member(member, vip):\n"
    "    ok = member and vip\n"
    "    either = member or vip\n"
    "    return 5 if either and not ok else 7\n"
)


def test_7b20d404():
    """Example: ok = member and vip, either = member or vip, and return 5
    if either and not ok else 7.
    Each and/or's first leaf is tested by a branch. Its last, vip and not
    ok, is counted by the call around it, so the branch testing not ok
    gives the ternary's predicate's outcome alone. Each statement is
    counted where it starts, the return too, its row a decision."""
    member = _tables(MEMBER)["member"]
    assert _branches(member) == [
        (
            [("Outcome", "k.py:2:16", 0, True)],
            [("Outcome", "k.py:2:16", 0, False)],
        ),
        (
            [("Outcome", "k.py:3:20", 0, False)],
            [("Outcome", "k.py:3:20", 0, True)],
        ),
        (
            [("Outcome", "k.py:4:23", 0, True)],
            [
                ("Outcome", "k.py:4:23", 0, False),
                ("Outcome", "k.py:4:13", 0, False),
            ],
        ),
        (
            [("Outcome", "k.py:4:13", 0, True)],
            [("Outcome", "k.py:4:13", 0, False)],
        ),
    ]
    assert _marks(member) == [
        [("Count", "k.py:2:4")],
        [("Count", "k.py:3:4")],
        [("Count", "k.py:4:4")],
    ]


def test_7b20d406():
    """Example: if a if b else True, then if 0 and a.
    The if's predicate, a conditional expression, and 0, a literal, are
    counted by the calls around them. So their branches give only the
    outcomes of the leaves holding them: the ternary's test b's, and the
    second if's predicate's when 0 is false."""
    f = _tables(
        "def f(a, b):\n"
        "    if a if b else True:\n"
        "        return 1\n"
        "    if 0 and a:\n"
        "        return 2\n"
        "    return 3\n"
    )["f"]
    assert _branches(f) == [
        (
            [("Outcome", "k.py:2:9", 0, True)],
            [("Outcome", "k.py:2:9", 0, False)],
        ),
        ([], [("Outcome", "k.py:4:4", 0, False)]),
        (
            [("Outcome", "k.py:4:4", 0, True)],
            [("Outcome", "k.py:4:4", 0, False)],
        ),
    ]


def test_7b20d407():
    """Example: size's match, its last case matching anything.
    Its first pattern's start opens an evaluation. Reaching a case's
    guard, or its body when it has none, matches its pattern; its guard's
    branch gives the guard's outcome; no pattern's own branch gives
    anything."""
    size = _tables(SIZE)["size"]
    assert _branches(size) == [
        (
            [("Outcome", "k.py:2:4", 3, True)],
            [("Outcome", "k.py:2:4", 3, False)],
        )
    ]
    assert _marks(size) == [
        [("Count", "k.py:2:4")],
        [("Opened", "k.py:2:4")],
        [("Matched", "k.py:2:4", 0, ()), ("Reach", "k.py:4:12")],
        [("Matched", "k.py:2:4", 1, (0,)), ("Reach", "k.py:6:12")],
        [("Matched", "k.py:2:4", 2, (0, 1))],
        [("Reach", "k.py:8:12")],
        [("Matched", "k.py:2:4", 4, (0, 1, 2)), ("Reach", "k.py:10:12")],
    ]


# The first marks of a function whose body is a match at line 2, its first
# case guarded and returning at line 4: the match counted and opened, the
# case's pattern matched at its guard, and its return reached.
GUARDED_FIRST_CASE_MARKS = [
    [("Count", "k.py:2:4")],
    [("Opened", "k.py:2:4")],
    [("Matched", "k.py:2:4", 0, ())],
    [("Reach", "k.py:4:12")],
]


def test_7b20d408():
    """Example: label's match, no case of which matches anything.
    With the last case's pattern unmatched, the match is left with no
    case taken, there where the code after the match starts."""
    label = _tables(KIND)["label"]
    assert _marks(label) == [
        *GUARDED_FIRST_CASE_MARKS,
        [("Matched", "k.py:2:4", 2, (0,)), ("Reach", "k.py:6:12")],
        [("Unmatched", "k.py:2:4", (0, 2)), ("Reach", "k.py:7:4")],
    ]


def test_7b20d40f():
    """Example: first_small, a match the last statement of its for's body,
    its one case returning.
    Python tests the pattern by jumping into the case's body when it
    matches, and going on, back to the loop's head, when it does not. No
    case is taken where the pattern's failure goes, the instruction after
    its jump, so after its first pattern starts and before the case's body:
    there only, neither at the body nor at the loop's head."""
    first_small = _tables(FIRST_SMALL)["first_small"]
    assert _marks(first_small) == [
        [("Count", "k.py:2:4")],
        [("Count", "k.py:3:8")],
        [("Opened", "k.py:3:8")],
        [("Unmatched", "k.py:3:8", (0,))],
        [("Matched", "k.py:3:8", 0, ()), ("Reach", "k.py:5:16")],
        [("Reach", "k.py:6:4")],
    ]


LATE = "def any_late(orders):\n    return any(o.late for o in orders)\n"


def test_7b20d409():
    """Example: return any(o.late for o in orders).
    Python runs any of a generator in the caller. A check that any is the
    builtin begins it; its loop gives each item and its end; and its test
    of each answer ends it when it decides."""
    tables = _tables(LATE)
    assert _branches(tables["any_late"]) == [
        ([("Begin", "k.py:2:11")], []),
        ([("Item", "k.py:2:11")], [("End", "k.py:2:11")]),
        (
            [("Answer", "k.py:2:11", False)],
            [("Answer", "k.py:2:11", True), ("End", "k.py:2:11")],
        ),
    ]
    assert _branches(tables["<genexpr>"]) == []


def test_7b20d40b():
    """Example: return any(o.late for o in orders).
    While its instructions are monitored too, Python 3.14 reports a left
    branch from the NOT_TAKEN after its jump, and a loop's end from the
    POP_ITER after its END_FOR. Each is found there as well."""
    module = compile(LATE, "k.py", "exec")
    late = module.co_consts[0]
    table = code_map.tables(
        module, source_map.Source(File.of("k.py", LATE), scopes.whole(LATE))
    )[late]
    listed = list(dis.get_instructions(late))
    after = {ins.offset: listed[at + 1] for at, ins in enumerate(listed[:-1])}
    jumps = [
        offset
        for offset in sorted(table.left)
        if after[offset].opname == "NOT_TAKEN"
    ]
    loop = next(ins for ins in listed if ins.opname == "FOR_ITER")
    assert table.left_aliases == {
        after[offset].offset: offset for offset in jumps
    }
    assert table.right_aliases == {after[loop.argval].offset: loop.offset}
    assert after[loop.argval].opname == "POP_ITER"
    assert len(jumps) == 2


SHAPES = (
    "def shapes(items, kind, t, x, w, a, b):\n"
    "    total = sum(1 for item in items if item)\n"
    "    pairs = [item and kind for item in items]\n"
    "    match kind:\n"
    "        case int():\n"
    "            total += 1\n"
    "    if (x if t else w):\n"
    "        total += 2\n"
    "    items[0], kind.size = total, 3\n"
    "    known = [item for item in items if item is not None]\n"
    "    first = items; pair = first and kind\n"
    "    return (w := a and b)\n"
)


def test_7b20d40c():
    """Example: a filter testing the item it was just given, an and over
    each item, a class pattern, an if of a ternary. Then a write to no
    name, a filter testing the item is not None, an and reading a name
    written just before it on its line, and an and in a returned walrus.
    Python fuses a name's write and its next read into one instruction
    placed at the write, so the read is found by its name. In a
    comprehension, it is in what reads first after the write, its filters,
    then its element; else it is inside what the next instruction reads. A
    pattern's test of None gives nothing; the if's predicate, a ternary, is
    counted by the call around it, so only the ternary's test is a branch.
    Each list comprehension, run in the function's frame, is a loop: its
    item given, a pass, its items done, its end."""
    tables = _tables(SHAPES)
    assert _branches(tables["<genexpr>"]) == [
        (
            [("Outcome", "k.py:2:36", 0, False)],
            [("Outcome", "k.py:2:36", 0, True)],
        )
    ]
    assert _branches(tables["shapes"]) == [
        ([("Pass", "k.py:3:27")], [("Exhausted", "k.py:3:27")]),
        (
            [("Outcome", "k.py:3:18", 0, True)],
            [("Outcome", "k.py:3:18", 0, False)],
        ),
        (
            [("Outcome", "k.py:7:10", 0, True)],
            [("Outcome", "k.py:7:10", 0, False)],
        ),
        ([("Pass", "k.py:10:18")], [("Exhausted", "k.py:10:18")]),
        (
            [("Outcome", "k.py:10:36", 0, False)],
            [("Outcome", "k.py:10:36", 0, True)],
        ),
        (
            [("Outcome", "k.py:11:32", 0, True)],
            [("Outcome", "k.py:11:32", 0, False)],
        ),
        (
            [("Outcome", "k.py:12:19", 0, True)],
            [("Outcome", "k.py:12:19", 0, False)],
        ),
    ]


NESTED = (
    "def nested(rows, kind, d):\n"
    "    flat = [cell for row in rows for cell in (row or d) for c in cell]\n"
    "    keyed = {(row or kind): 1 for row in rows}\n"
    "    return flat, keyed\n"
)


def test_7b20d410():
    """Example: three loops in a comprehension. The first has no filter,
    and the second's iterable is an or of the first's item. Then a dict
    comprehension's key is an or of its item. The read fused with a
    loop's write is in what is evaluated next: here the next loop's
    iterable, and the key, which a dict's element starts with."""
    assert _branches(_tables(NESTED)["nested"]) == [
        ([("Pass", "k.py:2:17")], [("Exhausted", "k.py:2:17")]),
        (
            [("Outcome", "k.py:2:50", 0, False)],
            [("Outcome", "k.py:2:50", 0, True)],
        ),
        ([("Pass", "k.py:2:33")], [("Exhausted", "k.py:2:33")]),
        ([("Pass", "k.py:2:56")], [("Exhausted", "k.py:2:56")]),
        ([("Pass", "k.py:3:30")], [("Exhausted", "k.py:3:30")]),
        (
            [("Outcome", "k.py:3:18", 0, False)],
            [("Outcome", "k.py:3:18", 0, True)],
        ),
    ]


def test_7b20d411():
    """Example: a test's assert, rewritten by pytest as it is when the tests
    themselves are measured. The rewriting adds locals, eg @py_assert1, that
    Python fuses reads of, though the source reads none of them. Such a
    read has no node, so the jumps testing it give no branch."""
    source = "def test_total(tally):\n    assert tally.total() == 3\n"
    found, tree = _rewritten(source)
    rewrite_asserts(tree, source.encode())
    tables = {
        code.co_name: table
        for code, table in code_map.tables(
            compile(tree, "k.py", "exec"), found
        ).items()
    }
    assert _branches(tables["test_total"]) == []


def test_7b20d412():
    """Example: if x is not None. Python jumps past the if's body when x is
    None, so a jump that x is None is the test being false."""
    source = (
        "def present(x):\n"
        "    if x is not None:\n"
        "        return 1\n"
        "    return 2\n"
    )
    assert _branches(_tables(source)["present"]) == [
        (
            [("Outcome", "k.py:2:4", 0, True)],
            [("Outcome", "k.py:2:4", 0, False)],
        ),
    ]


def test_7b20d413():
    """Example: if a and b and c. An operand that is true decides the and
    only when it is the last; one that is false decides it false, the
    middle one as the first."""
    source = (
        "def all_three(a, b, c):\n"
        "    if a and b and c:\n"
        "        return 1\n"
        "    return 2\n"
    )
    assert _branches(_tables(source)["all_three"]) == [
        (
            [("Outcome", "k.py:2:9", 0, True)],
            [
                ("Outcome", "k.py:2:9", 0, False),
                ("Outcome", "k.py:2:4", 0, False),
            ],
        ),
        (
            [("Outcome", "k.py:2:9", 1, True)],
            [
                ("Outcome", "k.py:2:9", 1, False),
                ("Outcome", "k.py:2:4", 0, False),
            ],
        ),
        (
            [("Outcome", "k.py:2:4", 0, True)],
            [("Outcome", "k.py:2:4", 0, False)],
        ),
    ]


def test_7b20d414():
    """Example: a match at a module's top level. The module's code, which no
    def or class makes, has the match's marks: where it opens and where
    each case is reached."""
    source = (
        "match k:\n    case 1:\n        x = 1\n    case _:\n        x = 2\n"
    )
    assert _marks(_tables(source)["<module>"]) == [
        [("Opened", "k.py:1:0")],
        [("Matched", "k.py:1:0", 0, ())],
        [("Matched", "k.py:1:0", 1, (0,))],
    ]


def test_7b20d415():
    """Example: a break in a try whose finally closes the door. Python
    copies the finally for each way out of the try. The break's copy runs
    on to a copy of the return after the loop, and the for's END_FOR comes
    straight after that return. Code does not go on from a return, so the
    for is counted where it starts, not at its END_FOR too."""
    source = (
        "def first_open(doors):\n"
        "    for door in doors:\n"
        "        try:\n"
        "            break\n"
        "        finally:\n"
        "            door.close()\n"
        "    return doors\n"
    )
    assert _marks(_tables(source)["first_open"]) == [
        [("Count", "k.py:2:4")],
        [("Count", "k.py:3:8")],
        [("Count", "k.py:4:12")],
        [("Count", "k.py:6:12")],
        [("Reach", "k.py:7:4")],
        [("Reach", "k.py:7:4")],
        [("Count", "k.py:6:12")],
    ]


def test_7b20d416():
    """Example: global FLAG, then a try whose finally resets a. Python
    compiles the global to no instruction, so it is counted nowhere; the
    try's cleanup instructions come from no place in the source, so none
    of them is taken for it. The finally is counted in each of its two
    copies."""
    source = (
        "FLAG = None\n"
        "\n"
        "def flag(a, b):\n"
        "    global FLAG\n"
        "    try:\n"
        "        FLAG = a and b\n"
        "    finally:\n"
        "        a = None\n"
    )
    assert _marks(_tables(source)["flag"]) == [
        [("Count", "k.py:5:4")],
        [("Count", "k.py:6:8")],
        [("Count", "k.py:8:8")],
        [("Count", "k.py:8:8")],
    ]


def test_7b20d417():
    """Example: a match at the top level, one case's guard calling a
    lambda; and one whose case body holds a generator expression.
    A lambda's or a generator expression's code is a scope of its own, so
    none of the match's marks is put in it; each stays in the module's."""
    guarded = (
        "match KIND:\n"
        "    case 1 if (lambda: FAST)():\n"
        "        RATE = 1\n"
        "    case _:\n"
        "        RATE = 2\n"
    )
    looped = (
        "match KIND:\n"
        "    case 1:\n"
        "        RATE = next(x for x in [1, 2] if x)\n"
        "    case _:\n"
        "        RATE = 2\n"
    )
    found = [
        {name: len(table.marks) for name, table in _tables(source).items()}
        for source in (guarded, looped)
    ]
    assert found == [
        {"<module>": 3, "<lambda>": 0},
        {"<module>": 3, "<genexpr>": 0},
    ]


READY = (
    "def ready(kata, started):\n"
    "    match kata:\n"
    "        case _ if started:\n"
    "            return 'ready'\n"
    "    return 'waiting'\n"
)


def test_7b20d40d():
    """Example: match kata: case _ if started, then a return after it.
    Its one case matches anything but for its guard, whose outcome ends
    every evaluation, so no mark is needed where no case is taken."""
    ready = _tables(READY)["ready"]
    assert _branches(ready) == [
        (
            [("Outcome", "k.py:2:4", 1, True)],
            [("Outcome", "k.py:2:4", 1, False)],
        )
    ]
    assert _marks(ready) == [*GUARDED_FIRST_CASE_MARKS, [("Reach", "k.py:5:4")]]


def test_7b20d40e():
    """Example: a match whose last case, 2 | _, only raises, after a case
    whose body is an if that raises.
    Python copies the raise to each of the last pattern's alternatives. So
    the case is reached, and its raise run, at each copy. The first case's
    body is reached once, though its if's false branch lands back inside
    it."""
    marks = [
        action
        for actions in _marks(_tables(COPIED)["run"])
        for action in actions
    ]
    assert [
        marks.count(action)
        for action in (
            ("Matched", "k.py:2:4", 0, ()),
            ("Matched", "k.py:2:4", 1, (0,)),
            ("Reach", "k.py:4:19"),
            ("Reach", "k.py:6:12"),
            ("Reach", "k.py:7:4"),
        )
    ] == [1, 2, 1, 2, 1]


def test_7b20d40a():
    """Example: a decorated function, f, and a lambda.
    A function's entry is counted by its def's decision, decorators or
    not; a lambda's is not counted, as it has no flow."""
    tables = _tables(
        "import functools\n"
        "\n"
        "@functools.cache\n"
        "def f(a):\n"
        "    return lambda: a\n"
    )
    assert tables["f"].entry == "k.py:4:0"
    assert tables["<lambda>"].entry is None
