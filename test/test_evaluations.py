import random

import pytest

from path_coverage import decision_paths, manifest
from path_coverage.evaluations import (
    Answer,
    Begin,
    LIMIT,
    REMEMBERED,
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
    Shape,
    Unmatched,
)
from path_coverage.tally import NO_TEST, Tally
from sources import DRAIN, DRAIN_LOOPS, KIND, SIZE, TOTAL, source_of
from tallies import untested


def _one_pass(loop, decision, outcome):
    """The step of the loop named loop that made one pass, its way the
    one-leaf decision named decision with outcome."""
    return (loop, ("1 item",), frozenset({((decision, (outcome,)),)}))


def _shape(source, decision):
    """The Shape of the decision named decision in source, a file k.py, its
    possible paths as the manifest gives them."""
    condition = manifest.decisions(source, "k.py")[decision]
    return Shape(decision, decision_paths.possible(condition))


def _run(evaluations, *events):
    """Logs each of events, (frame, actions), on evaluations, then
    rebuilds them; returns evaluations."""
    evaluations.log.extend(events)
    evaluations.flush()
    return evaluations


def _ended(evaluations, *events):
    """_run's evaluations, of events, then closed, as at the run's end, so
    every way under way is counted."""
    _run(evaluations, *events).close()
    return evaluations


TRAILS = source_of(
    "def is_new(trail_id, trails):",
    "    while ok(trail_id) and new(trail_id): break",
)


def test_3c9e5101():
    """Example: ok(id) and new(id), evaluated twice in one frame: true then
    false, then false.
    Each evaluation's path is counted once it is complete, and each leaf's
    outcomes are counted as they happen."""
    shape = _shape(TRAILS, "k.py:2:23")
    ran = _run(
        Evaluations(),
        (7, (Outcome(shape, 0, True),)),
        (7, (Outcome(shape, 1, False),)),
        (7, (Outcome(shape, 0, False),)),
    )
    assert ran.decision_paths == {
        "k.py:2:23": {(True, False): untested(1), (False, None): untested(1)}
    }
    assert ran.counts == {
        ("k.py:2:23", 0): {"truthy": untested(1), "falsy": untested(1)},
        ("k.py:2:23", 1): {"truthy": untested(0), "falsy": untested(1)},
    }


def test_3c9e5102():
    """Example: ok(id) and new(id), its new calling is_new again, so a
    second frame evaluates the same decision inside the first's evaluation.
    Each frame's evaluation is its own, so the paths do not mix."""
    shape = _shape(TRAILS, "k.py:2:23")
    ran = _run(
        Evaluations(),
        (1, (Outcome(shape, 0, True),)),
        (2, (Outcome(shape, 0, True),)),
        (2, (Outcome(shape, 1, True),)),
        (1, (Outcome(shape, 1, False),)),
    )
    assert ran.decision_paths == {
        "k.py:2:23": {(True, True): untested(1), (True, False): untested(1)}
    }


def test_3c9e5103():
    """Example: ok(id) true, then new(id) raises; then, in the same frame,
    ok(id) false.
    The evaluation that raised never completes, so its path is not
    counted, though ok's outcome is."""
    shape = _shape(TRAILS, "k.py:2:23")
    ran = _run(
        Evaluations(),
        (3, (Outcome(shape, 0, True),)),
        (3, (Outcome(shape, 0, False),)),
    )
    assert ran.decision_paths == {"k.py:2:23": {(False, None): untested(1)}}
    assert ran.counts == {
        ("k.py:2:23", 0): {"truthy": untested(1), "falsy": untested(1)}
    }


def test_3c9e5104():
    """Example: return member and vip, member true, vip false as the call
    around it counts it; then member false.
    The last operand's outcome, from its call, completes the evaluation
    its branch began."""
    shape = _shape(
        source_of(
            "def f(member, vip):",
            "    while member and vip: break",
        ),
        "k.py:2:17",
    )
    ran = _run(
        Evaluations(),
        (5, (Outcome(shape, 0, True),)),
        (5, (Outcome(shape, 1, False),)),
        (5, (Outcome(shape, 0, False),)),
    )
    assert ran.decision_paths == {
        "k.py:2:17": {(True, False): untested(1), (False, None): untested(1)}
    }
    assert ran.counts[("k.py:2:17", 1)] == {
        "truthy": untested(0),
        "falsy": untested(1),
    }


