import itertools

import pytest

from path_coverage import (
    inserted_records,
    method_machine,
    monitor,
    rewrite,
    scopes,
)
from path_coverage.evaluations import Evaluations
from path_coverage.source_file import File
from sources import (
    BACKOFFS_LOOP,
    RESTOCK,
    SAVE,
    SHIP_ASSERTED,
    SHIP_EXPRESS,
    SIZE,
    TOTAL,
    source_of,
)


# The steps of a parse whose try's body opens with if not text: raise,
# on lines 3 and 4, taken by an empty text.
EMPTY_TEXT_RAISED = (("k.py:3:8", (True,)), ("k.py:4:12",))


def _caught_os_error(head, *body):
    """Source of the def head whose try runs body, its lines, its handler
    of OSError returning 0, then a return of 2."""
    return source_of(
        head,
        "    try:",
        *(f"        {line}" for line in body),
        "    except OSError:",
        "        return 0",
        "    return 2",
    )


def _raised_through(head, *clause):
    """Source of the def head whose try holds a try raising KeyError when
    strict, then clause, the inner try's own clause, as its lines; the
    outer try's handler of KeyError returns 0, else 1 is returned."""
    return source_of(
        head,
        "    try:",
        "        try:",
        "            if strict:",
        "                raise KeyError('k')",
        *(f"        {line}" for line in clause),
        "    except KeyError:",
        "        return 0",
        "    return 1",
    )


def _paths(source, **options):
    """method_machine.paths of source, as the file k.py, with options."""
    return method_machine.paths(File.whole("k.py", source), **options)


def test_5b1f3c01():
    """Example: label, an if whose arm returns a conditional expression,
    then a return.
    A method's machine is walked step by step, each step doing what
    Python does: the return in the if's arm ends the method, after the
    conditional expression in its value, so no path goes on to the last
    return. Each path is its steps, as Evaluations.ways has a way."""
    source = source_of(
        "def label(token, upper):",
        "    if token.keyword:",
        "        return 'k' if upper else 'kw'",
        "    return 'name'",
    )
    assert _paths(source) == {
        "k.py:1:0": [
            (("k.py:2:4", (True,)), ("k.py:3:19", (True,))),
            (("k.py:2:4", (True,)), ("k.py:3:19", (False,))),
            (("k.py:2:4", (False,)), ("k.py:4:4",)),
        ]
    }


def test_5b1f3c02():
    """Example: fare assigns a conditional expression, then has an
    if whose test is an or, its arm returning, then a return.
    A decision in any statement is a step. A decision in an if's test is
    decided first, so steps before the if, and the if then takes only the
    arm its value gives: true for the or's first two paths, false for its
    last."""
    source = source_of(
        "def fare(age, peak):",
        "    price = 1200 if peak else 800",
        "    if age < 16 or age >= 65:",
        "        return price // 2",
        "    return price",
    )
    ways = [
        (
            ("k.py:2:17", (peak,)),
            ("k.py:3:16", either),
            ("k.py:3:4", (taken,)),
            ("k.py:4:8",) if taken else ("k.py:5:4",),
        )
        for peak in (True, False)
        for either, taken in (
            ((True, None), True),
            ((False, True), True),
            ((False, False), False),
        )
    ]
    assert _paths(source) == {"k.py:1:0": ways}


def test_5b1f3c03():
    """Example: parse, a try whose body raises ValueError when text is
    empty, its handler of ValueError raising again when strict, then a
    return.
    A raise in a try's body goes on to the handler catching it; a raise
    that no try in the method catches ends the method, as the handler's own
    is outside the try's body. int's call can raise too, so the handler
    can run in its place."""
    source = source_of(
        "def parse(text, strict):",
        "    try:",
        "        if not text:",
        "            raise ValueError('empty')",
        "        value = int(text)",
        "    except ValueError:",
        "        if strict:",
        "            raise",
        "        value = 0",
        "    return value",
    )
    assert _paths(source) == {
        "k.py:1:0": [
            (*EMPTY_TEXT_RAISED, ("k.py:7:8", (True,)), ("k.py:8:12",)),
            (*EMPTY_TEXT_RAISED, ("k.py:7:8", (False,)), ("k.py:10:4",)),
            (("k.py:3:8", (False,)), ("k.py:10:4",)),
            (("k.py:3:8", (False,)), ("k.py:7:8", (True,)), ("k.py:8:12",)),
            (("k.py:3:8", (False,)), ("k.py:7:8", (False,)), ("k.py:10:4",)),
        ]
    }


def test_5b1f3c04():
    """Example: find, a try raising KeyError when sku is not in stock, else
    ShopError when strict, else returning, its handlers of ValueError and
    of LookupError each returning.
    A raise goes on to the first handler naming its class, or a builtin
    class it is a subclass of: KeyError is a LookupError, not a
    ValueError. A class that is no builtin, ShopError, is caught by no
    handler naming another, so ends the method. The in test and the
    subscript can raise too, so either handler can run. Either runs in the
    if's place, as it steps once decided, and after the return's row, as it
    steps before its value runs; the if on strict, a name, cannot raise."""
    source = source_of(
        "def find(stock, sku, strict):",
        "    try:",
        "        if sku not in stock:",
        "            raise KeyError(sku)",
        "        if strict:",
        "            raise ShopError(sku)",
        "        return stock[sku]",
        "    except ValueError:",
        "        return -1",
        "    except LookupError:",
        "        return 0",
    )
    assert _paths(source) == {
        "k.py:1:0": [
            (("k.py:3:8", (True,)), ("k.py:4:12",), ("k.py:11:8",)),
            (("k.py:9:8",),),
            (("k.py:11:8",),),
            (("k.py:3:8", (False,)), ("k.py:5:8", (True,)), ("k.py:6:12",)),
            (("k.py:3:8", (False,)), ("k.py:5:8", (False,)), ("k.py:7:8",)),
            (
                ("k.py:3:8", (False,)),
                ("k.py:5:8", (False,)),
                ("k.py:7:8",),
                ("k.py:9:8",),
            ),
            (
                ("k.py:3:8", (False,)),
                ("k.py:5:8", (False,)),
                ("k.py:7:8",),
                ("k.py:11:8",),
            ),
        ]
    }


def _strict_try(head, raised, handlers):
    """Source of the def head whose try runs the raised statement when
    strict, else returns 1, then handlers: for which handler a raise
    reaches."""
    return (
        source_of(
            head,
            "    try:",
            "        if strict:",
            f"            {raised}",
            "        return 1",
        )
        + handlers
    )


def _strict_try_paths(*handled):
    """The paths of a _strict_try source: strict raising then taking the
    handled steps, the catching handler's return or none, else returning 1."""
    return {
        "k.py:1:0": [
            (("k.py:3:8", (True,)), ("k.py:4:12",), *handled),
            (("k.py:3:8", (False,)), ("k.py:5:8",)),
        ]
    }


def test_5b1f3c05():
    """Example: load, a try raising ShopError when strict, else returning,
    its handler a bare except, returning.
    A bare except catches every raise, of any class."""
    source = _strict_try(
        "def load(path, strict):",
        "raise ShopError(path)",
        source_of("    except:", "        return 0"),
    )
    assert _paths(source) == _strict_try_paths(("k.py:7:8",))


def test_5b1f3c06():
    """Example: price, a try raising KeyError when strict, else returning,
    its handler of ValueError or LookupError, returning.
    A handler of a tuple of classes catches a raise any one of them
    catches: KeyError is a LookupError."""
    handlers = source_of(
        "    except (ValueError, LookupError):", "        return 0"
    )
    source = _strict_try(
        "def price(order, strict):", "raise KeyError(order)", handlers
    )
    assert _paths(source) == _strict_try_paths(("k.py:7:8",))


def test_5b1f3c07():
    """Example: stock, a try raising KeyError when strict, its handler of
    LookupError returning, its else returning 9 for a count over 9, then
    a return.
    A try's else runs after its body, only when the body raised nothing;
    the subscript can raise, so the handler can run in its place."""
    source = source_of(
        "def stock(shelf, sku, strict):",
        "    try:",
        "        if strict:",
        "            raise KeyError(sku)",
        "        count = shelf[sku]",
        "    except LookupError:",
        "        return 0",
        "    else:",
        "        if count > 9:",
        "            return 9",
        "    return count",
    )
    assert _paths(source) == {
        "k.py:1:0": [
            (("k.py:3:8", (True,)), ("k.py:4:12",), ("k.py:7:8",)),
            (("k.py:3:8", (False,)), ("k.py:9:8", (True,)), ("k.py:10:12",)),
            (("k.py:3:8", (False,)), ("k.py:9:8", (False,)), ("k.py:11:4",)),
            (("k.py:3:8", (False,)), ("k.py:7:8",)),
        ]
    }


