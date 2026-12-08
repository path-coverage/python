import ast
import itertools
import sys
from types import SimpleNamespace

import pytest

from path_coverage import inserted_records, method_machine, scopes, source_map
from path_coverage.evaluations import (
    Answer,
    Begin,
    Count,
    End,
    Enter,
    Evaluations,
    Exhausted,
    Item,
    Matched,
    Opened,
    Outcome,
    Pass,
    Reach,
    Unmatched,
)
from path_coverage.inserted_records import (
    BlockAnswer,
    Items,
    Leaf,
    Mark,
)
from path_coverage.source_file import File
from sources import (
    DRAIN,
    FIRST_PAID_OPENING,
    SIZE_OF_N_OPENING,
    TERNARY_IF_OPENING,
    source_of,
)

SOURCE = source_of(
    "def f(a, b, c, p, q):",
    "    if a and (b or c):",
    "        if (x := p or q):",
    "            return x",
)

FEE = source_of(
    "def fee(user, orders):",
    '    """The fee for user\'s orders."""',
    "    for order in orders:",
    "        if user.member and order.paid:",
    "            return 5",
    "    return 10",
)

# A size match rewritten: its subject wrapped and its first case, 0,
# recording its pattern matched before returning 'none'.
SIZE_FIRST_CASE_REWRITTEN = source_of(
    "    match __path_coverage__(4, n):",
    "        case 0:",
    "            __path_coverage__(1)",
    "            __path_coverage__(0)",
    "            return 'none'",
)


def _rewritten(source, mode="monitoring"):
    """(the rewritten tree, the Recorder it records into, the Source) of
    source, the file k.py, with the records mode inserts. The recorder
    takes its calls as made from the test calling this, as one calling
    record itself makes them; _ran takes them from the code it runs."""
    found = source_map.Source(File.whole("k.py", source))
    recorder = inserted_records.Recorder(Evaluations())
    recorder.calls_from(sys._getframe(1).f_code)
    return (
        inserted_records.rewrite(ast.parse(source), found, recorder, mode),
        recorder,
        found,
    )


def _ran(tree, recorder):
    """The namespace of tree, a module, compiled as k.py and run, its
    inserted calls calling recorder, which takes them as made from it."""
    code = compile(tree, "k.py", "exec")
    recorder.calls_from(code)
    namespace = {inserted_records.NAME: recorder.record}
    exec(code, namespace)  # noqa: S102 - running the rewrite is the point
    return namespace


def _here():
    """The key of the frame calling this, as an inserted call logs it."""
    frame = sys._getframe(1)
    return (id(frame), id(frame.f_code))


def _unparsed(tree):
    """The text of tree, a rewritten module, as a file holds it: ending in
    a newline, so a test spells it with source_of, one line at a time."""
    return ast.unparse(tree) + "\n"


def test_4a8c2e11():
    """Example: return not (order.paid and order.packed), in rewrite mode.
    A not tests only its operand's truth, so order.paid's call gives back
    its truth. The and's value is only returned, so the truth of its last
    leaf, order.packed, decides nothing, and it is not wrapped."""
    tree, recorder, found = _rewritten(
        source_of(
            "def ready(order):",
            "    return not (order.paid and order.packed)",
        ),
        "rewrite",
    )
    assert _unparsed(tree) == source_of(
        "def ready(order):",
        "    __path_coverage__(2)",
        "    __path_coverage__(1)",
        "    return not (__path_coverage__(0, order.paid) and order.packed)",
    )
    shape = found.shapes["k.py:2:27"]
    assert recorder.records == [
        Leaf((Outcome(shape, 0, False),), (Outcome(shape, 0, True),), True),
        Mark((Count("k.py:2:4"),)),
        Mark((Enter("k.py:1:0"),)),
    ]