def test_3c9e5107():
    """Example: size's match, given 5 items: case count reached, its guard
    false, then case _.
    Reaching a case's guard or body matches its pattern, and every earlier
    pattern not yet matched did not match."""
    shape = _shape(SIZE, "k.py:2:4")
    ran = _run(
        Evaluations(),
        (8, (Matched(shape, 2, (0, 1)),)),
        (8, (Outcome(shape, 3, False),)),
        (8, (Matched(shape, 4, (0, 1, 2)),)),
        (8, (Matched(shape, 0, ()),)),
    )
    assert ran.decision_paths == {
        "k.py:2:4": {
            (False, False, True, False, True): untested(1),
            (True, None, None, None, None): untested(1),
        }
    }
    assert ran.counts[("k.py:2:4", 2)] == {
        "truthy": untested(1),
        "falsy": untested(0),
    }
    assert ran.counts[("k.py:2:4", 1)] == {
        "truthy": untested(0),
        "falsy": untested(1),
    }


def test_3c9e5108():
    """Example: label's match, no case of which matches anything: a plain
    order, then a small gold one, then a silver one, whose body done, the
    code after the match is reached.
    When no case matches, every pattern not yet matched did not, whether
    or not an earlier one matched with its guard false. The code after the
    match is reached as well when a case was taken, its evaluation
    complete, so it opens none."""
    shape = _shape(KIND, "k.py:2:4")
    ran = _run(
        Evaluations(),
        (9, (Opened(shape),)),
        (9, (Unmatched(shape, (0, 2)),)),
        (9, (Opened(shape),)),
        (9, (Matched(shape, 0, ()),)),
        (9, (Outcome(shape, 1, False),)),
        (9, (Unmatched(shape, (0, 2)),)),
        (9, (Opened(shape),)),
        (9, (Matched(shape, 2, (0,)),)),
        (9, (Unmatched(shape, (0, 2)),)),
    )
    assert ran.decision_paths == {
        "k.py:2:4": {
            (False, None, False): untested(1),
            (True, False, False): untested(1),
            (False, None, True): untested(1),
        }
    }


LATE = source_of(
    "def any_late(orders):",
    "    return any(o.late for o in orders)",
)


def test_3c9e5109():
    """Example: any(o.late for o in orders), given a prompt order then a
    late one, and given none.
    The items are counted, 0, 1 or 2+, and the last answer is the path's,
    each answer and whether there were items counted as a leaf's outcomes."""
    shape = _shape(LATE, "k.py:2:11")
    ran = _run(
        Evaluations(),
        (4, (Begin(shape),)),
        (4, (Item(shape),)),
        (4, (Answer(shape, False),)),
        (4, (Item(shape),)),
        (4, (Answer(shape, True), End(shape))),
        (4, (Begin(shape),)),
        (4, (End(shape),)),
    )
    assert ran.decision_paths == {
        "k.py:2:11": {
            ("2+ items", True): untested(1),
            ("0 items", None): untested(1),
        }
    }
    assert ran.counts == {
        ("k.py:2:11", 0): {"truthy": untested(1), "falsy": untested(1)},
        ("k.py:2:11", 1): {"truthy": untested(1), "falsy": untested(1)},
    }