def test_5b1f3c08():
    """Example: save, a try raising KeyError when strict, else returning
    when there is a record, its finally flushing a dirty db, then a
    return.
    A try's finally runs on each way out of its body, then goes on out
    that way: after the raise, ending the method, as nothing catches it;
    after the return, ending it; else on to the last return."""
    source = source_of(
        "def save(db, record, strict):",
        "    try:",
        "        if strict:",
        "            raise KeyError(record)",
        "        if record:",
        "            return db.add(record)",
        "    finally:",
        "        if db.dirty:",
        "            db.flush()",
        "    return 0",
    )
    flushed = [("k.py:8:8", (True,)), ("k.py:8:8", (False,))]
    assert _paths(source) == {
        "k.py:1:0": [
            *[
                (("k.py:3:8", (True,)), ("k.py:4:12",), each)
                for each in flushed
            ],
            *[
                (
                    ("k.py:3:8", (False,)),
                    ("k.py:5:8", (True,)),
                    ("k.py:6:12",),
                    each,
                )
                for each in flushed
            ],
            *[
                (
                    ("k.py:3:8", (False,)),
                    ("k.py:5:8", (False,)),
                    each,
                    ("k.py:10:4",),
                )
                for each in flushed
            ],
        ]
    }


def test_5b1f3c09():
    """Example: size, a match of three cases, each returning, the last
    guarded, then a return.
    A case's body runs on the paths that pick it: those whose last leaf
    reached, its pattern's or its guard's, is the case's and true. A path
    picking no case, its guard false, goes on after the match."""
    # SIZE, its wildcard case made a return after the match.
    source = SIZE.removesuffix(
        source_of("        case _:", "            return 'medium'")
    ) + source_of("    return 'medium'")
    assert _paths(source) == {
        "k.py:1:0": [
            (("k.py:2:4", (True, None, None, None)), ("k.py:4:12",)),
            (("k.py:2:4", (False, True, None, None)), ("k.py:6:12",)),
            (("k.py:2:4", (False, False, True, True)), ("k.py:8:12",)),
            (("k.py:2:4", (False, False, True, False)), ("k.py:9:4",)),
        ]
    }


def test_5b1f3c0a():
    """Example: read, a with whose body raises when strict, then a return
    of a conditional expression.
    A with's body runs as any block does: its raise ends the method."""
    source = source_of(
        "def read(path, strict):",
        "    with open(path) as file:",
        "        if strict:",
        "            raise ValueError(path)",
        "        text = file.read()",
        "    return text if text else None",
    )
    assert _paths(source) == {
        "k.py:1:0": [
            (("k.py:3:8", (True,)), ("k.py:4:12",)),
            (("k.py:3:8", (False,)), ("k.py:6:16", (True,))),
            (("k.py:3:8", (False,)), ("k.py:6:16", (False,))),
        ]
    }


def test_5b1f3c0b():
    """Example: pricer, defining a function, a class and a lambda, each
    holding a conditional expression, then returning one of its own.
    A nested def, class or lambda runs in a frame of its own, so its
    decisions are no steps of the method defining it; a nested def has a
    machine of its own."""
    source = source_of(
        "def pricer(rate, member):",
        "    def apply(total):",
        "        return total * rate if member else total",
        "    class Plan:",
        "        LEVEL = 2 if member else 1",
        "    discount = lambda total: total - 1 if total else 0",
        "    return apply if rate else discount",
    )
    assert _paths(source) == {
        "k.py:1:0": [(("k.py:7:17", (True,)),), (("k.py:7:17", (False,)),)],
        "k.py:2:4": [(("k.py:3:28", (True,)),), (("k.py:3:28", (False,)),)],
    }


def test_5b1f3c0c():
    """Example: save, an if on dry_run whose arm returns, then an if on
    not dry_run, then a return.
    The dry run knows what each step has given a stable name, a
    parameter used only as a leaf, as stable_names finds it: a path giving
    one both outcomes is impossible, listed apart from the possible ones.
    dry_run is false at 2:4, so not dry_run cannot be false at 6:4."""
    assert method_machine.ways(File.whole("k.py", SAVE)) == {
        "k.py:1:0": {
            "possible": [
                (("k.py:2:4", (True,)), ("k.py:4:8",)),
                (("k.py:2:4", (False,)), ("k.py:6:4", (True,)), ("k.py:8:4",)),
            ],
            "impossible": [
                (("k.py:2:4", (False,)), ("k.py:6:4", (False,)), ("k.py:8:4",)),
            ],
        }
    }


def test_5b1f3c42():
    """Example: ship, an if on quick or not order.held whose arm returns,
    then a return.
    not order.held reads no stable name, as order.held is no name, so no
    path of the or is impossible."""
    source = source_of(
        "def ship(order, quick):",
        "    if quick or not order.held:",
        "        return None",
        "    return order",
    )
    left = [
        (("k.py:2:13", each), ("k.py:2:4", (True,)), ("k.py:3:8",))
        for each in ((True, None), (False, True))
    ]
    on = (("k.py:2:13", (False, False)), ("k.py:2:4", (False,)), ("k.py:4:4",))
    assert method_machine.ways(File.whole("k.py", source)) == {
        "k.py:1:0": {"possible": [*left, on], "impossible": []}
    }


def test_5b1f3c0d():
    """Example: ship, an if on quick or dry_run or order.held whose arm
    returns, then an if on not dry_run, then a return.
    order.held reads no stable name, so gives nothing; a path not reaching
    a leaf, dry_run when quick, gives its name nothing either. Only the
    or's last path, dry_run false, then not dry_run false, is
    impossible."""
    source = source_of(
        "def ship(order, dry_run, quick):",
        "    if quick or dry_run or order.held:",
        "        return None",
        "    if not dry_run:",
        "        order.send()",
        "    return order",
    )
    taking = ((True, None, None), (False, True, None), (False, False, True))
    left = [
        (("k.py:2:13", each), ("k.py:2:4", (True,)), ("k.py:3:8",))
        for each in taking
    ]
    on = (("k.py:2:13", (False, False, False)), ("k.py:2:4", (False,)))
    assert method_machine.ways(File.whole("k.py", source)) == {
        "k.py:1:0": {
            "possible": [*left, (*on, ("k.py:4:4", (True,)), ("k.py:6:4",))],
            "impossible": [(*on, ("k.py:4:4", (False,)), ("k.py:6:4",))],
        }
    }


def _return_then_decided_paths(decision):
    """The paths of k.py's def on line 1 whose return, on line 2, steps
    first, then its one decision steps true or false."""
    return {
        "k.py:1:0": [
            (("k.py:2:4",), (decision, (True,))),
            (("k.py:2:4",), (decision, (False,))),
        ]
    }


def test_5b1f3c10():
    """Example: paid, returning the sum over a generator expression whose
    iterable is an or, its filter order.paid.
    A statement that is a row steps where it starts, before the decisions
    in it. A generator expression runs in a frame of its own, but for its
    first iterable, run where it is written: the or is a step of the
    method, the filter is not. The or's value is iterated, its truth
    tested by no branch, so fallback is no leaf of it."""
    source = source_of(
        "def paid(orders, fallback):",
        "    return sum(1 for order in (orders or fallback) if order.paid)",
    )
    assert _paths(source) == _return_then_decided_paths("k.py:2:38")


def test_5b1f3c11():
    """Example: one, a conditional expression whose test is an or; two, an
    and whose last operand is a conditional expression. three is a
    conditional expression whose else is an and; four an or whose first
    operand calls f on a conditional expression.
    A decision inside a leaf of another is decided first, so steps
    before it, on each path of the other reaching that leaf. One that is
    the whole leaf steps only on its paths whose value the leaf's outcome
    allows, any when its value is not known, as for two's arms. An and in
    a conditional expression's arm is part of its decision, so no step of
    its own."""
    source = source_of(
        "def one(truth, a, b):",
        "    while truth if a or b else None: break",
        "def two(a, b):",
        "    while a and (1 if b else 2): break",
        "def three(x, c, a, b):",
        "    while x if c else (a and b): break",
        "def four(f, x, c, y, z):",
        "    while f(x if c else y) or z: break",
    )
    either = ((True,), (False,))
    assert _paths(source) == {
        "k.py:1:0": [
            (("k.py:2:21", (True, None)), ("k.py:2:16", (True,))),
            (("k.py:2:21", (False, True)), ("k.py:2:16", (True,))),
            (("k.py:2:21", (False, False)), ("k.py:2:16", (False,))),
        ],
        "k.py:3:0": [
            *[
                (("k.py:4:19", arm), ("k.py:4:12", path))
                for path in ((True, True), (True, False))
                for arm in either
            ],
            (("k.py:4:12", (False, None)),),
        ],
        "k.py:5:0": [
            (("k.py:6:12", path),)
            for path in (
                (True, None, None),
                (False, True, True),
                (False, True, False),
                (False, False, None),
            )
        ],
        "k.py:7:0": [
            (("k.py:8:14", arm), ("k.py:8:27", path))
            for path in ((True, None), (False, True), (False, False))
            for arm in either
        ],
    }


