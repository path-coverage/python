import ast

import pytest

from path_coverage import manifest
from path_coverage.manifest import Arm, Condition, Leaf, decisions
from sources import (
    FEE_ELSE,
    KIND_OPENING,
    SHIP_ASSERTED,
    SHIP_LOGGING,
    SHIP_LOGGING_DISABLED,
    source_of,
)


def _shipping_refusal(source):
    """The message that decisions refuses source with, as
    src/shipping.py."""
    with pytest.raises(ValueError) as refused:
        decisions(source, "src/shipping.py")
    return str(refused.value)


# Sources whose decisions' own code crosses lines, as {decision: its
# lines}: an if's test, an and whose value is only assigned, so its last
# operand is no leaf, a ternary, a filter, an any, and a match whose
# guard is an or.
CROSSING = [
    (
        source_of("if (a", "        and b):", "    x = 1"),
        {"k.py:1:0": (1, 2), "k.py:2:8": (1, 2)},
    ),
    (source_of("FEE = (VIP", "       and PAID)"), {"k.py:2:7": (1, 2)}),
    (source_of("FEE = (5", "       if VIP else 10)"), {"k.py:2:7": (1, 2)}),
    (source_of("PAID = [x for x in XS", "        if x]"), {"k.py:2:8": (2, 2)}),
    (
        source_of("LATE = any(o.late", "           for o in ORDERS)"),
        {"k.py:1:7": (1, 2)},
    ),
    (
        source_of(
            "match n:",
            "    case 1 if (big",
            "               or huge):",
            "        x = 1",
            "    case 2:",
            "        x = 2",
        ),
        {"k.py:1:0": (1, 5), "k.py:3:15": (2, 3)},
    ),
]


@pytest.mark.parametrize(("source", "lines"), CROSSING)
def test_5c1e9a1e(source, lines):
    """Example: decisions whose own code crosses lines, of each kind.
    A decision's lines run from where its own code starts to where it
    ends. An if's run to its test's end, not its body's. A match's run to
    its last case's pattern or guard, not into the cases' bodies. Any
    other's cover the whole of it, its last operand's too, leaf or not."""
    found = decisions(source, "k.py")
    assert {name: found[name].lines for name in lines} == lines


def test_5c1e9a09():
    """Example: [u for u in users if u.active].
    A comprehension's filter is a decision, named at its if keyword.
    Its test is its predicate.
    Its then arm keeps the item, its else arm drops it."""
    source = source_of(
        "def active(users):",
        "    return [u for u in users if u.active]",
    )
    assert decisions(source, "k.py") == {
        "k.py:2:29": Condition(
            operator="filter",
            operands=(Leaf(2, 32, 2, 40), Arm("then"), Arm("else")),
            lines=(2, 2),
        ),
    }


def test_5c1e9a0a():
    """Example: a filter (u.active and u.admin) on a line of its own, after
    a comment, then a second filter u.new.
    The filter is named at its if keyword, not at its test.
    Its predicate, the whole `and`, is one leaf of it, and the `and` is a
    decision of its own.
    Each filter is a decision of its own."""
    source = source_of(
        "def admins(users):",
        "    return [",
        "        u for u in users",
        "        if  # only some",
        "        (u.active and u.admin)",
        "        if u.new",
        "    ]",
    )
    both = Condition(
        operator="and",
        operands=(Leaf(5, 9, 5, 17), Leaf(5, 22, 5, 29)),
        lines=(5, 5),
    )
    arms = (Arm("then"), Arm("else"))
    assert decisions(source, "k.py") == {
        "k.py:4:8": Condition(
            operator="filter",
            operands=(Leaf(5, 9, 5, 29), *arms),
            lines=(4, 5),
        ),
        "k.py:5:18": both,
        "k.py:6:8": Condition(
            operator="filter",
            operands=(Leaf(6, 11, 6, 16), *arms),
            lines=(6, 6),
        ),
    }