def test_3c9e5114():
    """Example: any_late called twice, given one prompt order, then given
    two prompt orders and a late one.
    One item is counted as 1, three as 2+; leaf 0 is true for each, as
    each was given items. Each call's way holds its any's path as a step."""
    shape = _shape(LATE, "k.py:2:11")
    evaluations = Evaluations()
    evaluations.loops.update({"k.py:2:11": ()})
    _ended(
        evaluations,
        (
            (5, 1),
            (
                Enter("k.py:1:0"),
                Begin(shape),
                Item(shape),
                Answer(shape, False),
                End(shape),
            ),
        ),
        ((6, 1), (Enter("k.py:1:0"), Begin(shape))),
        (
            (6, 1),
            (
                Item(shape),
                Answer(shape, False),
                Item(shape),
                Answer(shape, False),
            ),
        ),
        ((6, 1), (Item(shape), Answer(shape, True), End(shape))),
    )
    assert evaluations.decision_paths == {
        "k.py:2:11": {
            ("1 item", False): untested(1),
            ("2+ items", True): untested(1),
        }
    }
    assert evaluations.counts == {
        ("k.py:2:11", 0): {"truthy": untested(2), "falsy": Tally()},
        ("k.py:2:11", 1): {"truthy": untested(1), "falsy": untested(3)},
    }
    assert evaluations.ways == {
        "k.py:1:0": {
            (("k.py:2:11", ("1 item", False)),): untested(1),
            (("k.py:2:11", ("2+ items", True)),): untested(1),
        }
    }


def test_3c9e510a():
    """Example: ship's return reached twice
    reached holds each statement's runs; one never reached has none."""
    ran = _run(
        Evaluations(), (2, (Reach("k.py:3:4"),)), (2, (Reach("k.py:3:4"),))
    )
    assert ran.reached == {"k.py:3:4": untested(2)}


def test_3c9e5113():
    """Example: ship called once in test_ships_rush, then twice in
    test_ships_post. Each test's events are still logged, not rebuilt, as
    it ends.
    Switching tests rebuilds the log and ends every way under way first,
    so each reach and each way counts under the test that made it."""
    rush = "test/test_ship.py::test_ships_rush"
    post = "test/test_ship.py::test_ships_post"
    evaluations = Evaluations()
    evaluations.loops.update({"k.py:3:4": ()})
    evaluations.switch(rush)
    evaluations.note(2, (Enter("k.py:1:0"), Reach("k.py:3:4")))
    evaluations.switch(post)
    evaluations.note(5, (Enter("k.py:1:0"), Reach("k.py:3:4")))
    evaluations.note(6, (Enter("k.py:1:0"), Reach("k.py:3:4")))
    evaluations.switch(NO_TEST)
    assert evaluations.log == []
    assert evaluations.reached == {
        "k.py:1:0": Tally({rush: 1, post: 2}),
        "k.py:3:4": Tally({rush: 1, post: 2}),
    }
    assert evaluations.ways == {
        "k.py:1:0": {(("k.py:3:4",),): Tally({rush: 1, post: 2})}
    }


def test_3c9e5116():
    """Example: ok(id) and new(id), ok's outcome noted as None, as a
    lost outcome would be. Only True and False are outcomes, so counting
    it fails loudly rather than counting it as false."""
    shape = _shape(TRAILS, "k.py:2:23")
    with pytest.raises(KeyError) as raised:
        _run(Evaluations(), (7, (Outcome(shape, 0, None),)))
    assert raised.value.args == (None,)


def test_3c9e510c():
    """Example: ok(id) and new(id), new's outcome seen in a frame whose ok
    was never seen, as when measuring started inside the evaluation.
    No possible path agrees, so the evaluation is dropped, though new's
    outcome is counted."""
    shape = _shape(TRAILS, "k.py:2:23")
    ran = _run(Evaluations(), (6, (Outcome(shape, 1, True),)))
    assert ran.decision_paths == {}
    assert ran.counts == {
        ("k.py:2:23", 1): {"truthy": untested(1), "falsy": untested(0)}
    }


def test_3c9e510b():
    """Example: Evaluations(limit=2), noting two events.
    The log is rebuilt as soon as it holds limit events, so a long run
    never holds every event it saw."""
    shape = _shape(TRAILS, "k.py:2:23")
    evaluations = Evaluations(limit=2)
    evaluations.note(1, (Outcome(shape, 0, True),))
    assert evaluations.log == [(1, (Outcome(shape, 0, True),))]
    evaluations.note(1, (Outcome(shape, 1, True),))
    assert evaluations.log == []
    assert evaluations.decision_paths == {
        "k.py:2:23": {(True, True): untested(1)}
    }