def test_4a8c2e12():
    """Example: size, a match whose last case is case _, in rewrite mode.
    A match whose last pattern matches anything is never left with no case
    taken, so no record follows it to say none was."""
    source = SIZE_OF_N_OPENING + source_of(
        "        case _:",
        "            return 'some'",
    )
    tree, recorder, found = _rewritten(source, "rewrite")
    assert _unparsed(tree) == (
        source_of(
            "def size(n):",
            "    __path_coverage__(6)",
            "    __path_coverage__(5)",
        )
        + SIZE_FIRST_CASE_REWRITTEN
        + source_of(
            "        case _:",
            "            __path_coverage__(3)",
            "            __path_coverage__(2)",
            "            return 'some'",
        )
    )
    shape = found.shapes["k.py:2:4"]
    assert recorder.records == [
        Mark((Reach("k.py:4:12"),)),
        Mark((Matched(shape, 0, ()),)),
        Mark((Reach("k.py:6:12"),)),
        Mark((Matched(shape, 1, (0,)),)),
        Mark((Opened(shape),)),
        Mark((Count("k.py:2:4"),)),
        Mark((Enter("k.py:1:0"),)),
    ]


def test_4a8c2e13():
    """Example: todo, whose body starts with ..., then with order.check(),
    in rewrite mode.
    A first statement that is an expression but no string constant is no
    docstring, so the record of the call's entry goes before it: before the
    record counting order.check(); ..., running no code, is not counted."""
    expected = {
        "...": (
            source_of(
                "def todo(order):",
                "    __path_coverage__(2)",
                "    ...",
                "    __path_coverage__(1)",
                "    return __path_coverage__(0, order.paid) or order.free",
            ),
            [Count("k.py:3:4")],
        ),
        "order.check()": (
            source_of(
                "def todo(order):",
                "    __path_coverage__(3)",
                "    __path_coverage__(1)",
                "    order.check()",
                "    __path_coverage__(2)",
                "    return __path_coverage__(0, order.paid) or order.free",
            ),
            [Count("k.py:2:4"), Count("k.py:3:4")],
        ),
    }
    for first, (text, counts) in expected.items():
        tree, recorder, found = _rewritten(
            source_of(
                "def todo(order):",
                f"    {first}",
                "    return order.paid or order.free",
            ),
            "rewrite",
        )
        assert _unparsed(tree) == text
        shape = found.shapes["k.py:3:22"]
        assert recorder.records == [
            Leaf(
                (Outcome(shape, 0, False),), (Outcome(shape, 0, True),), False
            ),
            *(Mark((count,)) for count in counts),
            Mark((Enter("k.py:1:0"),)),
        ]


def test_4a8c2e01():
    """Example: if a and (b or c): if (x := p or q), in monitoring mode.
    The last operand of each and/or that is no and/or itself, c and q, is
    passed through a call that counts its outcome, keyed by the order it
    is met, inner and/ors first. b or c, the and's last operand, is an
    and/or, so it is not, and nothing else changes. c's truth is all the
    if tests, so its call gives back its truth; q's value is x's too, so
    its call gives back q itself."""
    tree, recorder, found = _rewritten(SOURCE)
    assert _unparsed(tree) == source_of(
        "def f(a, b, c, p, q):",
        "    if a and (b or __path_coverage__(0, c)):",
        "        if (x := (p or __path_coverage__(1, q))):",
        "            return x",
    )
    inner, outer = found.shapes["k.py:2:9"], found.shapes["k.py:3:19"]
    assert recorder.records == [
        Leaf((Outcome(inner, 2, False),), (Outcome(inner, 2, True),), True),
        Leaf((Outcome(outer, 1, False),), (Outcome(outer, 1, True),), False),
    ]


def test_4a8c2e02():
    """Example: q's call, given "" then "yes", from this frame.
    Each returns the value it is given, unchanged, and logs its leaf's
    outcome by its truth, from the frame that called it, by that frame's
    id and its code's."""
    _, recorder, found = _rewritten(SOURCE)
    outer = found.shapes["k.py:3:19"]
    assert [recorder.record(1, ""), recorder.record(1, "yes")] == ["", "yes"]
    assert recorder.evaluations.log == [
        (_here(), (Outcome(outer, 1, False),)),
        (_here(), (Outcome(outer, 1, True),)),
    ]