def test_5c1e9a0b():
    """Example: match order.kind: case "gold" if order.big: ... case
    "silver": ...
    A match statement is a decision, named at its keyword.
    Each case's pattern is a leaf, true when it matches.
    A guarded case is a `case` of its pattern and its guard, as both must
    hold.
    The cases chain as an `or` does, stopping at the first that holds."""
    source = KIND_OPENING
    gold = Condition(
        operator="case",
        operands=(Leaf(3, 13, 3, 19), Leaf(3, 23, 3, 32)),
        lines=(3, 3),
    )
    assert decisions(source, "k.py") == {
        "k.py:2:4": Condition(
            operator="match",
            operands=(gold, Leaf(5, 13, 5, 21)),
            lines=(2, 5),
        ),
    }


def test_5c1e9a0c():
    """Example: match code: case 200: ... case _: ...
    The _ pattern matches anything.
    So its leaf can only be true."""
    source = source_of(
        "def label(code):",
        "    match code:",
        "        case 200:",
        '            return "ok"',
        "        case _:",
        '            return "other"',
    )
    always = Leaf(5, 13, 5, 14, "truthy")
    assert decisions(source, "k.py") == {
        "k.py:2:4": Condition(
            operator="match",
            operands=(Leaf(3, 13, 3, 16), always),
            lines=(2, 5),
        ),
    }


def test_5c1e9a0d():
    """Example: any(o.late for o in orders).
    An any() of a generator is a decision, named where the call starts.
    Its first leaf is the items it was given: orders.
    Its second is the generator's answer for an item: o.late."""
    source = source_of(
        "def late(orders):",
        "    return any(o.late for o in orders)",
    )
    assert decisions(source, "k.py") == {
        "k.py:2:11": Condition(
            operator="any",
            operands=(Leaf(2, 31, 2, 37), Leaf(2, 15, 2, 21)),
            lines=(2, 2),
        ),
    }


def test_5c1e9a0e():
    """Example: any(o.late for o in orders) or all(o.paid for o in orders),
    in a module that imports its own any.
    That any may not be the builtin, so its call is a leaf only.
    The all is the builtin, so its call is a decision of its own.
    The or is named at its keyword, col 38."""
    source = source_of(
        "from flags import any",
        "",
        "def late(orders):",
        "    while any(o.late for o in orders)"
        " or all(o.paid for o in orders): break",
    )
    assert decisions(source, "k.py") == {
        "k.py:4:38": Condition(
            operator="or",
            operands=(Leaf(4, 10, 4, 37), Leaf(4, 41, 4, 68)),
            lines=(4, 4),
        ),
        "k.py:4:41": Condition(
            operator="all",
            operands=(Leaf(4, 61, 4, 67), Leaf(4, 45, 4, 51)),
            lines=(4, 4),
        ),
    }


def test_5c1e9a10():
    """Example: any(o.late for o in orders) in modules that bind any by
    def, class, assignment, parameter, except as, match captures, import
    as, import of a dotted name, which binds its first part, and star
    import.
    Each binding may hide the builtin.
    So in each module the call is no decision, though a match binding it is."""
    call = "any(o.late for o in orders)"
    bindings = [
        source_of("def any(xs):", "    return xs"),
        source_of("class any:", "    pass"),
        source_of("any = None"),
        source_of("def k(any):", "    return any"),
        source_of(
            "try:",
            "    pass",
            "except ValueError as any:",
            "    pass",
        ),
        source_of("match 1:", "    case any:", "        pass"),
        source_of("match []:", "    case [*any]:", "        pass"),
        source_of("match {}:", "    case {**any}:", "        pass"),
        source_of("import flags as any"),
        source_of("import any.flags"),
        source_of("from flags import *"),
    ]
    for binding in bindings:
        source = binding + source_of(
            "",
            "def late(orders):",
            f"    return {call}",
        )
        operators = [
            condition.operator
            for condition in decisions(source, "k.py").values()
        ]
        assert operators == (
            ["match"] if binding.startswith("match") else []
        ), binding


def test_5c1e9a0f():
    """Example: any(flags).
    Its argument is no generator, so there is no answer to note.
    So the call is no decision."""
    source = source_of("def k(flags):", "    return any(flags)")
    assert decisions(source, "k.py") == {}