# Where each of TOTAL's rows runs: the loops holding it, outermost first.
TOTAL_LOOPS = {"k.py:3:4": (), "k.py:4:8": ("k.py:3:4",), "k.py:6:4": ()}


def _looped(source, decision, loops):
    """(the Shape of decision in source, a fresh Evaluations told loops,
    {row: the loops holding it}), for a test feeding it the events of a
    call of a function whose rows run inside loops."""
    evaluations = Evaluations()
    evaluations.loops.update(loops)
    return _shape(source, decision), evaluations


def _paid(shape, *paid):
    """The events of one pass of total's for per order, paid or not."""
    return [
        event
        for each in paid
        for event in ((1, (Pass("k.py:3:4"),)), (1, (Outcome(shape, 0, each),)))
    ]


def test_3c9e510d():
    """Example: total called on 3 orders, paid, unpaid, paid; then on 1
    paid order; then on none.
    A call's way holds its loop once, as 0, 1 or 2+ items, however many
    passes it made, with the set of ways its passes took, so a call
    witnesses each of them. Each pass's own way is counted on the loop.
    The ways kept never grow with the passes made, only with the body's
    distinct ways."""
    shape, evaluations = _looped(TOTAL, "k.py:4:8", TOTAL_LOOPS)
    for orders in ((True, False, True), (True,), ()):
        evaluations.log.append((1, (Enter("k.py:1:0"),)))
        evaluations.log.extend(_paid(shape, *orders))
        evaluations.log += [
            (1, (Exhausted("k.py:3:4"),)),
            (1, (Reach("k.py:6:4"),)),
        ]
    evaluations.flush()
    evaluations.close()
    paid, unpaid = (("k.py:4:8", (True,)),), (("k.py:4:8", (False,)),)
    assert evaluations.ways == {
        "k.py:1:0": {
            (
                ("k.py:3:4", ("2+ items",), frozenset({paid, unpaid})),
                ("k.py:6:4",),
            ): untested(1),
            (
                ("k.py:3:4", ("1 item",), frozenset({paid})),
                ("k.py:6:4",),
            ): untested(1),
            (("k.py:3:4", ("0 items",), frozenset()), ("k.py:6:4",)): untested(
                1
            ),
        },
        "k.py:3:4": {
            (("k.py:4:8", (True,)),): untested(3),
            (("k.py:4:8", (False,)),): untested(1),
        },
    }


RESTOCK = source_of(
    "def restock(shelves):",
    "    for shelf in shelves:",
    "        for item in shelf:",
    "            if item.low:",
    "                break",
    "        if shelf.full:",
    "            shelf.tidy()",
    "    return None",
)


def test_3c9e5115():
    """Example: restock of one full shelf holding one low item: a for over
    shelves, holding a for over items, left by a break on a low one, then
    an if on the shelf.
    The inner for, left with no Exhausted, is closed by the shelf's if,
    the next step of the outer pass, and its pass is counted on it. The
    outer pass holds it, as 1 item, then the if; the call holds the outer
    for, as 1 item."""
    loops = {
        "k.py:2:4": (),
        "k.py:3:8": ("k.py:2:4",),
        "k.py:4:12": ("k.py:2:4", "k.py:3:8"),
        "k.py:6:8": ("k.py:2:4",),
        "k.py:8:4": (),
    }
    low, full = _shape(RESTOCK, "k.py:4:12"), _shape(RESTOCK, "k.py:6:8")
    evaluations = Evaluations()
    evaluations.loops.update(loops)
    _ended(
        evaluations,
        (1, (Enter("k.py:1:0"),)),
        (1, (Pass("k.py:2:4"),)),
        (1, (Pass("k.py:3:8"),)),
        (1, (Outcome(low, 0, True),)),
        (1, (Outcome(full, 0, True),)),
        (1, (Exhausted("k.py:2:4"),)),
        (1, (Reach("k.py:8:4"),)),
    )
    ordered = (("k.py:4:12", (True,)),)
    shelf = (
        ("k.py:3:8", ("1 item",), frozenset({ordered})),
        ("k.py:6:8", (True,)),
    )
    assert evaluations.ways == {
        "k.py:1:0": {
            (
                ("k.py:2:4", ("1 item",), frozenset({shelf})),
                ("k.py:8:4",),
            ): untested(1)
        },
        "k.py:2:4": {shelf: untested(1)},
        "k.py:3:8": {ordered: untested(1)},
    }