def test_4a8c2e03():
    """Example: if a if b else True, then a while on (0 and a) or b.
    Two leaves are wrapped too: one whose form fixes its outcome, 0, and
    one that is a conditional expression, the if's predicate, as Python
    compiles a literal, or a literal arm, to no test. A literal that is
    no leaf, eg the arm True or the 1 returned, is not wrapped."""
    tree, recorder, found = _rewritten(
        TERNARY_IF_OPENING + source_of("    while (0 and a) or b: break")
    )
    assert _unparsed(tree) == source_of(
        "def f(a, b):",
        "    if __path_coverage__(0, a if b else True):",
        "        return 1",
        "    while __path_coverage__(1, 0) and __path_coverage__(2, a)"
        " or __path_coverage__(3, b):",
        "        break",
    )
    predicate, values = found.shapes["k.py:2:4"], found.shapes["k.py:4:20"]
    assert [record.truthy for record in recorder.records] == [
        (Outcome(predicate, 0, True),),
        (Outcome(values, 0, True),),
        (Outcome(values, 1, True),),
        (Outcome(values, 2, True),),
    ]


class _Flag:
    """A truthy value counting each test of its truth."""

    def __init__(self):
        """Not yet tested."""
        self.tests = 0

    def __bool__(self):
        """True, counted."""
        self.tests += 1
        return True


def test_4a8c2e04():
    """Example: if a and (b or c), its c a value counting truth tests, run
    with the leaves wrapped.
    A leaf whose truth is all that is tested is tested once, as plain
    Python tests it: its call tests it, and gives back the truth for the
    if to test."""
    tree, recorder, _ = _rewritten(SOURCE)
    namespace = _ran(tree, recorder)
    c = _Flag()
    namespace["f"](True, False, c, 1, 2)
    assert c.tests == 1


def test_4a8c2e16():
    """Example: while queue: return 1, its queue a value counting truth
    tests, in rewrite mode.
    The while's test is tested once, as plain Python tests it: the call
    recording its passes tests it, and gives back the truth for the while
    to test."""
    tree, recorder, _ = _rewritten(
        source_of(
            "def drain(queue):",
            "    while queue:",
            "        return 1",
            "    return 0",
        ),
        "rewrite",
    )
    namespace = _ran(tree, recorder)
    queue = _Flag()
    assert namespace["drain"](queue) == 1
    assert queue.tests == 1


@pytest.mark.parametrize(
    ("body", "extra"),
    [
        (
            (
                "    if flag:",
                "        return 1",
                "    return 0",
            ),
            0,
        ),
        (
            (
                "    while flag:",
                "        return 1",
                "    return 0",
            ),
            0,
        ),
        (("    return 1 if flag else 0",), 0),
        (("    return [1 for each in [flag] if each]",), 0),
        (
            (
                "    match 1:",
                "        case 1 if flag:",
                "            return 1",
                "    return 0",
            ),
            0,
        ),
        (
            (
                "    if not flag:",
                "        return 0",
                "    return 1",
            ),
            0,
        ),
        (("    return any(each for each in [flag])",), 0),
        (("    return all(each for each in [flag])",), 0),
        (
            (
                "    if flag or 0:",
                "        return 1",
                "    return 0",
            ),
            0,
        ),
        (
            (
                "    if (seen := flag):",
                "        return seen",
                "    return 0",
            ),
            0,
        ),
        (("    return any(each or 0 for each in [flag])",), 1),
        (("    return any(each and 1 for each in [flag])",), 1),
        (("    return flag or 0",), 1),
    ],
    ids=[
        "if",
        "while",
        "ternary",
        "filter",
        "guard",
        "not",
        "any",
        "all",
        "if-or",
        "walrus",
        "any-or",
        "any-and",
        "value",
    ],
)
def test_4a8c2e17(body, extra):
    """Example: f, testing the truth of flag, a value counting truth
    tests, as a leaf in each place a leaf can be, run plain and run in
    rewrite mode, where every leaf is wrapped. Its body is body.
    Where only its truth is used, the leaf is tested as often as plain
    Python tests it, as its call gives back the truth. Where its value is
    used, by an and/or, it is tested once more, as its call gives back the
    value for the and/or to test again: a limit docs/internals.md names."""
    source = source_of("def f(flag):", *body)
    tree, recorder, _ = _rewritten(source, "rewrite")
    wrapped, plain = _Flag(), _Flag()
    _ran(tree, recorder)["f"](wrapped)
    namespace = {}
    exec(  # noqa: S102 - the plain run is the reference
        compile(source, "k.py", "exec"), namespace
    )
    namespace["f"](plain)
    assert recorder.records
    assert wrapped.tests == plain.tests + extra