def test_5c1e9a13():
    """Example: a match whose last case is case 2 | _:, case _ as size:,
    case (n as size): or case [n]:.
    An or-pattern with an irrefutable alternative matches anything. So
    does an as-pattern of an irrefutable pattern, as Python itself decides,
    so each such case's pattern leaf can only be true; [n] can fail to
    match."""

    def last_pattern(case):
        """The only of the last case's pattern leaf of a match whose last
        case is case."""
        source = source_of(
            "def size_of(order):",
            "    match order:",
            "        case 1:",
            "            return 1",
            f"        {case}",
            "            return 2",
        )
        return decisions(source, "k.py")["k.py:2:4"].operands[-1].only

    cases = ["case 2 | _:", "case _ as size:", "case (n as size):", "case [n]:"]
    assert [last_pattern(case) for case in cases] == [
        "truthy",
        "truthy",
        "truthy",
        None,
    ]


def test_5c1e9a07():
    """Example: if order.big and order.new: ... else: ...
    An if statement is a decision, named at its keyword, col 4.
    Its predicate, the whole `and`, is one leaf of it, and the `and` is a
    decision of its own, named at its keyword, so each row of a flow is one
    decision.
    Its then and else arms are plain, as they are statements, and each
    leaves the function by return."""
    both = Condition(
        operator="and",
        operands=(Leaf(2, 7, 2, 16), Leaf(2, 21, 2, 30)),
        lines=(2, 2),
    )
    predicate = Leaf(2, 7, 2, 30)
    arms = (Arm("then", leaving="return"), Arm("else", leaving="return"))
    assert decisions(FEE_ELSE, "k.py") == {
        "k.py:2:4": Condition(
            operator="if", operands=(predicate, *arms), lines=(2, 2)
        ),
        "k.py:2:17": both,
    }


def test_5c1e9a08():
    """Example: if order.big: ... elif order.new: ...
    The elif is a decision of its own, named at its keyword.
    The if's else arm is the whole elif.
    The elif has no else, so it has a then arm only.
    Each then arm leaves by return; the if's else arm, the elif, leaves
    only when its predicate holds, so does not leave."""
    source = source_of(
        "def fee(order):",
        "    if order.big:",
        "        return 5",
        "    elif order.new:",
        "        return 6",
        "    return 7",
    )
    returns = Arm("then", leaving="return")
    assert decisions(source, "k.py") == {
        "k.py:2:4": Condition(
            operator="if",
            operands=(Leaf(2, 7, 2, 16), returns, Arm("else")),
            lines=(2, 2),
        ),
        "k.py:4:4": Condition(
            operator="if",
            operands=(Leaf(4, 9, 4, 18), returns),
            lines=(4, 4),
        ),
    }


def test_5c1e9a05():
    """Example: "admin" if user.admin else "guest".
    A conditional expression is a decision, even with a one-leaf predicate.
    It is named at its if keyword, col 19, so it never shares a name with a
    decision starting where it does, eg a call in its then arm.
    Its operands are its predicate, then its then and else arms.
    Both arms are plain values, so neither holds a condition."""
    source = source_of(
        "def role(user):",
        '    return "admin" if user.admin else "guest"',
    )
    assert decisions(source, "src/model/user.py") == {
        "src/model/user.py:2:19": Condition(
            operator="ternary",
            operands=(Leaf(2, 22, 2, 32), Arm("then", None), Arm("else", None)),
            lines=(2, 2),
        ),
    }


def test_5c1e9a06():
    """Example: user.admin or flow.public if user.active else False.
    The then arm holds an `or`.
    It is part of the conditional expression's decision, not a decision of
    its own.
    Its leaves are numbered after the predicate's."""
    source = source_of(
        "def can_see(user, flow):",
        "    while user.admin or flow.public if user.active else False: break",
    )
    either = Condition(
        operator="or",
        operands=(Leaf(2, 10, 2, 20), Leaf(2, 24, 2, 35)),
        lines=(2, 2),
    )
    condition = Condition(
        operator="ternary",
        operands=(Leaf(2, 39, 2, 50), Arm("then", either), Arm("else", None)),
        lines=(2, 2),
    )
    assert decisions(source, "src/model/flow.py") == {
        "src/model/flow.py:2:36": condition
    }
    assert condition.leaves() == [
        Leaf(2, 39, 2, 50),
        Leaf(2, 10, 2, 20),
        Leaf(2, 24, 2, 35),
    ]