def test_5b1f3c12():
    """Example: led, an or of an any, whose generator's element is an and,
    and of not xs.
    The any is the or's first leaf, so steps first, on the or's true path
    only its paths giving true, on each false path only those giving
    false. Its element is one of its leaves, but runs in the generator
    expression's frame, so its and takes no step here."""
    source = source_of(
        "def led(xs):",
        "    while any(x % 2 and x > 1 for x in xs) or not xs: break",
    )
    falsy = (("0 items", None), ("1 item", False), ("2+ items", False))
    assert _paths(source) == {
        "k.py:1:0": [
            *[
                (("k.py:2:10", path), ("k.py:2:43", (True, None)))
                for path in (("1 item", True), ("2+ items", True))
            ],
            *[
                (("k.py:2:10", path), ("k.py:2:43", (False, True)))
                for path in falsy
            ],
            *[
                (("k.py:2:10", path), ("k.py:2:43", (False, False)))
                for path in falsy
            ],
        ]
    }


def test_5b1f3c13():
    """Example: keep, returning a list comprehension with a filter.
    A comprehension's generator is a loop, a fork by its for keyword, as
    a for statement is: its filter steps only on its 1+ items path. A
    filter's decision is its test, which is also its one leaf: the
    decision is not inside its own leaf, so steps once there."""
    source = source_of("def keep(xs):", "    return [x for x in xs if x]")
    passes = ("k.py:2:14", ("1+ items",))
    assert _paths(source, loops=True) == {
        "k.py:1:0": [
            (("k.py:2:4",), ("k.py:2:14", ("0 items",))),
            (("k.py:2:4",), passes, ("k.py:2:26", (True,))),
            (("k.py:2:4",), passes, ("k.py:2:26", (False,))),
        ]
    }


def test_5b1f3c14():
    """Example: total, a for loop whose body holds an if, then a return.
    A loop is a fork, walked without iterating: on one path it runs no
    pass, its body in no step; on the other at least one, its body walked
    once, each of its body's ways a path of its own. The loop steps first,
    by its for keyword, with 0 items or 1+ items."""
    assert _paths(TOTAL, loops=True) == {
        "k.py:1:0": [
            (("k.py:3:4", ("0 items",)), ("k.py:6:4",)),
            (("k.py:3:4", ("1+ items",)), ("k.py:4:8", (True,)), ("k.py:6:4",)),
            (
                ("k.py:3:4", ("1+ items",)),
                ("k.py:4:8", (False,)),
                ("k.py:6:4",),
            ),
        ]
    }


def test_5b1f3c15():
    """Example: first_late, a for loop whose body breaks on a late order,
    else returns on a lost one, then a return.
    A break ends the loop: the rest of the body is skipped, and the path
    goes on after the loop."""
    source = source_of(
        "def first_late(orders):",
        "    found = None",
        "    for order in orders:",
        "        if order['late']:",
        "            found = order",
        "            break",
        "        if order['lost']:",
        "            return 'lost'",
        "    return found",
    )
    passes = ("k.py:3:4", ("1+ items",))
    assert _paths(source, loops=True) == {
        "k.py:1:0": [
            (("k.py:3:4", ("0 items",)), ("k.py:9:4",)),
            (passes, ("k.py:4:8", (True,)), ("k.py:9:4",)),
            (
                passes,
                ("k.py:4:8", (False,)),
                ("k.py:7:8", (True,)),
                ("k.py:8:12",),
            ),
            (
                passes,
                ("k.py:4:8", (False,)),
                ("k.py:7:8", (False,)),
                ("k.py:9:4",),
            ),
        ]
    }


def _loop_on_line_2_paths(after_no_pass, *pass_ways):
    """The paths, walked with loops on, of k.py's def on line 1 whose loop
    on line 2 runs no pass, then steps after_no_pass, or runs 1+ passes,
    then each of pass_ways' steps."""
    passes = ("k.py:2:4", ("1+ items",))
    return {
        "k.py:1:0": [
            (("k.py:2:4", ("0 items",)), after_no_pass),
            *[(passes, *way) for way in pass_ways],
        ]
    }


def test_5b1f3c16():
    """Example: find, a for loop whose body continues past another sku,
    else breaks on an open order, its else returning None, then a return.
    A loop's else runs when it ends without a break: after no pass, or
    after its body. A continue ends the pass, walked once, so goes on to
    the else; a break skips it."""
    source = source_of(
        "def find(orders, sku):",
        "    for order in orders:",
        "        if order['sku'] != sku:",
        "            continue",
        "        if order['open']:",
        "            break",
        "    else:",
        "        return None",
        "    return order",
    )
    assert _paths(source, loops=True) == _loop_on_line_2_paths(
        ("k.py:8:8",),
        (("k.py:3:8", (True,)), ("k.py:8:8",)),
        (("k.py:3:8", (False,)), ("k.py:5:8", (True,)), ("k.py:9:4",)),
        (("k.py:3:8", (False,)), ("k.py:5:8", (False,)), ("k.py:8:8",)),
    )


def test_5b1f3c17():
    """Example: drain, a for loop whose body is a try breaking on a done
    job, its finally writing to a log when there is one, then a return.
    A break out of a try runs its finally first, as a return or a raise
    does."""
    source = source_of(
        "def drain(queue, log):",
        "    for job in queue:",
        "        try:",
        "            if job.done:",
        "                break",
        "        finally:",
        "            if log:",
        "                log.write(job)",
        "    return queue",
    )
    assert _paths(source, loops=True) == _loop_on_line_2_paths(
        ("k.py:9:4",),
        *[
            (("k.py:4:12", (done,)), ("k.py:7:12", (logged,)), ("k.py:9:4",))
            for done in (True, False)
            for logged in (True, False)
        ],
    )


def test_5b1f3c18():
    """Example: drain, a while loop on queue whose body holds an if, then
    a return.
    A while loop is a fork as a for loop is, by its while keyword: entered
    or not. Its later tests, another pass or leaving, repeat that fork, so
    are no steps."""
    source = source_of(
        "def drain(queue):",
        "    while queue:",
        "        if queue.pop():",
        "            queue.log()",
        "    return queue",
    )
    assert _paths(source, loops=True) == _loop_on_line_2_paths(
        ("k.py:5:4",),
        (("k.py:3:8", (True,)), ("k.py:5:4",)),
        (("k.py:3:8", (False,)), ("k.py:5:4",)),
    )


def test_5b1f3c19():
    """Example: prices, returning a dict comprehension whose value is a
    conditional expression.
    A dict comprehension's key and value run on its 1+ items path, after
    its generators, so their decisions step there."""
    source = source_of(
        "def prices(items, member):",
        "    return {item: (5 if member else 10) for item in items}",
    )
    passes = ("k.py:2:40", ("1+ items",))
    assert _paths(source, loops=True) == {
        "k.py:1:0": [
            (("k.py:2:4",), ("k.py:2:40", ("0 items",))),
            (("k.py:2:4",), passes, ("k.py:2:21", (True,))),
            (("k.py:2:4",), passes, ("k.py:2:21", (False,))),
        ]
    }


def test_5b1f3c1a():
    """Example: total's ways, as calls take them: on paid, unpaid and paid
    orders, its for made 2+ passes, taking the if true and false; on none,
    0.
    A call witnesses each static path whose every choice it made, after
    the same earlier choices: its loop, made 1+ items, followed by each
    way a pass took, then the rest of the call's way."""
    paid, unpaid = (("k.py:4:8", (True,)),), (("k.py:4:8", (False,)),)
    passes = ("k.py:3:4", ("1+ items",))
    three = (
        ("k.py:3:4", ("2+ items",), frozenset({paid, unpaid})),
        ("k.py:6:4",),
    )
    none = (("k.py:3:4", ("0 items",), frozenset()), ("k.py:6:4",))
    assert [
        method_machine.witnessed(way, loops=True) for way in (three, none)
    ] == [
        {(passes, *paid, ("k.py:6:4",)), (passes, *unpaid, ("k.py:6:4",))},
        {(("k.py:3:4", ("0 items",)), ("k.py:6:4",))},
    ]