def test_4a8c2e05():
    """Example: fee, a docstring, a for, an if of an and, two returns, in
    rewrite mode.
    Every leaf is wrapped; the for's iterable is wrapped, so it can give
    each pass. A record statement goes first in the body, after the
    docstring, giving the call's entry; one goes before each return,
    giving its reach, and before the for and the if, counting them. The
    and is the if's leaf, so its call is around theirs. Calls are keyed
    innermost first. Nothing else changes."""
    tree, recorder, found = _rewritten(FEE, "rewrite")
    assert _unparsed(tree) == source_of(
        "def fee(user, orders):",
        '    """The fee for user\'s orders."""',
        "    __path_coverage__(8)",
        "    __path_coverage__(6)",
        "    for order in __path_coverage__(4, orders):",
        "        __path_coverage__(5)",
        "        if __path_coverage__(2, __path_coverage__(0, user.member)"
        " and __path_coverage__(1, order.paid)):",
        "            __path_coverage__(3)",
        "            return 5",
        "    __path_coverage__(7)",
        "    return 10",
    )
    both, predicate = found.shapes["k.py:4:23"], found.shapes["k.py:4:8"]
    assert recorder.records == [
        Leaf((Outcome(both, 0, False),), (Outcome(both, 0, True),), True),
        Leaf((Outcome(both, 1, False),), (Outcome(both, 1, True),), True),
        Leaf(
            (Outcome(predicate, 0, False),),
            (Outcome(predicate, 0, True),),
            True,
        ),
        Mark((Reach("k.py:5:12"),)),
        Items((Pass("k.py:3:4"),), (Exhausted("k.py:3:4"),)),
        Mark((Count("k.py:4:8"),)),
        Mark((Count("k.py:3:4"),)),
        Mark((Reach("k.py:6:4"),)),
        Mark((Enter("k.py:1:0"),)),
    ]


def test_4a8c2e06():
    """Example: fee's iterable's call given two orders, then iterated, from
    this frame.
    It gives each item in turn, logging a pass before each and the loop's
    end once they are all given, by the key of the frame that called it,
    where the loop runs."""
    _, recorder, _ = _rewritten(FEE, "rewrite")
    assert list(recorder.record(4, ["o1", "o2"])) == ["o1", "o2"]
    passed, exhausted = (Pass("k.py:3:4"),), (Exhausted("k.py:3:4"),)
    assert recorder.evaluations.log == [
        (_here(), passed),
        (_here(), passed),
        (_here(), exhausted),
    ]


SIZE = source_of(
    "def size(n, big):",
    "    match n:",
    "        case 0:",
    "            return 'none'",
    "        case 1 if big:",
    "            return 'one'",
    "    return 'many'",
)