FIRST_LATE = source_of(
    "def first_late(orders):",
    "    for order in orders:",
    "        if order.late:",
    "            return order",
    "    return None",
)

# Where each of FIRST_LATE's rows runs: the loops holding it, outermost
# first.
FIRST_LATE_LOOPS = {
    "k.py:2:4": (),
    "k.py:3:8": ("k.py:2:4",),
    "k.py:4:12": ("k.py:2:4",),
    "k.py:5:4": (),
}


def test_3c9e510e():
    """Example: first_late of a prompt order then a late one, its return
    inside the for; then first_late of 1 prompt order.
    A loop left by a return, no Exhausted seen, ends with its call: its
    last pass is counted, and the call's way holds it."""
    shape, evaluations = _looped(FIRST_LATE, "k.py:3:8", FIRST_LATE_LOOPS)
    _ended(
        evaluations,
        (2, (Enter("k.py:1:0"),)),
        (2, (Pass("k.py:2:4"),)),
        (2, (Outcome(shape, 0, False),)),
        (2, (Pass("k.py:2:4"),)),
        (2, (Outcome(shape, 0, True),)),
        (2, (Reach("k.py:4:12"),)),
        (2, (Enter("k.py:1:0"),)),
        (2, (Pass("k.py:2:4"),)),
        (2, (Outcome(shape, 0, False),)),
        (2, (Exhausted("k.py:2:4"),)),
        (2, (Reach("k.py:5:4"),)),
    )
    prompt, late = (
        (("k.py:3:8", (False,)),),
        (("k.py:3:8", (True,)), ("k.py:4:12",)),
    )
    assert evaluations.ways == {
        "k.py:1:0": {
            (("k.py:2:4", ("2+ items",), frozenset({prompt, late})),): untested(
                1
            ),
            (
                ("k.py:2:4", ("1 item",), frozenset({prompt})),
                ("k.py:5:4",),
            ): untested(1),
        },
        "k.py:2:4": {
            (("k.py:3:8", (False,)),): untested(2),
            (("k.py:3:8", (True,)), ("k.py:4:12",)): untested(1),
        },
    }


AUDIT = source_of(
    "def audit(orders, refunds):",
    "    for order in orders:",
    "        if order.late:",
    "            break",
    "    for refund in refunds:",
    "        if refund.big:",
    "            return refund",
)


def test_3c9e5110():
    """Example: audit of a late order, its first for left by a break, then
    of a small refund.
    A pass of a loop after it closes the loop before it, though no row
    outside both ran between them: each holds its own pass's way."""
    late, big = _shape(AUDIT, "k.py:3:8"), _shape(AUDIT, "k.py:6:8")
    evaluations = Evaluations()
    evaluations.loops.update(
        {
            "k.py:2:4": (),
            "k.py:3:8": ("k.py:2:4",),
            "k.py:5:4": (),
            "k.py:6:8": ("k.py:5:4",),
        }
    )
    _ended(
        evaluations,
        (4, (Enter("k.py:1:0"),)),
        (4, (Pass("k.py:2:4"),)),
        (4, (Outcome(late, 0, True),)),
        (4, (Pass("k.py:5:4"),)),
        (4, (Outcome(big, 0, False),)),
        (4, (Exhausted("k.py:5:4"),)),
    )
    assert evaluations.ways == {
        "k.py:1:0": {
            (
                _one_pass("k.py:2:4", "k.py:3:8", True),
                _one_pass("k.py:5:4", "k.py:6:8", False),
            ): untested(1)
        },
        "k.py:2:4": {(("k.py:3:8", (True,)),): untested(1)},
        "k.py:5:4": {(("k.py:6:8", (False,)),): untested(1)},
    }


SPANS = source_of(
    "def within(inner, outer):",
    "    while outer[0] <= inner[0] and inner[1] <= outer[1]: break",
    "",
    "def span(parts):",
    "    return tuple(-1 if part is None else part for part in parts)",
)