def test_5c1e9a01():
    """A single `and` is one decision, named path:line:col of its keyword (col
    0-based, as ast counts it), with its two operands as leaves, left to
    right."""
    source = source_of(
        "def is_new(trail_id, trails):",
        "    while trail_id in trails and trails[trail_id].is_new: break",
    )
    assert decisions(source, "src/model/trail.py") == {
        "src/model/trail.py:2:29": Condition(
            operator="and",
            operands=(Leaf(2, 10, 2, 28), Leaf(2, 33, 2, 56)),
            lines=(2, 2),
        ),
    }


def test_5c1e9a02():
    """An `or` inside an `and` (parenthesised or not) nests as a Condition
    within the one decision. A chain of one operator stays flat."""
    source = source_of(
        "def can_attest(user, flow):",
        "    while user.active"
        " and (user.admin or flow.public or flow.owner == user): break",
    )
    assert decisions(source, "src/model/flow.py") == {
        "src/model/flow.py:2:22": Condition(
            operator="and",
            operands=(
                Leaf(2, 10, 2, 21),
                Condition(
                    operator="or",
                    operands=(
                        Leaf(2, 27, 2, 37),
                        Leaf(2, 41, 2, 52),
                        Leaf(2, 56, 2, 74),
                    ),
                    lines=(2, 2),
                ),
            ),
            lines=(2, 2),
        ),
    }


def test_5c1e9a1b():
    """Example: x = a or b or c, and x = a and (b or c).
    Only the last operand of an and/or, when it is no and/or itself, is
    counted by a call around it: c in the first, none of the second's,
    whose last is the or."""
    values = []
    for source in (
        source_of("x = a or b or c"),
        source_of("x = a and (b or c)"),
    ):
        boolop = ast.parse(source).body[0].value
        values.append(
            [manifest.wrapped(operand, boolop) for operand in boolop.values]
        )
    assert values == [[False, False, True], [False, False]]


def test_5c1e9a1d():
    """Example: ok = a and b or c if d else e, then café = x and y.
    The and, or and if keywords are found, no other name, each at its
    column in UTF-8 bytes, so the é before the second and counts 2."""
    source = source_of("ok = a and b or c if d else e", "café = x and y")
    assert manifest.operator_keywords(source) == [
        (1, 7),
        (1, 13),
        (1, 18),
        (2, 10),
    ]


def test_5c1e9a04():
    """A leaf whose form allows one outcome only is marked with it: falsy
    for None, False, zero, an empty string or an empty display; truthy for
    any other literal, a non-empty display, a lambda or an f-string holding
    literal text. Anything that may unpack to empty, or call anything, is
    left open."""
    source = source_of(
        "while payload.get('name') or '': break",
        "while record.get('tags') or []: break",
        "while versions or [None]: break",
        "while label or f'v{n}': break",
        "while key or (lambda d: d.name): break",
        "while extra or {**defaults}: break",
        "while stored or NotificationConfig(): break",
        "while limit or 0: break",
        "while ids or [*mine, *theirs]: break",
        "while retries or 3: break",
    )
    found = decisions(source, "src/model/defaults.py")
    assert [
        leaf.only for condition in found.values() for leaf in condition.leaves()
    ] == [
        None,
        "falsy",
        None,
        "falsy",
        None,
        "truthy",
        None,
        "truthy",
        None,
        "truthy",
        None,
        None,
        None,
        None,
        None,
        "falsy",
        None,
        None,
        None,
        "truthy",
    ]