def test_4a8c2e08():
    """Example: size's match, a case with no guard, one with a guard, and
    no case matching anything, in rewrite mode.
    The subject is wrapped, so the match is opened as it starts trying
    its cases. A record statement first in a case's body says its pattern
    matched; a guard's record says so before its outcome, as the guard
    runs only once its pattern matched. A record statement after the
    match says no case was taken, when it is reached that way."""
    tree, recorder, found = _rewritten(SIZE, "rewrite")
    assert _unparsed(tree) == (
        source_of(
            "def size(n, big):",
            "    __path_coverage__(8)",
            "    __path_coverage__(5)",
        )
        + SIZE_FIRST_CASE_REWRITTEN
        + source_of(
            "        case 1 if __path_coverage__(2, big):",
            "            __path_coverage__(3)",
            "            return 'one'",
            "    __path_coverage__(6)",
            "    __path_coverage__(7)",
            "    return 'many'",
        )
    )
    shape = found.shapes["k.py:2:4"]
    matched = Matched(shape, 1, (0,))
    assert recorder.records[1:3] + recorder.records[4:7] == [
        Mark((Matched(shape, 0, ()),)),
        Leaf(
            (matched, Outcome(shape, 2, False)),
            (matched, Outcome(shape, 2, True)),
            True,
        ),
        Mark((Opened(shape),)),
        Mark((Count("k.py:2:4"),)),
        Mark((Unmatched(shape, (0, 1)),)),
    ]


def test_4a8c2e09():
    """Example: the subject's record given 3, from this frame.
    It gives back the subject unchanged, having opened the match."""
    _, recorder, found = _rewritten(SIZE, "rewrite")
    assert recorder.record(4, 3) == 3
    assert recorder.evaluations.log == [
        (_here(), (Opened(found.shapes["k.py:2:4"]),))
    ]


LATE = source_of(
    "def late(orders):",
    "    return any(o.late for o in orders)",
)


def test_4a8c2e14():
    """Example: return any(overdue(o) for o in pending(orders) if
    is_open(o)), in rewrite mode.
    A call as the block call's element is wrapped giving each answer, and
    a call as its first iterable is wrapped beginning it and giving each
    item, as any other element and iterable are. A call as its filter is
    no part of the block call, so is wrapped only as a leaf."""
    source = source_of(
        "def late(orders):",
        "    return any(overdue(o) for o in pending(orders) if is_open(o))",
    )
    tree, recorder, found = _rewritten(source, "rewrite")
    assert _unparsed(tree) == source_of(
        "def late(orders):",
        "    __path_coverage__(5)",
        "    __path_coverage__(4)",
        "    return __path_coverage__(3, any((__path_coverage__(2, overdue(o))"
        " for o in __path_coverage__(0, pending(orders))"
        " if __path_coverage__(1, is_open(o)))))",
    )
    shape = found.shapes["k.py:2:11"]
    blocks = [recorder.records[0], *recorder.records[2:4]]
    assert (blocks, type(recorder.records[1])) == (
        [Mark((Begin(shape),)), BlockAnswer(shape), Mark((End(shape),))],
        Leaf,
    )


def test_4a8c2e15():
    """Example: pending, a generator expression of fetch(o) calls, then
    sum(price(o) for o in pending), in rewrite mode.
    A call in a generator expression that no block call holds is part of
    no block call, so takes no record of one. That holds whether the
    generator expression is held by no call or by a call of a builtin
    that is no block call, eg sum."""
    source = source_of(
        "def total(orders):",
        "    pending = (fetch(o) for o in orders)",
        "    return sum(price(o) for o in pending)",
    )
    tree, recorder, _ = _rewritten(source, "rewrite")
    assert (
        _unparsed(tree),
        [type(record) for record in recorder.records],
    ) == (
        source_of(
            "def total(orders):",
            "    __path_coverage__(2)",
            "    __path_coverage__(0)",
            "    pending = (fetch(o) for o in orders)",
            "    __path_coverage__(1)",
            "    return sum((price(o) for o in pending))",
        ),
        [Mark, Mark, Mark],
    )