def test_5b1f3c61():
    """Example: one pass of a for over orders, holding a for over their
    lines, then one pass of that inner for, taking its if true.
    With loops on, a loop inside a pass's way is a fork of its own: the
    outer for's 1+ items, then the inner's, then the if's choice."""
    paid = (("k.py:4:12", (True,)),)
    inner = (("k.py:3:8", ("1 item",), frozenset({paid})),)
    way = (("k.py:2:4", ("1 item",), frozenset({inner})), ("k.py:6:4",))
    assert method_machine.witnessed(way, loops=True) == {
        (
            ("k.py:2:4", ("1+ items",)),
            ("k.py:3:8", ("1+ items",)),
            *paid,
            ("k.py:6:4",),
        ),
    }


def test_5b1f3c62():
    """Example: total, a for over load() inside a try catching OSError;
    check, a raise from wrap(ok) inside a try catching TypeError; fail, a
    raise of a conditional expression; grade, a match whose case falls
    through to an if.
    A loop's iterable can raise, as a cause can, so each goes to the
    handler, with loops as forks too, before its loop's step; the
    ValueError raised is no TypeError, so ends check. The exception raised
    runs its decisions. A case's body falling off its end goes on after the
    match."""
    sources = [
        _caught_os_error(
            "def total(load):",
            "for order in load():",
            "    if order:",
            "        return 1",
        ),
        source_of(
            "def check(ok, wrap):",
            "    try:",
            "        if not ok:",
            "            raise ValueError('bad') from wrap(ok)",
            "        return 1",
            "    except TypeError:",
            "        return 0",
        ),
        source_of(
            "def fail(strict):",
            "    raise ValueError if strict else TypeError",
        ),
        source_of(
            "def grade(score, bonus):",
            "    match score:",
            "        case 1:",
            "            score = 2",
            "    if bonus:",
            "        return score",
            "    return 0",
        ),
    ]
    assert [_paths(source)["k.py:1:0"] for source in sources] == [
        [
            (("k.py:4:12", (True,)), ("k.py:5:16",)),
            (("k.py:4:12", (False,)), ("k.py:8:4",)),
            (("k.py:7:8",),),
        ],
        [
            (("k.py:3:8", (True,)), ("k.py:4:12",)),
            (("k.py:3:8", (True,)), ("k.py:4:12",), ("k.py:7:8",)),
            (("k.py:3:8", (False,)), ("k.py:5:8",)),
        ],
        [(("k.py:2:21", (True,)),), (("k.py:2:21", (False,)),)],
        [
            (("k.py:2:4", (True,)), ("k.py:5:4", (True,)), ("k.py:6:8",)),
            (("k.py:2:4", (True,)), ("k.py:5:4", (False,)), ("k.py:7:4",)),
            (("k.py:2:4", (False,)), ("k.py:5:4", (True,)), ("k.py:6:8",)),
            (("k.py:2:4", (False,)), ("k.py:5:4", (False,)), ("k.py:7:4",)),
        ],
    ]
    assert _paths(sources[0], loops=True)["k.py:1:0"] == [
        (("k.py:3:8", ("0 items",)), ("k.py:8:4",)),
        (("k.py:3:8", ("1+ items",)), ("k.py:4:12", (True,)), ("k.py:5:16",)),
        (("k.py:3:8", ("1+ items",)), ("k.py:4:12", (False,)), ("k.py:8:4",)),
        (("k.py:7:8",),),
    ]


def test_5b1f3c63():
    """Example: inside a try, a match on load(). In a loop, a continue
    through a finally. A KeyError raised through an inner finally, then
    past an inner handler of ValueError, to an outer handler of KeyError.
    Inside a try, a nested def, then a generator expression over load().
    A raise goes out through each finally on its way, keeping its class,
    to the first handler catching it; a continue through the finally to
    the loop. A match's subject, a def's making and a generator's first
    iterable can raise with no raise written, so each goes to the
    handler."""
    sources = [
        _caught_os_error(
            "def size(load):",
            "match load():",
            "    case 1:",
            "        return 1",
        ),
        source_of(
            "def tally(xs, log):",
            "    for x in xs:",
            "        try:",
            "            if x:",
            "                continue",
            "        finally:",
            "            log.done = 1",
            "        if log:",
            "            return 1",
            "    return 0",
        ),
        _raised_through(
            "def fetch(strict, log):", "finally:", "    log.done = 1"
        ),
        _raised_through(
            "def fetch(strict):", "except ValueError:", "    return 2"
        ),
        source_of(
            "def wrap(fast):",
            "    try:",
            "        def inner():",
            "            return 1",
            "    except NameError:",
            "        return 0",
            "    return inner if fast else None",
        ),
        source_of(
            "def firsts(load, fast):",
            "    try:",
            "        found = (x for x in load())",
            "    except OSError:",
            "        return 0",
            "    return found if fast else None",
        ),
    ]
    assert [_paths(source)["k.py:1:0"] for source in sources] == [
        [
            (("k.py:3:8", (True,)), ("k.py:5:16",)),
            (("k.py:3:8", (False,)), ("k.py:8:4",)),
            (("k.py:7:8",),),
        ],
        [
            (("k.py:4:12", (True,)), ("k.py:10:4",)),
            (("k.py:4:12", (False,)), ("k.py:8:8", (True,)), ("k.py:9:12",)),
            (("k.py:4:12", (False,)), ("k.py:8:8", (False,)), ("k.py:10:4",)),
        ],
        [
            (("k.py:4:12", (True,)), ("k.py:5:16",), ("k.py:9:8",)),
            (("k.py:4:12", (False,)), ("k.py:10:4",)),
            (("k.py:4:12", (False,)), ("k.py:9:8",)),
        ],
        [
            (("k.py:4:12", (True,)), ("k.py:5:16",), ("k.py:9:8",)),
            (("k.py:4:12", (False,)), ("k.py:10:4",)),
        ],
        [
            (("k.py:7:17", (True,)),),
            (("k.py:7:17", (False,)),),
            (("k.py:6:8",),),
        ],
        [
            (("k.py:6:17", (True,)),),
            (("k.py:6:17", (False,)),),
            (("k.py:5:8",),),
        ],
    ]


def test_5b1f3c64():
    """Example: size, inside a try catching AttributeError, a match on
    kind, a plain name, its one case 1, then its one case Color.RED.
    A plain name and a literal pattern cannot raise, so the handler is
    never reached; Color.RED's lookup can, so it goes to the handler,
    before the match steps."""
    found = []
    for pattern in ("1", "Color.RED"):
        source = source_of(
            "def size(kind):",
            "    try:",
            "        match kind:",
            f"            case {pattern}:",
            "                return 1",
            "    except AttributeError:",
            "        return 0",
            "    return 2",
        )
        found.append(_paths(source)["k.py:1:0"])
    taken, missed = (
        (("k.py:3:8", (True,)), ("k.py:5:16",)),
        (("k.py:3:8", (False,)), ("k.py:8:4",)),
    )
    assert found == [[taken, missed], [taken, (("k.py:7:8",),), missed]]


def test_5b1f3c65():
    """Example: inside a try catching OSError, a list comprehension over
    load(), a conditional expression testing load(), a not of load(), and
    a conditional expression whose then arm is an or of plain names.
    A call raising inside a comprehension, a test or a not goes to the
    handler, before the conditional expression steps; names only read
    cannot raise, so an arm of them never reaches the handler."""
    sources = [
        _caught_os_error("def names(load):", "found = [x for x in load()]"),
        _caught_os_error("def size(load):", "found = 1 if load() else 0"),
        _caught_os_error("def empty(load):", "found = not load()"),
        _caught_os_error(
            "def pick(member, gold, silver):",
            "return (gold or silver) if member else 1",
        ),
    ]
    assert [_paths(source)["k.py:1:0"] for source in sources] == [
        [(("k.py:6:4",),), (("k.py:5:8",),)],
        [
            (("k.py:3:18", (True,)), ("k.py:6:4",)),
            (("k.py:5:8",),),
            (("k.py:3:18", (False,)), ("k.py:6:4",)),
        ],
        [(("k.py:6:4",),), (("k.py:5:8",),)],
        [
            (("k.py:3:32", (True, True)),),
            (("k.py:3:32", (True, False)),),
            (("k.py:3:32", (False, None)),),
        ],
    ]