def test_3c9e5112():
    """Example: drain given a queue of one truthy item and a limit of 5:
    its test true, one pass, its test false, then its return.
    The while's test steps the call's way once, as first run: each later
    run repeats the loop's fork, so takes no step, though its path is
    counted. The loop steps the way as its passes end, as a for does."""
    test, popped = _shape(DRAIN, "k.py:3:16"), _shape(DRAIN, "k.py:4:8")
    evaluations = Evaluations()
    evaluations.loops.update(DRAIN_LOOPS)
    evaluations.repeats.update({"k.py:3:16": "k.py:3:4"})
    _ended(
        evaluations,
        (1, (Enter("k.py:1:0"),)),
        (1, (Outcome(test, 0, True), Outcome(test, 1, True))),
        (1, (Pass("k.py:3:4"),)),
        (1, (Outcome(popped, 0, True),)),
        (1, (Outcome(test, 0, False),)),
        (1, (Exhausted("k.py:3:4"),)),
        (1, (Reach("k.py:6:4"),)),
    )
    pass_way = (("k.py:4:8", (True,)),)
    assert evaluations.ways == {
        "k.py:1:0": {
            (
                ("k.py:3:16", (True, True)),
                ("k.py:3:4", ("1 item",), frozenset({pass_way})),
                ("k.py:6:4",),
            ): untested(1)
        },
        "k.py:3:4": {pass_way: untested(1)},
    }
    assert evaluations.decision_paths["k.py:3:16"] == {
        (True, True): untested(1),
        (False, None): untested(1),
    }


def test_3c9e5111():
    """Example: within called, then span's generator expression run in a
    frame of the id within's frame had, as CPython reuses a finished
    frame's id, its code another.
    Events are kept apart by frame and code together, so the generator
    expression's never join within's way, which holds only its own steps."""
    within, part = _shape(SPANS, "k.py:2:31"), _shape(SPANS, "k.py:5:20")
    evaluations = Evaluations()
    evaluations.loops.update({"k.py:2:31": (), "k.py:5:20": ()})
    _ended(
        evaluations,
        ((6, 1), (Enter("k.py:1:0"),)),
        ((6, 1), (Outcome(within, 0, False),)),
        ((6, 2), (Outcome(part, 0, True),)),
        ((6, 2), (Outcome(part, 0, False),)),
    )
    assert evaluations.ways == {
        "k.py:1:0": {(("k.py:2:31", (False, None)),): untested(1)}
    }


def test_3c9e510f():
    """Example: a loop like first_late's, its if's body a break, so its
    return None follows, given one late order.
    A loop left by a break, no Exhausted seen, ends at the next row
    outside it, which follows it on the call's way."""
    shape, evaluations = _looped(FIRST_LATE, "k.py:3:8", FIRST_LATE_LOOPS)
    _ended(
        evaluations,
        (3, (Enter("k.py:1:0"),)),
        (3, (Pass("k.py:2:4"),)),
        (3, (Outcome(shape, 0, True),)),
        (3, (Reach("k.py:5:4"),)),
    )
    assert evaluations.ways == {
        "k.py:1:0": {
            (
                _one_pass("k.py:2:4", "k.py:3:8", True),
                ("k.py:5:4",),
            ): untested(1)
        },
        "k.py:2:4": {(("k.py:3:8", (True,)),): untested(1)},
    }


def test_3c9e5117():
    """Example: is_new called, ok(id) true, then new(id) raising, then
    is_new called again in a frame of the same id, as CPython reuses a
    finished frame's, its first event an outcome of new(id).
    A call's entry drops every evaluation still open in its frame, as a
    finished call's, so no call completes an evaluation another started;
    each call's way, and each path, is its own."""
    shape = _shape(TRAILS, "k.py:2:23")
    evaluations = Evaluations()
    evaluations.loops.update({"k.py:2:23": ()})
    _ended(
        evaluations,
        (7, (Enter("k.py:1:0"),)),
        (7, (Outcome(shape, 0, True),)),
        (7, (Enter("k.py:1:0"),)),
        (7, (Outcome(shape, 1, False),)),
    )
    assert evaluations.decision_paths == {}
    assert evaluations.ways == {"k.py:1:0": {(): untested(2)}}