def test_4a8c2e0a():
    """Example: return any(o.late for o in orders), in rewrite mode.
    The call is wrapped, ending the block call once it gives its answer.
    Its first iterable, run in the caller's frame, is wrapped so it begins
    the block call; and its element is wrapped, giving each item and its
    answer."""
    tree, recorder, found = _rewritten(LATE, "rewrite")
    assert _unparsed(tree) == source_of(
        "def late(orders):",
        "    __path_coverage__(4)",
        "    __path_coverage__(3)",
        "    return __path_coverage__(2, any((__path_coverage__(1, o.late)"
        " for o in __path_coverage__(0, orders))))",
    )
    shape = found.shapes["k.py:2:11"]
    assert recorder.records[:3] == [
        Mark((Begin(shape),)),
        BlockAnswer(shape),
        Mark((End(shape),)),
    ]


def test_4a8c2e0b():
    """Example: late's records run from this frame as its rewrite runs
    them, on two orders, the first late: its generator is resumed from
    here once, as any(...) would, giving its answer, which stops it.
    Every action is logged by the caller's frame: the begin by the
    iterable's, made there; each item and its answer by the frame that
    resumed the generator; and the end by the call's."""
    _, recorder, found = _rewritten(LATE, "rewrite")
    items = recorder.record(
        0, [SimpleNamespace(late=True), SimpleNamespace(late=False)]
    )
    answers = (recorder.record(1, order.late) for order in items)
    assert recorder.record(2, next(answers)) is True
    shape = found.shapes["k.py:2:11"]
    assert recorder.evaluations.log == [
        (_here(), (Begin(shape),)),
        (_here(), (Item(shape), Answer(shape, True))),
        (_here(), (End(shape),)),
    ]


def test_4a8c2e0c():
    """Example: paid, then first_paid, in rewrite mode, measuring only paid.
    Code on no kept line gets no record: first_paid runs as plain Python,
    no entry, no reach and no pass of its loop recorded."""
    source = FIRST_PAID_OPENING + source_of("    return None")
    found = source_map.Source(
        File.of("k.py", source, scopes.named(source, "paid"))
    )
    recorder = inserted_records.Recorder(Evaluations())
    tree = inserted_records.rewrite(
        ast.parse(source), found, recorder, "rewrite"
    )
    assert (
        ast.unparse(tree).split("\n\n")[1]
        == ast.unparse(ast.parse(source)).split("\n\n")[1]
    )


def test_4a8c2e0d():
    """Example: a stub, ship, its body ..., and pending, which makes a
    generator expression for later and one for tuple(...), in rewrite mode.
    An entry's record statement goes first in a body that starts with no
    docstring; a generator expression in no block call takes no block's
    records."""
    source = source_of(
        "def ship(order):",
        "    ...",
        "",
        "def pending(orders):",
        "    later = (o for o in orders)",
        "    return tuple(o.id for o in later)",
    )
    tree, recorder, _ = _rewritten(source, "rewrite")
    assert _unparsed(tree) == source_of(
        "def ship(order):",
        "    __path_coverage__(0)",
        "    ...",
        "",
        "def pending(orders):",
        "    __path_coverage__(3)",
        "    __path_coverage__(1)",
        "    later = (o for o in orders)",
        "    __path_coverage__(2)",
        "    return tuple((o.id for o in later))",
    )
    assert recorder.records == [
        Mark((Enter("k.py:1:0"),)),
        Mark((Count("k.py:5:4"),)),
        Mark((Reach("k.py:6:4"),)),
        Mark((Enter("k.py:4:0"),)),
    ]


def _raised_at(tree, recorder):
    """The line of fee's frame in the traceback of fee(None, [order]),
    compiled from tree, its records calling recorder: it raises, as a
    None user has no member."""
    namespace = _ran(tree, recorder)
    try:
        namespace["fee"](None, [SimpleNamespace(paid=True)])
    except AttributeError as error:
        return error.__traceback__.tb_next.tb_lineno


def test_4a8c2e0e():
    """Example: fee, in rewrite mode, called with no user, so its if
    raises.
    Each inserted node takes the location of the node it wraps or is
    placed by, so the traceback names the line plain Python names."""
    tree, recorder, _ = _rewritten(FEE, "rewrite")
    plain = ast.parse(FEE)
    assert _raised_at(tree, recorder) == _raised_at(plain, recorder) == 4