def test_5b1f3c66():
    """Example: list comprehensions, loops off. Inside a try catching
    OSError, one whose element calls load, one whose second iterable
    does, one whose filter does. Outside, one whose second generator has
    a filter, and one whose element is a conditional expression after a
    filter.
    A call raising in any part of a comprehension goes to the handler.
    Each generator's filters step, and the element's decisions step only
    after a filter keeps the item."""
    sources = [
        _caught_os_error(
            "def labels(load, xs):", "found = [load(x) for x in xs]"
        ),
        _caught_os_error(
            "def flat(load, xs):", "found = [y for x in xs for y in load(x)]"
        ),
        _caught_os_error(
            "def kept(load, xs):", "found = [x for x in xs if load(x)]"
        ),
        source_of(
            "def cells(rows):",
            "    return [cell for row in rows for cell in row if cell]",
        ),
        source_of(
            "def prices(items, member):",
            "    return [(5 if member else 10) for item in items if item]",
        ),
    ]
    assert [_paths(source)["k.py:1:0"] for source in sources] == [
        [(("k.py:6:4",),), (("k.py:5:8",),)],
        [(("k.py:6:4",),), (("k.py:5:8",),)],
        [
            (("k.py:3:31", (True,)), ("k.py:6:4",)),
            (("k.py:5:8",),),
            (("k.py:3:31", (False,)), ("k.py:6:4",)),
        ],
        [
            (("k.py:2:4",), ("k.py:2:49", (True,))),
            (("k.py:2:4",), ("k.py:2:49", (False,))),
        ],
        [
            (("k.py:2:4",), ("k.py:2:52", (True,)), ("k.py:2:15", (True,))),
            (("k.py:2:4",), ("k.py:2:52", (True,)), ("k.py:2:15", (False,))),
            (("k.py:2:4",), ("k.py:2:52", (False,))),
        ],
    ]


def test_5b1f3c67():
    """Example: label, returning a dict whose key is a conditional
    expression.
    A dict's keys run as its values do, so a key's decisions step."""
    source = source_of(
        "def label(fast):",
        "    return {('quick' if fast else 'slow'): 1}",
    )
    assert _paths(source)["k.py:1:0"] == [
        (("k.py:2:21", (True,)),),
        (("k.py:2:21", (False,)),),
    ]


def test_5b1f3c1b():
    """Example: keep, returning a list comprehension whose filter is an
    and.
    A filter and the and that is its test are two decisions of one node:
    the and is the filter's whole leaf, so steps first, on each of the
    filter's paths only its paths giving that outcome."""
    source = source_of(
        "def keep(xs, strict):",
        "    return [x for x in xs if x and strict]",
    )
    entered = (("k.py:2:4",), ("k.py:2:14", ("1+ items",)))
    assert _paths(source, loops=True) == {
        "k.py:1:0": [
            (("k.py:2:4",), ("k.py:2:14", ("0 items",))),
            (*entered, ("k.py:2:31", (True, True)), ("k.py:2:26", (True,))),
            (*entered, ("k.py:2:31", (True, False)), ("k.py:2:26", (False,))),
            (*entered, ("k.py:2:31", (False, None)), ("k.py:2:26", (False,))),
        ]
    }


def test_5b1f3c1c():
    """Example: kept, a conditional expression whose then is a list
    comprehension with a filter, its else a name.
    Once its test is decided, a conditional expression steps, then runs
    the arm that it takes: the decisions in that arm step after it."""
    source = source_of(
        "def kept(items, strict):",
        "    return [item for item in items if item] if strict else items",
    )
    taken = (("k.py:2:44", (True,)), ("k.py:2:17", ("1+ items",)))
    assert _paths(source, loops=True) == {
        "k.py:1:0": [
            (("k.py:2:44", (True,)), ("k.py:2:17", ("0 items",))),
            (*taken, ("k.py:2:35", (True,))),
            (*taken, ("k.py:2:35", (False,))),
            (("k.py:2:44", (False,)),),
        ]
    }


def test_5b1f3c1d():
    """Example: report, VERBOSE read by an if, then refresh called, then
    VERBOSE read by a conditional expression.
    Only a parameter can be stable: VERBOSE is a global, which a call
    between the reads can rebind, so no path is impossible."""
    source = source_of(
        "def report(rows):",
        "    if VERBOSE:",
        "        print(len(rows))",
        "    refresh()",
        "    return 'long' if VERBOSE else 'short'",
    )
    either = ((True,), (False,))
    assert method_machine.ways(File.whole("k.py", source)) == {
        "k.py:1:0": {
            "possible": [
                (("k.py:2:4", first), ("k.py:5:18", second))
                for first in either
                for second in either
            ],
            "impossible": [],
        }
    }


def test_5b1f3c1e():
    """Example: sign, an if on delta whose arm returns, then a conditional
    expression on -delta.
    Only the name, or not the name, reads a stable name. -delta is a use
    of delta that is no such leaf, so delta is not stable, and no path is
    impossible, though -delta read as not delta would make one so."""
    source = source_of(
        "def sign(delta):",
        "    if delta:",
        "        return 'moved'",
        "    return 'back' if -delta else 'still'",
    )
    assert method_machine.ways(File.whole("k.py", source)) == {
        "k.py:1:0": {
            "possible": [
                (("k.py:2:4", (True,)), ("k.py:3:8",)),
                (("k.py:2:4", (False,)), ("k.py:4:18", (True,))),
                (("k.py:2:4", (False,)), ("k.py:4:18", (False,))),
            ],
            "impossible": [],
        }
    }


def test_5b1f3c1f():
    """Example: left_in, returning a list comprehension whose filter is
    not of an any.
    A not flips its operand's value: the filter is true only on the any's
    paths giving false, and false only on those giving true, so no path
    pairs an any with the filter value it cannot give."""
    source = source_of(
        "def left_in(xs, ys):",
        "    return [x for x in xs if not any(x == y for y in ys)]",
    )
    passes = ("k.py:2:14", ("1+ items",))
    falsy = (("0 items", None), ("1 item", False), ("2+ items", False))
    truthy = (("1 item", True), ("2+ items", True))
    assert _paths(source, loops=True) == {
        "k.py:1:0": [
            (("k.py:2:4",), ("k.py:2:14", ("0 items",))),
            *[
                (
                    ("k.py:2:4",),
                    passes,
                    ("k.py:2:33", path),
                    ("k.py:2:26", (True,)),
                )
                for path in falsy
            ],
            *[
                (
                    ("k.py:2:4",),
                    passes,
                    ("k.py:2:33", path),
                    ("k.py:2:26", (False,)),
                )
                for path in truthy
            ],
        ]
    }


def test_5b1f3c20():
    """Example: ready, an assignment of not of an any, then a return.
    A not that is no decision's leaf is given no value to give, so its
    operand's decisions take every path: the any steps on each."""
    source = source_of(
        "def ready(ys):",
        "    done = not any(y for y in ys)",
        "    return done",
    )
    paths = (
        ("0 items", None),
        ("1 item", True),
        ("1 item", False),
        ("2+ items", True),
        ("2+ items", False),
    )
    assert _paths(source) == {
        "k.py:1:0": [(("k.py:2:15", path), ("k.py:3:4",)) for path in paths]
    }


def test_5b1f3c21():
    """Example: gone, an if on not of an any, whose arm returns, then a
    return.
    The if's test is a not of the any, so the if takes its arm only on the
    any's paths giving false, and goes on past it only on those giving
    true."""
    source = source_of(
        "def gone(xs):",
        "    if not any(x for x in xs):",
        "        return 0",
        "    return 1",
    )
    falsy = (("0 items", None), ("1 item", False), ("2+ items", False))
    truthy = (("1 item", True), ("2+ items", True))
    assert _paths(source) == {
        "k.py:1:0": [
            *[
                (("k.py:2:11", path), ("k.py:2:4", (True,)), ("k.py:3:8",))
                for path in falsy
            ],
            *[
                (("k.py:2:11", path), ("k.py:2:4", (False,)), ("k.py:4:4",))
                for path in truthy
            ],
        ]
    }


def test_5b1f3c0e():
    """Example: reprice, a try raising KeyError when strict, its handlers
    of TypeError alone, of no class, of TypeError or ValueError, then of
    LookupError alone.
    A tuple catches a raise when one of its classes does: a tuple of one
    class not catching it, an empty tuple, and a tuple of two neither
    catching it each pass it on, to the last handler."""
    handlers = source_of(
        "    except (TypeError,):",
        "        return 2",
        "    except ():",
        "        return 3",
        "    except (TypeError, ValueError):",
        "        return 4",
        "    except (LookupError,):",
        "        return 5",
    )
    source = _strict_try(
        "def reprice(order, strict):", "raise KeyError(order)", handlers
    )
    assert _paths(source) == _strict_try_paths(("k.py:13:8",))