def test_3c9e5118():
    """Example: late called, any(o.late for o in orders) given an order
    whose late raises, then late called again in a frame of the same id,
    its first event an item of the any.
    A call's entry drops every block call still open in its frame, as a
    finished call's. So an item that no call of its own began fails
    loudly rather than counting on another call's."""
    shape = _shape(LATE, "k.py:2:11")
    evaluations = Evaluations()
    evaluations.loops.update({"k.py:2:11": ()})
    with pytest.raises(KeyError):
        _run(
            evaluations,
            (4, (Enter("k.py:1:0"), Begin(shape), Item(shape))),
            (4, (Enter("k.py:1:0"), Item(shape))),
        )


def _calls():
    """The events of calls of is_new, of TRAILS, and of any_late, of LATE,
    each a list of each event's actions. is_new's are true then true,
    true then false, false, and true then raising. any_late's are given
    two items, the last late, and given none."""
    trails, late = _shape(TRAILS, "k.py:2:23"), _shape(LATE, "k.py:2:11")
    return [
        [
            (Enter("is_new"),),
            (Outcome(trails, 0, True),),
            (Outcome(trails, 1, first),),
        ]
        for first in (True, False)
    ] + [
        [(Enter("is_new"),), (Outcome(trails, 0, False),)],
        [(Enter("is_new"),), (Outcome(trails, 0, True),)],
        [
            (Enter("any_late"), Begin(late)),
            (Item(late),),
            (Answer(late, False),),
            (Item(late),),
            (Answer(late, True), End(late)),
        ],
        [(Enter("any_late"), Begin(late), End(late))],
    ]


def _script(seed):
    """A run's events, by seed: tests each switched to, then each event of
    calls of _calls(), as (frame, actions). The calls are in frames 1 to
    3, the events of calls in different frames interleaved, as calls
    nested in one another are. Each test but the last may leave calls under way,
    their later events the next test's, as a generator's are when one
    test leaves it for another."""
    chooser = random.Random(seed)
    calls = _calls()
    script = []
    pending = {frame: [] for frame in (1, 2, 3)}
    for test in ("t1", "t2", "t3"):
        script.append(test)
        for _ in range(chooser.randrange(12, 40)):
            frame = chooser.choice(list(pending))
            pending[frame].extend(chooser.choice(calls))
        while any(pending.values()) and (
            test == "t3" or chooser.random() > 0.02
        ):
            frame = chooser.choice([at for at, left in pending.items() if left])
            script.append((frame, pending[frame].pop(0)))
    return script


def _counted(evaluations):
    """evaluations' every count, as the reports carry them."""
    return (
        evaluations.counts,
        evaluations.decision_paths,
        evaluations.reached,
        evaluations.ways,
    )


@pytest.mark.parametrize("seed", range(40))
def test_3c9e5119(seed):
    """Property: random runs of is_new and any_late, each test calling
    them in three frames, their events interleaved. The log is flushed as
    each test switches, and as it fills, every 7 or 50 events, or never.
    The counts of 2 sequences of a call's events are kept at once, or of
    many.
    Flushing counts every event as applying each action in the order
    logged does, whatever repeats the log holds, wherever a flush cuts
    it, and whatever counts are kept."""
    loops = {"is_new": (), "any_late": (), "k.py:2:23": (), "k.py:2:11": ()}
    flushed = Evaluations(
        limit=(7, 50, LIMIT)[seed % 3], remembered=(2, REMEMBERED)[seed % 2]
    )
    in_order = Evaluations()
    for evaluations in (flushed, in_order):
        evaluations.loops.update(loops)
    for event in _script(seed):
        if isinstance(event, str):
            flushed.switch(event)
            in_order.close()
            in_order.test = event
        else:
            flushed.note(*event)
            frame, actions = event
            for action in actions:
                action.apply(in_order, frame)
    flushed.switch(NO_TEST)
    in_order.close()
    assert _counted(flushed) == _counted(in_order)