def test_4a8c2e0f():
    """Example: drain, a while, in rewrite mode, run on a queue of two
    truthy items, then on an empty one.
    A while's test is wrapped so each run of it starts a pass or ends the
    loop, and counts the while, as each run of its test runs its line;
    every other statement's record goes before it. Each way that a call
    takes is one the method machine lists as possible."""
    tree, recorder, _ = _rewritten(DRAIN, "rewrite")
    assert _unparsed(tree) == source_of(
        "def drain(queue, limit):",
        "    __path_coverage__(8)",
        "    __path_coverage__(6)",
        "    taken = 0",
        "    while __path_coverage__(4, __path_coverage__(0, queue)"
        " and __path_coverage__(1, taken < limit)):",
        "        __path_coverage__(5)",
        "        if __path_coverage__(2, queue.pop()):",
        "            __path_coverage__(3)",
        "            taken += 1",
        "    __path_coverage__(7)",
        "    return taken",
    )
    namespace = _ran(tree, recorder)
    evaluations = recorder.evaluations
    drain = source_map.Source(File.whole("k.py", DRAIN))
    evaluations.loops.update(drain.loops)
    evaluations.repeats.update(drain.repeats)
    assert [namespace["drain"]([1, 2], 5), namespace["drain"]([], 5)] == [2, 0]
    evaluations.flush()
    evaluations.close()
    possible = method_machine.ways(File.whole("k.py", DRAIN), loops=True)[
        "k.py:1:0"
    ]["possible"]
    taken = [
        witnessed
        for way in evaluations.ways["k.py:1:0"]
        for witnessed in method_machine.witnessed(way, loops=True)
    ]
    assert sorted(taken) == [
        (
            ("k.py:3:16", (False, None)),
            ("k.py:3:4", ("0 items",)),
            ("k.py:6:4",),
        ),
        (
            ("k.py:3:16", (True, True)),
            ("k.py:3:4", ("1+ items",)),
            ("k.py:4:8", (True,)),
            ("k.py:6:4",),
        ),
    ]
    assert set(taken) <= set(possible)


def test_4a8c2e07():
    """Example: fee's entry's record statement, called from this frame.
    It logs the entry by this frame's key and gives back nothing."""
    _, recorder, _ = _rewritten(FEE, "rewrite")
    assert recorder.record(8) is None
    assert recorder.evaluations.log == [(_here(), (Enter("k.py:1:0"),))]


def test_4a8c2e10():
    """Example: while (a or b) if c else d, in rewrite mode.
    A leaf in a conditional expression's arm is tested as that expression
    is: the while tests only its truth, so a's and b's calls give back
    their truth, as c's does, c being the expression's own test."""
    _, recorder, _ = _rewritten(
        source_of(
            "def f(a, b, c, d):",
            "    while (a or b) if c else d: break",
        ),
        "rewrite",
    )
    leaves = [
        record
        for record in recorder.records
        if isinstance(record, Leaf) and isinstance(record.truthy[0], Outcome)
    ]
    assert [leaf.tested for leaf in leaves] == [True, True, True]


def test_4a8c2e18():
    """Example: a for's iterable's record, of the loop named k.py:2:4,
    given the skus a and b.
    It gives the iterable's items in order, logging a pass for each one
    given, then the end once there is none."""
    evaluations = Evaluations()
    loop = Items((Pass("k.py:2:4"),), (Exhausted("k.py:2:4"),))
    items = list(
        itertools.islice(
            loop.logged(evaluations, sys._getframe(), ["a", "b"]), 3
        )
    )
    assert (items, [actions for _, actions in evaluations.log]) == (
        ["a", "b"],
        [
            (Pass("k.py:2:4"),),
            (Pass("k.py:2:4"),),
            (Exhausted("k.py:2:4"),),
        ],
    )