def test_5c1e9a11():
    """Example: name or f'', name or f'x', name or f'{n}', name or
    f'{a}{b}', name or f'{n} items'.
    An f-string with literal text anywhere is truthy, whatever its
    expressions give. One that is only expressions may be either, and so
    may an empty one, as nothing is known of its parts."""
    source = source_of(
        "while name or f'': break",
        "while name or f'x': break",
        "while name or f'{n}': break",
        "while name or f'{a}{b}': break",
        "while name or f'{n} items': break",
    )
    onlys = [
        condition.leaves()[1].only
        for condition in decisions(source, "k.py").values()
    ]
    assert onlys == [None, "truthy", None, None, "truthy"]


def test_5c1e9a14():
    """Example: ship, a or b written, walrused into an if's test, under a
    not, as a conditional expression's test, as a while's test, as an
    assert's message. Then as a comprehension's iterable and its filter, as
    a guard, as any's element and sum's; then conditional expressions in an
    or and in another's arm.
    An or's last operand is a leaf only when a branch forks on the or's
    truth. The or must be the test of an if, a conditional expression, a
    while, a filter, a guard or a block call's element, as itself or
    through a walrus, a not or an arm. Where its value is only used, it is
    evaluated or not, and no leaf. In an assert's message it is no decision
    at all, as no assert is measured."""
    source = source_of(
        "def ship(a, b, xs, m):",
        "    x = a or b",
        "    if (y := a or b):",
        "        pass",
        "    z = not (a or b)",
        "    w = 1 if a or b else 2",
        "    while a or b:",
        "        break",
        "    assert m, a or b",
        "    u = [x for x in a or b if a or b]",
        "    match m:",
        "        case 1 if a or b:",
        "            pass",
        "    t = any(a or b for x in xs)",
        "    s = sum(a or b for x in xs)",
        "    q = (1 if a else 2) or b",
        "    v = 1 if m else (2 if a else 3)",
    )
    ors = [
        len(condition.leaves())
        for condition in decisions(source, "k.py").values()
        if condition.operator == "or"
    ]
    assert ors == [1, 2, 1, 2, 2, 1, 2, 2, 2, 1, 1]


def test_5c1e9a12():
    """Example: match n: case 0 as zero: ... case _: ...
    A case binding a name to a pattern matches only what its pattern does,
    so its leaf may be either; only a bare _ or name matches anything."""
    source = source_of(
        "def size(n):",
        "    match n:",
        "        case 0 as zero:",
        "            return zero",
        "        case _:",
        "            return n",
    )
    [match] = decisions(source, "k.py").values()
    assert [leaf.only for leaf in match.leaves()] == [None, "truthy"]


def test_5c1e9a03():
    """A condition inside a leaf operand is a decision of its own: the any
    that is the or's first leaf, and the and in the any's generator. The
    any starts where the or's code does, but the or is named at its
    keyword, so each keeps a name of its own."""
    source = source_of(
        "def all_compliant(trails, strict):",
        "    while any(t.done and t.ok for t in trails) or not strict: break",
    )
    assert decisions(source, "src/model/trail.py") == {
        "src/model/trail.py:2:47": Condition(
            operator="or",
            operands=(Leaf(2, 10, 2, 46), Leaf(2, 50, 2, 60)),
            lines=(2, 2),
        ),
        "src/model/trail.py:2:10": Condition(
            operator="any",
            operands=(Leaf(2, 39, 2, 45), Leaf(2, 14, 2, 29)),
            lines=(2, 2),
        ),
        "src/model/trail.py:2:21": Condition(
            operator="and",
            operands=(Leaf(2, 14, 2, 20), Leaf(2, 25, 2, 29)),
            lines=(2, 2),
        ),
    }


# ship's opening: its logging, disabled with its reason, not yet enabled.
SHIP_DISABLED_OPENING = (
    source_of("def ship(order, log):") + SHIP_LOGGING_DISABLED
)


