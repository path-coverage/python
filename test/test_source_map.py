from path_coverage import scopes, source_map
from path_coverage.source_file import File
from sources import (
    DRAIN,
    DRAIN_LOOPS,
    FIRST_PAID_OPENING,
    PAID_OPENING,
    SHIP_RATE_DEFAULT,
    source_of,
)


def test_c4e81d08():
    """Example: a Source of ship, a def whose default rate is 2 if FAST
    else 1, measuring ship's lines alone.
    The default is evaluated by the module's code, which a cover of ship
    does not measure, so only the ternary in ship's body has a shape."""
    found = source_map.Source(
        File.of(
            "k.py", SHIP_RATE_DEFAULT, scopes.named(SHIP_RATE_DEFAULT, "ship")
        )
    )
    assert list(found.shapes) == ["k.py:3:16"]


def test_c4e81d01():
    """Example: first_ok, its for's iterable an or, its body an if and a
    return, its else a raise.
    Only a row in a for's body is held by it, as only the body runs again
    on each pass. Its iterable and its else run once."""
    source = source_of(
        "def first_ok(orders, fallback):",
        "    for order in (orders or fallback):",
        "        if order.ok:",
        "            return order",
        "    else:",
        "        raise LookupError('no order is ok')",
    )
    assert source_map.Source(File.whole("k.py", source)).loops == {
        "k.py:2:25": (),
        "k.py:3:8": ("k.py:2:4",),
        "k.py:4:12": ("k.py:2:4",),
        "k.py:6:8": (),
        "k.py:2:4": (),
    }


def test_c4e81d02():
    """Example: paid, then first_paid, its for and its return in code not
    measured, as measuring only paid.
    Code not measured holds no loop and no row: only paid's and is
    named."""
    source = FIRST_PAID_OPENING
    assert source_map.Source(
        File.of("k.py", source, scopes.named(source, "paid"))
    ).loops == {"k.py:2:22": ()}


def test_c4e81d04():
    """Example: drain, a while whose test is an and, its body an if.
    A while is a loop, named by its keyword. A row in its body is held by
    it, as each pass runs it again; its test is where its passes are
    told. Each decision in its test repeats with each pass, its first
    run, before any pass, held by no loop."""
    found = source_map.Source(File.whole("k.py", DRAIN))
    assert [found.loops, found.whiles, found.repeats, found.fors] == [
        DRAIN_LOOPS,
        {(3, 10, 3, 33): "k.py:3:4"},
        {"k.py:3:16": "k.py:3:4"},
        {},
    ]


def test_c4e81d07():
    """Example: drain, a while whose test is an and whose first operand is
    a conditional expression.
    Each decision anywhere in a while's test repeats with each pass, the
    conditional expression inside the and as the and does."""
    source = source_of(
        "def drain(queue, fast, slow):",
        "    while (queue if fast else slow) and queue:",
        "        queue.pop()",
    )
    found = source_map.Source(File.whole("k.py", source))
    assert found.repeats == {"k.py:2:36": "k.py:2:4", "k.py:2:17": "k.py:2:4"}


def test_c4e81d05():
    """Example: paid, then drain_paid, its while on lines not kept, as
    measuring only paid.
    A while on no kept line is no loop: its test is not told, and no
    decision repeats with it."""
    source = PAID_OPENING + source_of(
        "def drain_paid(orders):",
        "    while orders and paid(orders[-1]):",
        "        orders.pop()",
    )
    found = source_map.Source(
        File.of("k.py", source, scopes.named(source, "paid"))
    )
    assert [found.whiles, found.repeats, found.loops] == [
        {},
        {},
        {"k.py:2:22": ()},
    ]


SETTLE = source_of(
    "def settle(queue, ledger):",
    "    for entry in ledger:",
    "        if entry.void:",
    "            continue",
    "    while queue and queue[0].due:",
    "        queue.pop(0)",
    "    while True:",
    "        if not queue:",
    "            return ledger",
    "        queue.pop()",
    "",
    "def drain(queue):",
    "    for item in list(queue):",
    "        queue.remove(item)",
    "    while queue:",
    "        queue.pop()",
)


def test_c4e81d06():
    """Example: settle, a for, a while whose test is an and, and a while
    True, then drain, its for and while on lines not kept, as measuring
    only settle.
    Each kept for's iterable and each kept while's test is told. Only a
    while whose test is a constant is fixed. Only the decision in a kept
    while's test repeats with it, not one in a for's body or a while's."""
    found = source_map.Source(
        File.of("k.py", SETTLE, scopes.named(SETTLE, "settle"))
    )
    assert [found.fors, found.whiles, found.fixed_whiles, found.repeats] == [
        {(2, 17, 2, 23): "k.py:2:4"},
        {(5, 10, 5, 32): "k.py:5:4", (7, 10, 7, 14): "k.py:7:4"},
        {(7, 10, 7, 14): "k.py:7:4"},
        {"k.py:5:16": "k.py:5:4"},
    ]


def test_c4e81d03():
    """Example: late_refunds, a list comprehension of two generators, each
    with a filter.
    In a comprehension run in its function's frame, each generator is a
    loop, named by its for keyword. Its filter is held by it and every
    generator before it, its iterable by those before it only, as each
    runs once per item of the one before."""
    source = source_of(
        "def late_refunds(orders, refunds):",
        "    return [r for o in orders if o.late for r in refunds if r.big]",
    )
    found = source_map.Source(File.whole("k.py", source))
    assert [found.loops, found.fors] == [
        {
            "k.py:2:30": ("k.py:2:14",),
            "k.py:2:57": ("k.py:2:14", "k.py:2:40"),
            "k.py:2:4": (),
            "k.py:2:14": (),
            "k.py:2:40": ("k.py:2:14",),
        },
        {(2, 23, 2, 29): "k.py:2:14", (2, 49, 2, 56): "k.py:2:40"},
    ]