def test_5b1f3c0f():
    """Example: book, a try raising ShopError when strict, its handler of
    ShopError returning.
    A handler naming a class that is no builtin catches a raise of the
    class it names."""
    source = _strict_try(
        "def book(order, strict):",
        "raise ShopError(order)",
        source_of("    except ShopError:", "        return 0"),
    )
    assert _paths(source) == _strict_try_paths(("k.py:7:8",))


def test_5b1f3c30():
    """Example: retry, a for loop over BACKOFFS whose line says
    # path: impossible 0 items, then a return.
    The comment declares the loop is never given no items, so its 0 items
    way is impossible and only its 1+ items way is possible."""
    source = source_of("BACKOFFS = (1, 2)", "def retry(call):") + BACKOFFS_LOOP
    assert method_machine.ways(File.whole("k.py", source), loops=True) == {
        "k.py:2:0": {
            "possible": [(("k.py:3:4", ("1+ items",)), ("k.py:5:4",))],
            "impossible": [(("k.py:3:4", ("0 items",)), ("k.py:5:4",))],
        }
    }


def test_5b1f3c31():
    """Example: retry, an if on quick whose arm returns, then a for loop
    over BACKOFFS whose line says # path: impossible 0 items.
    Only the way reaching the loop and giving it no items is impossible;
    the if's returning arm never reaches the loop, so stays possible."""
    source = (
        source_of(
            "BACKOFFS = (1, 2)",
            "def retry(call, quick):",
            "    if quick:",
            "        return call",
        )
        + BACKOFFS_LOOP
    )
    assert method_machine.ways(File.whole("k.py", source), loops=True) == {
        "k.py:2:0": {
            "possible": [
                (("k.py:3:4", (True,)), ("k.py:4:8",)),
                (
                    ("k.py:3:4", (False,)),
                    ("k.py:5:4", ("1+ items",)),
                    ("k.py:7:4",),
                ),
            ],
            "impossible": [
                (
                    ("k.py:3:4", (False,)),
                    ("k.py:5:4", ("0 items",)),
                    ("k.py:7:4",),
                ),
            ],
        }
    }


def test_5b1f3c32():
    """Example: noop, a function with no decisions, in a file whose other
    line says # path: impossible 0 items.
    noop's one way takes no steps, so gives no loop no items, and stays
    possible."""
    source = source_of(
        "def noop():",
        "    pass",
        "def retry(call):",
        "    for backoff in (1, 2):  # path: impossible 0 items",
        "        call(backoff)",
    )
    assert method_machine.ways(File.whole("k.py", source))["k.py:1:0"] == {
        "possible": [()],
        "impossible": [],
    }


def test_5b1f3c33():
    """Example: total, a for loop whose body holds an if, then a return,
    walked with loops as they are by default, off.
    With loops off a loop is no fork and takes no step: its body is
    walked once, inline, each of its body's ways a path of its own."""
    assert _paths(TOTAL) == {
        "k.py:1:0": [
            (("k.py:4:8", (True,)), ("k.py:6:4",)),
            (("k.py:4:8", (False,)), ("k.py:6:4",)),
        ]
    }


def test_5b1f3c34():
    """Example: retry, a for loop over a tuple of backoffs, its body
    returning on success, then a raise, split with loops as they are by
    default, off.
    With loops off a loop is no fork, so ways has no 0 items way to call
    possible or impossible: each of its body's ways is possible."""
    source = source_of(
        "def retry(send):",
        "    for delay in (1, 2, 4):",
        "        if send(delay):",
        "            return True",
        "    raise TimeoutError",
    )
    assert method_machine.ways(File.whole("k.py", source))["k.py:1:0"] == {
        "possible": [
            (("k.py:3:8", (True,)), ("k.py:4:12",)),
            (("k.py:3:8", (False,)), ("k.py:5:4",)),
        ],
        "impossible": [],
    }


def test_5b1f3c35():
    """Example: paid, returning a list comprehension with a filter,
    walked with loops as they are by default, off.
    With loops off a comprehension's generator is no fork and takes no
    step, as a for statement's loop is not: its filter steps inline."""
    source = source_of(
        "def paid(orders):",
        "    return [order for order in orders if order['paid']]",
    )
    assert _paths(source) == _return_then_decided_paths("k.py:2:38")


def test_5b1f3c36():
    """Example: total's ways, as calls take them, witnessed with loops
    as they are by default, off: on paid and unpaid orders its for made
    2+ passes; on none, 0.
    With loops off a loop takes no step: each way that a pass took follows
    inline, and a loop that made no pass adds nothing."""
    paid, unpaid = (("k.py:4:8", (True,)),), (("k.py:4:8", (False,)),)
    two = (
        ("k.py:3:4", ("2+ items",), frozenset({paid, unpaid})),
        ("k.py:6:4",),
    )
    none = (("k.py:3:4", ("0 items",), frozenset()), ("k.py:6:4",))
    assert [method_machine.witnessed(way) for way in (two, none)] == [
        {(*paid, ("k.py:6:4",)), (*unpaid, ("k.py:6:4",))},
        {(("k.py:6:4",),)},
    ]


def test_5b1f3c37():
    """Example: ship, an if on express, then an if on log.verbose between
    # path: disable and # path: enable, then a return.
    Lines between # path: disable and # path: enable are not analysed:
    the if there is no decision and takes no step, so ship's paths are
    its first if's two, each then its return."""
    assert _paths(SHIP_EXPRESS) == {
        "k.py:1:0": [
            (("k.py:2:4", (True,)), ("k.py:9:4",)),
            (("k.py:2:4", (False,)), ("k.py:9:4",)),
        ]
    }


def test_5b1f3c38():
    """Example: ship, an assert whose test is an or and whose message is a
    conditional expression, then an if on order.rush whose arm returns,
    then a return.
    An assert is not measured: neither its test nor its message takes a
    step, and no path ends at it, so ship's paths are the if's two."""
    assert _paths(SHIP_ASSERTED) == {
        "k.py:1:0": [
            (("k.py:3:4", (True,)), ("k.py:4:8",)),
            (("k.py:3:4", (False,)), ("k.py:5:4",)),
        ]
    }


def test_5b1f3c3b():
    """Example: first_paid, an async for over orders whose body returns the
    first paid one, then a return.
    An async for's body runs in the method, so a return there ends it; no
    run records an async for's passes, so it is no fork, even with loops,
    its body walked once, inline, as a for's is without loops."""
    source = source_of(
        "async def first_paid(orders):",
        "    async for order in orders:",
        "        if order.paid:",
        "            return order",
        "    return None",
    )
    assert _paths(source, loops=True) == {
        "k.py:1:0": [
            (("k.py:3:8", (True,)), ("k.py:4:12",)),
            (("k.py:3:8", (False,)), ("k.py:5:4",)),
        ]
    }


def test_5b1f3c3c():
    """Example: parse, a try raising ValueError when text is empty, its
    except* of ValueError logging when strict, then a return.
    A raise in a try's body goes on to the except* catching its class, as
    to an except, so the handler's if steps on that path."""
    source = source_of(
        "def parse(text, strict, log):",
        "    try:",
        "        if not text:",
        "            raise ValueError(text)",
        "    except* ValueError:",
        "        if strict:",
        "            log.write(text)",
        "    return text",
    )
    assert _paths(source) == {
        "k.py:1:0": [
            (*EMPTY_TEXT_RAISED, ("k.py:6:8", (True,)), ("k.py:8:4",)),
            (*EMPTY_TEXT_RAISED, ("k.py:6:8", (False,)), ("k.py:8:4",)),
            (("k.py:3:8", (False,)), ("k.py:8:4",)),
        ]
    }


def test_5b1f3c3d():
    """Example: load, a try whose body calls read, its handler of OSError
    returning a default when strict is false, then a return.
    Any statement of a try's body can raise, a call there raising with no
    raise written, so each handler can run after any part of the body,
    taking the paths of what ran before it; here, before read's call
    completes."""
    source = source_of(
        "def load(read, strict):",
        "    try:",
        "        read()",
        "    except OSError:",
        "        if not strict:",
        "            return 'default'",
        "    return 'read'",
    )
    assert _paths(source) == {
        "k.py:1:0": [
            (("k.py:7:4",),),
            (("k.py:5:8", (True,)), ("k.py:6:12",)),
            (("k.py:5:8", (False,)), ("k.py:7:4",)),
        ]
    }