def test_5c1e9a15():
    """Example: ship, a # path: disable comment, its reason, then an if on
    log.verbose, with no # path: enable after it.
    Lines are not analysed only between the two comments. So a disable
    with no enable after it is refused, naming its line, rather than
    leave every line after it unanalysed."""
    source = SHIP_DISABLED_OPENING + source_of("    return order")
    assert (
        _shipping_refusal(source)
        == "src/shipping.py:2 # path: disable has no # path: enable after it"
    )


def test_5c1e9a18():
    """Example: a module whose help string holds the text # path: disable on
    a line of its own, then fee, an if on member.
    Only a comment is a marker: the same text inside a string is not. So
    the file is analysed as if the string held any other text."""
    source = source_of(
        'HELP = """',
        "# path: disable",
        '"""',
        "def fee(member):",
        "    if member:",
        "        return 0",
        "    return 9",
    )
    plain = source.replace("# path: disable", "# path: dormant")
    assert decisions(source, "src/fees.py") == decisions(plain, "src/fees.py")


@pytest.mark.parametrize(
    "after", ["", source_of("", "    # reason: logging is no behaviour")]
)
def test_5c1e9a16(after):
    """Example: ship, a # path: disable comment followed by nothing, or by
    a blank line then a reason, before an if on log.verbose, then
    # path: enable.
    Every disabled block says why on a # reason: line straight after its
    # path: disable. So one without it there is refused, naming its line."""
    source = (
        source_of("def ship(order, log):", "    # path: disable")
        + after
        + SHIP_LOGGING
        + source_of("    # path: enable", "    return order")
    )
    assert _shipping_refusal(source) == (
        "src/shipping.py:2 # path: disable needs a # reason: line"
        " straight after it"
    )


def test_5c1e9a1c():
    """Example: a module whose first line is # path: disable, then its
    reason, a rate set by a conditional expression, # path: enable, and
    a fee set by one.
    A marker on the first line counts as on any other: only the fee's
    conditional expression is analysed."""
    source = source_of(
        "# path: disable",
        "# reason: generated by the build",
        "RATE = 2 if FAST else 3",
        "# path: enable",
        "FEE = 5 if MEMBER else 9",
    )
    assert list(decisions(source, "src/fees.py")) == ["src/fees.py:5:8"]


def test_5c1e9a17():
    """Example: ship, # path: disable and its reason, then an if on
    log.verbose whose body holds # path: enable before an if on
    order['express'].
    A statement is analysed whole or not at all. So one that starts
    between the comments and ends after the # path: enable is refused,
    naming its line."""
    source = SHIP_DISABLED_OPENING + source_of(
        "        # path: enable",
        "        if order['express']:",
        "            order['days'] = 1",
        "    return order",
    )
    assert _shipping_refusal(source) == (
        "src/shipping.py:4 the statement starting here ends after its"
        " # path: enable"
    )


def test_5c1e9a19():
    """Example: ship, an assert whose test is an or and whose message is a
    conditional expression, then an if on order.rush.
    An assert states what its author holds can never be false, so no test
    can drive its false paths: it is not measured, neither its test nor
    its message holding a decision. The if after it is one."""
    assert list(decisions(SHIP_ASSERTED, "k.py")) == ["k.py:3:4"]


def test_5c1e9a1a():
    """Example: grade, a match of two cases, the second's body an if.
    A match's Condition holds where each case's body is written, first
    statement to last, case by case, so a flow can place a row in the
    case holding it from the decision alone."""
    source = source_of(
        "def grade(score, bonus):",
        "    match score:",
        "        case 1:",
        "            return 'low'",
        "        case _:",
        "            if bonus:",
        "                return 'high'",
        "    return 'mid'",
    )
    assert decisions(source, "k.py")["k.py:2:4"].cases == (
        (4, 12, 4, 24),
        (6, 12, 7, 29),
    )


def test_5c1e9a1f():
    """Example: ship, an if and a for, its tokens asked for twice.
    A source is tokenized once, however many of its keywords and comments
    are read from it, as instrumenting a file reads them many times."""
    source = source_of(
        "def ship(orders, express):",
        "    for order in orders:",
        "        if express and order.paid:",
        "            order.send()  # today",
    )
    assert manifest.tokens(source) is manifest.tokens(source)