def test_5b1f3c68():
    """Example: ship, an if on False, a conditional expression on True, a
    filter on not 0 and a while on True or rush, then a return on rush.
    A test whose truth Python knows is no decision and adds no way: only
    the arm that its truth picks runs. So ship's ways are its return's 2."""
    source = source_of(
        "def ship(order, rush):",
        "    if False:",
        "        return 0",
        "    fee = 2 if True else order.fee",
        "    late = [o for o in order.items if not 0]",
        "    while True or rush:",
        "        break",
        "    return fee if rush else late",
    )
    assert method_machine.counts(File.whole("k.py", source)) == {"k.py:1:0": 2}
    assert len(_paths(source)["k.py:1:0"]) == 2


def test_5b1f3c6a():
    """Example: rushed, a list comprehension over orders filtered on 0,
    its element a conditional expression on o.rush.
    A filter whose truth Python knows false drops every item, so the
    element never runs: rushed has the one way."""
    source = source_of(
        "def rushed(orders):",
        "    return [o if o.rush else None for o in orders if 0]",
    )
    assert method_machine.counts(File.whole("k.py", source)) == {"k.py:1:0": 1}


def test_5b1f3c6b():
    """Example: rushed, a list comprehension over orders whose second for
    assigns o.rush to m, filtered on m; and the same comprehension with
    o.rush written in place of each m it reads.
    A for that Python compiles to an assignment of its one item is no
    loop: with loops forking, rushed has the ways of the comprehension
    without it."""
    assigned, inlined = (
        source_of("def rushed(orders):", f"    return {comprehension}")
        for comprehension in (
            "[m for o in orders for m in (o.rush,) if m]",
            "[o.rush for o in orders if o.rush]",
        )
    )
    assert method_machine.counts(
        File.whole("k.py", assigned), loops=True
    ) == method_machine.counts(File.whole("k.py", inlined), loops=True)


@pytest.mark.parametrize(
    "value",
    [
        "1 if True else len(data)",
        "len(data) if not 1 else 1",
        "True or len(data)",
        "False and len(data)",
        "(not 0) or len(data)",
    ],
)
def test_5b1f3c69(value):
    """Example: save, a try whose body sets size to a value whose truth
    leaves len(data) never run, its handler of TypeError returning 0.
    Python compiles none of the code a known truth skips, so that call
    can never raise: save has the one way, its try's body then its
    return."""
    source = source_of(
        "def save(data):",
        "    try:",
        f"        size = {value}",
        "    except TypeError:",
        "        return 0",
        "    return size",
    )
    assert method_machine.counts(File.whole("k.py", source)) == {"k.py:1:0": 1}


@pytest.mark.parametrize(
    "body",
    [
        "size = len(data) if True else 1",
        "size = 1 if not 1 else len(data)",
        "if True: size = len(data)",
        "size = [n for d in data for n in (len(d),)]",
    ],
)
def test_5b1f3c6c(body):
    """Example: save, a try whose handler of TypeError returns 0. Its body
    sets size by running len(data) in the arm a known truth picks, in an
    if on True, or in the one item of a for that Python compiles to an
    assignment.
    The code a known truth picks runs as plainly written code does, so
    len(data) can raise: save has two ways, its try's body then its
    return, or the handler's return."""
    source = source_of(
        "def save(data):",
        "    try:",
        f"        {body}",
        "    except TypeError:",
        "        return 0",
        "    return size",
    )
    assert method_machine.counts(File.whole("k.py", source)) == {"k.py:1:0": 2}


def test_5b1f3c6d():
    """Example: ship, an if on (a and b) if True else 0, and the same if
    on a and b.
    The arm a known truth picks gives the if its truth: ship has the ways
    of the if on that arm alone."""
    picked, plain = (
        source_of(
            "def ship(a, b):",
            f"    if {test}:",
            "        return 1",
            "    return 0",
        )
        for test in ("(a and b) if True else 0", "a and b")
    )
    assert method_machine.counts(
        File.whole("k.py", picked)
    ) == method_machine.counts(File.whole("k.py", plain))


def test_5b1f3c3e():
    """Example: restock, a for loop whose body breaks on a sold-out item,
    else reorders a low one, then a return.
    A method's ways are counted from its machine, without walking them,
    so the count agrees with the paths listed: a break ends its pass, so
    no way runs on from it to the second if. With loops on, the for is a
    fork too: 0 items, or 1+ items and then a pass's 3 ways, so 4."""
    assert method_machine.counts(File.whole("k.py", RESTOCK)) == {"k.py:1:0": 3}
    assert len(_paths(RESTOCK)["k.py:1:0"]) == 3
    assert method_machine.counts(File.whole("k.py", RESTOCK), loops=True) == {
        "k.py:1:0": 4
    }
    assert len(_paths(RESTOCK, loops=True)["k.py:1:0"]) == 4


def test_5b1f3c3f():
    """Example: fee, an if holding a conditional expression of an and;
    two, two conditional expressions one after another; led, a while on
    an or of an any whose generator's element is an and.
    Decisions one after another multiply, and a decision adds up its
    paths, each times the ways of what it runs on that path. One that is
    the whole of a leaf counts only its paths that give the leaf the
    outcome that the path has.
    fee: then 3, else 1, so 4. two: 2 times 2, so 4. led: the and runs
    in the generator's frame, so takes no step. The or's true path takes
    the 2 any paths giving true; each of its 2 false paths takes the 3
    giving false, 0 items, 1 or 2+: 2 + 3 + 3.
    ways skipping fee lists two's and led's ways, fee's none."""
    source = source_of(
        "def fee(member, paid, big):",
        "    if member:",
        "        cost = 5 if paid and big else 10",
        "    else:",
        "        cost = 0",
        "    return cost",
        "def two(a, b):",
        "    x = 1 if a else 2",
        "    y = 3 if b else 4",
        "    return [x, y]",
        "def led(xs):",
        "    while any(x % 2 and x > 1 for x in xs) or not xs: break",
    )
    assert method_machine.counts(File.whole("k.py", source)) == {
        "k.py:1:0": 4,
        "k.py:7:0": 4,
        "k.py:11:0": 8,
    }
    skipped = method_machine.ways(
        File.whole("k.py", source), skipping=frozenset({"k.py:1:0"})
    )
    assert sorted(skipped) == ["k.py:11:0", "k.py:7:0"]


def test_5b1f3c40():
    """Example: guard, an if whose arm returns, then a conditional
    expression; twice, two such ifs on their own lines, then a return;
    must, an if whose arm raises, then a conditional expression.
    A way that returns or raises leaves the function there, so it goes on
    to nothing after it: each is 3 ways, the one that leaves early and
    the 2 that go on, not 2 times 2."""
    source = source_of(
        "def guard(a, b):",
        "    if a:",
        "        return 0",
        "    return 1 if b else 2",
        "def twice(a, b):",
        "    if a: return 0",
        "    if b: return 1",
        "    return 2",
        "def must(a, b):",
        "    if not a:",
        "        raise ValueError(a)",
        "    return 1 if b else 2",
    )
    assert method_machine.counts(File.whole("k.py", source)) == {
        "k.py:1:0": 3,
        "k.py:5:0": 3,
        "k.py:9:0": 3,
    }


def test_5b1f3c41():
    """Example: settle, an assert of a list comprehension over orders with
    a filter on paid, then a return; with loops.
    Nothing in an assert is measured, its comprehension's loop and filter
    included, so settle's one path is its return."""
    source = source_of(
        "def settle(orders):",
        "    assert [o for o in orders if o.paid]",
        "    return orders",
    )
    assert _paths(source, loops=True) == {"k.py:1:0": [(("k.py:3:4",),)]}


@pytest.mark.parametrize(
    "raised, handler, caught",
    [
        ("raise yaml.YAMLError(text)", "except yaml.YAMLError:", True),
        ("raise yaml.YAMLError", "except yaml.YAMLError:", True),
        (
            "raise yaml.YAMLError(text)",
            "except (KeyError, yaml.YAMLError):",
            True,
        ),
        ("raise yaml.YAMLError(text)", "except json.JSONDecodeError:", False),
        ("raise yaml.YAMLError(text)", "except YAMLError:", False),
        ("raise YAMLError(text)", "except yaml.YAMLError:", False),
        ("raise ValueError(text)", "except yaml.YAMLError:", False),
        ("raise KeyError(text)", "except (ValueError, yaml.YAMLError):", False),
        ("raise yaml.YAMLError(text)", "except Exception:", False),
        ("raise yaml.YAMLError(text)", "except:", True),
        ("raise", "except ValueError:", False),
        ("raise", "except Exception:", False),
        ("raise", "except (KeyError, yaml.YAMLError):", False),
        ("raise", "except:", True),
        ("raise errors[0]", "except ValueError:", False),
        ("raise errors[0]", "except yaml.YAMLError:", False),
        ("raise errors[0]", "except:", True),
        ("raise errors[0].Error(text)", "except ValueError:", False),
        ("raise ValueError(text)", "except errors[0]:", False),
        ("raise errors[0].Error(text)", "except errors[0].Error:", False),
    ],
)
def test_5b1f3c50(raised, handler, caught):
    """Example: load, a try raising when strict, else returning, its one
    handler returning.
    A class is known by its dotted name as written, so a handler catches a
    raise of the same dotted name and no other. Only a bare except catches
    a raise of a class that no name gives, a bare raise or a raise of
    errors[0]. A handler of a class that no name gives catches nothing,
    not even a raise written the same."""
    source = _strict_try(
        "def load(text, strict, errors):",
        raised,
        source_of(f"    {handler}", "        return 0"),
    )
    handled = (("k.py:7:8",),) if caught else ()
    assert _paths(source) == _strict_try_paths(*handled)


# The module each of RAISING's bodies is the run function of: go(v) gives v,
# or raises Boom when v is None, as a call there can raise with no raise
# written; Held's entry calls go.
RAISING_MODULE = source_of(
    "class Boom(Exception):",
    "    pass",
    "class Fail(Exception):",
    "    pass",
    "def go(v):",
    "    if v is None:",
    "        raise Boom(v)",
    "    return v",
    "class Held:",
    "    def __init__(self, v):",
    "        self.v = v",
    "    def __enter__(self):",
    "        return go(self.v)",
    "    def __exit__(self, *exc):",
    "        return False",
    "def run(a, b, c):",
)

# The opening of a body of run(a, b, c): t written 0, then a try whose
# first statement, an if on b, writes t 1.
TRY_SETTING_T_ON_B = source_of(
    "    t = 0",
    "    try:",
    "        if b:",
    "            t = 1",
)

# Bodies of run(a, b, c) each holding a try whose body, or handler, has a
# statement that can raise after some of its own steps, or before any.
RAISING = {
    "return row, then its value raises": source_of(
        "    try:",
        "        return bool(go(a))",
        "    except Boom as exc:",
        "        raise Fail(str(exc)) from exc",
    ),
    "return row after other rows, then its value raises": TRY_SETTING_T_ON_B
    + source_of(
        "        return go(a) + t",
        "    except Boom:",
        "        raise Fail(b)",
    ),
    "return row, a conditional expression, then its arm raises": source_of(
        "    try:",
        "        return go(a) if b else c",
        "    except Boom:",
        "        return 0",
    ),
    "a conditional expression decided, then the call holding it raises": (
        source_of(
            "    try:",
            "        x = go(b if a else c)",
            "        return x",
            "    except Boom:",
            "        return 0",
        )
    ),
    "raise row, then its exception's argument raises": source_of(
        "    try:",
        "        if a:",
        "            raise Fail(go(b))",
        "        return 1",
        "    except Boom:",
        "        return 0",
    ),
    "an assigned or decided, then its subscript target raises": source_of(
        "    d = {}",
        "    try:",
        "        d[go(a)] = b or c",
        "        return d",
        "    except Boom:",
        "        return 0",
    ),
    "a nested try's handler returns, then its value raises": source_of(
        "    try:",
        "        try:",
        "            return go(a)",
        "        except Boom:",
        "            return go(b)",
        "    except Boom:",
        "        return c",
    ),
    "a return raises through a finally to an outer handler": source_of(
        "    try:",
        "        try:",
        "            return go(a)",
        "        finally:",
        "            if b:",
        "                c = 1",
        "    except Boom:",
        "        return c",
    ),
    "a with item decided, then its entry raises": source_of(
        "    try:",
        "        with Held(a if b else c):",
        "            return 1",
        "    except Boom:",
        "        return 0",
    ),
    "an if decided, then the next statement raises": TRY_SETTING_T_ON_B
    + source_of(
        "        go(a)",
        "        return t",
        "    except Boom:",
        "        return 0",
    ),
    "an if's test raises before it is decided": source_of(
        "    try:",
        "        if go(a) or b:",
        "            return 1",
        "        return 2",
        "    except Boom:",
        "        return 0",
    ),
    "a match's subject raises before a case is picked": source_of(
        "    try:",
        "        match go(a):",
        "            case True:",
        "                return 1",
        "            case _:",
        "                return 2",
        "    except Boom:",
        "        return 0",
    ),
    "an annotated assignment's value decided, then its target raises": (
        source_of(
            "    d = {}",
            "    try:",
            "        d[go(a)]: int = b or c",
            "        return d",
            "    except Boom:",
            "        return 0",
        )
    ),
    "a dict's value decided, then its next key raises": source_of(
        "    try:",
        "        return {1: b or c, go(a): 2, **{}}",
        "    except Boom:",
        "        return 0",
    ),
    "a pass, and a quiet line not analysed, raise nothing": source_of(
        "    try:",
        "        pass",
        "        # path: disable",
        "        # reason: a line not analysed",
        "        t = not a",
        "        # path: enable",
        "        return t or b",
        "    except Boom:",
        "        return go(c)",
    ),
    "lines not analysed, after a decision, raise in a call": TRY_SETTING_T_ON_B
    + source_of(
        "        # path: disable",
        "        # reason: lines not analysed",
        "        go(a)",
        "        t = go(c)",
        "        # path: enable",
        "        return t",
        "    except Boom:",
        "        return 0",
    ),
    "an inner try's call, then an outer try's call, each raises": source_of(
        "    try:",
        "        try:",
        "            go(a)",
        "        except Boom:",
        "            return 1",
        "        go(b)",
        "        return 2",
        "    except Boom:",
        "        return c",
    ),
    "an or decided, then its untested last operand raises": source_of(
        "    try:",
        "        return b or go(c)",
        "    except Boom:",
        "        return 0",
    ),
    "an and inside an or decided, then the or's untested last operand raises": (
        source_of(
            "    try:",
            "        return (a and b) or go(c)",
            "    except Boom:",
            "        return 0",
        )
    ),
    "a conditional expression's arm, an or,"
    " raises in its untested last operand": source_of(
        "    try:",
        "        return (b or go(c)) if a else 1",
        "    except Boom:",
        "        return 0",
    ),
    "an assert, which takes no step, raises": source_of(
        "    try:",
        "        assert go(a) or True",
        "        return b or c",
        "    except Boom:",
        "        return 0",
    ),
}


def _ways_run_takes(source):
    """The static ways, as method_machine.witnessed gives them, that the
    calls of run, the last function source defines, at k.py, witness, on
    every combination of a, b and c each True, False or None, the calls
    raising out caught. Measured in rewrite mode, whose records are calls
    written at each step, so each copy Python compiles of a finally's body
    records as its source does."""
    evaluations = Evaluations()
    code, record = rewrite.instrument(
        source,
        "k.py",
        "k.py",
        evaluations,
        monitor.compiled,
        scopes.whole(source),
    )
    namespace = {inserted_records.NAME: record}
    exec(code, namespace)  # noqa: S102 - running the measured code is the point
    for values in itertools.product((True, False, None), repeat=3):
        try:
            namespace["run"](*values)
        except Exception:  # noqa: BLE001, S110 - a raise out of run ends that call alone
            pass
    evaluations.flush()
    evaluations.close()
    ways = evaluations.ways[_run_entry(source)]
    return {static for way in ways for static in method_machine.witnessed(way)}


def _run_entry(source):
    """The name of run's def, the last function source defines, at k.py."""
    return f"k.py:{source.splitlines().index('def run(a, b, c):') + 1}:0"


@pytest.mark.parametrize("body", RAISING.values(), ids=RAISING.keys())
def test_5b1f3c60(body):
    """Example: run, a try whose body, or handler, holds a call that
    raises or not, by the value passed it, called on every combination of
    its values.
    A statement can raise after some of its own steps, eg a return's row
    or a decision in its value. So the ways that the machine gives are
    exactly those that the calls take: each has the steps taken before the
    raise, then the handler's; and none is impossible."""
    source = RAISING_MODULE + body
    static = method_machine.ways(File.whole("k.py", source))[_run_entry(source)]
    assert (set(static["possible"]), static["impossible"]) == (
        _ways_run_takes(source),
        [],
    )
