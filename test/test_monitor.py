import ast
import functools
import gc
import inspect
import itertools
import sys
import textwrap
import threading
import weakref
from types import SimpleNamespace

import pytest

from path_coverage import (
    code_map,
    frames,
    inserted_records,
    monitor,
    rewrite,
    scopes,
    source_map,
)
from path_coverage.evaluations import Enter, Evaluations
from path_coverage.source_file import File
from measured_runs import measured_run
from sources import (
    COPIED,
    FEE_OPENING,
    FIRST_SMALL,
    GLOBAL_FLAG_OPENING,
    KIND_OPENING,
    source_of,
)
from tallies import untested

DISABLE = sys.monitoring.DISABLE


def _measured(source, name, path="k.py"):
    """(the function named name, the Evaluations measuring it) once source,
    the file path, is instrumented and has run as a module."""
    evaluations = Evaluations()
    code, record = monitor.instrument(
        source, path, path, evaluations, monitor.compiled, scopes.whole(source)
    )
    namespace = {inserted_records.NAME: record}
    exec(code, namespace)  # noqa: S102 - running the measured code is the point
    return namespace[name], evaluations


def _rebuilt(evaluations):
    """evaluations, every event logged so far rebuilt."""
    evaluations.flush()
    return evaluations


def _labelled(label, orders):
    """What label gives each of orders, (kind, big), as an order."""
    return [label(SimpleNamespace(kind=kind, big=big)) for kind, big in orders]


CAN_ATTEST = source_of(
    "def can_attest(user, flow):",
    "    return user.active and (user.admin or flow.public)",
)


def test_d86a1f01():
    """Example: user.active and (user.admin or flow.public), with active,
    not admin, and a public flow.
    Each leaf a branch tests gives its outcome. flow.public, the last
    operand, is returned, its truth tested by no branch, so it is no
    leaf. The value is unchanged."""
    can_attest, evaluations = _measured(
        CAN_ATTEST, "can_attest", "src/model/flow.py"
    )
    assert (
        can_attest(
            SimpleNamespace(active=True, admin=False),
            SimpleNamespace(public="yes"),
        )
        == "yes"
    )
    assert _rebuilt(evaluations).decision_paths == {
        "src/model/flow.py:2:23": {(True, False): untested(1)}
    }


def test_d86a1f02():
    """Example: the same condition with an inactive user.
    The condition short-circuits after its first leaf, so the leaves it
    skips are never counted, and stay None on its path."""
    can_attest, evaluations = _measured(
        CAN_ATTEST, "can_attest", "src/model/flow.py"
    )
    assert can_attest(SimpleNamespace(active=False, admin=True), None) is False
    assert _rebuilt(evaluations).decision_paths == {
        "src/model/flow.py:2:23": {(False, None): untested(1)}
    }
    assert list(evaluations.counts) == [("src/model/flow.py:2:23", 0)]


def test_d86a1f03():
    """Example: user.admin or flow.public if user.active else False, called
    twice.
    The conditional expression is one decision: its predicate leaf 0, the
    then arm's `or` leaf 1, its last operand being returned, so no leaf.
    The values that it returns are unchanged."""
    source = source_of(
        "def can_see(user, flow):",
        "    return user.admin or flow.public if user.active else False",
    )
    can_see, evaluations = _measured(source, "can_see", "src/model/flow.py")
    flow = SimpleNamespace(public="yes")
    assert can_see(SimpleNamespace(active=True, admin=False), flow) == "yes"
    assert can_see(SimpleNamespace(active=False, admin=True), flow) is False
    assert _rebuilt(evaluations).decision_paths == {
        "src/model/flow.py:2:37": {
            (True, False): untested(1),
            (False, None): untested(1),
        },
    }


def test_d86a1f04():
    """Example: if order.big and order.new: return 5 / elif order.vip:
    return 6 / return 7, called three ways.
    The if's predicate, the whole and, is one leaf, and the and is a
    decision of its own. The elif is a decision of its own. An arm that
    returns still has its path counted."""
    source = FEE_OPENING + source_of(
        "    elif order.vip:",
        "        return 6",
        "    return 7",
    )
    fee, evaluations = _measured(source, "fee")
    orders = [(True, True, False), (False, False, True), (True, False, False)]
    assert [
        fee(SimpleNamespace(big=b, new=n, vip=v)) for b, n, v in orders
    ] == [5, 6, 7]
    assert _rebuilt(evaluations).decision_paths == {
        "k.py:2:4": {(True,): untested(1), (False,): untested(2)},
        "k.py:2:17": {
            (True, True): untested(1),
            (False, None): untested(1),
            (True, False): untested(1),
        },
        "k.py:4:4": {(True,): untested(1), (False,): untested(1)},
    }


def test_d86a1f05():
    """Example: [u.name for u in users if u.active and u.admin], over an
    admin, an inactive user and an active non-admin.
    Each item's path is counted under the filter's if keyword, its test
    one leaf, the and a decision of its own. The names that it keeps are
    unchanged."""
    source = source_of(
        "def admins(users):",
        "    return [u.name for u in users if u.active and u.admin]",
    )
    admins, evaluations = _measured(source, "admins")
    users = [
        SimpleNamespace(name="ann", active=True, admin=True),
        SimpleNamespace(name="bob", active=False, admin=True),
        SimpleNamespace(name="cat", active=True, admin=False),
    ]
    assert admins(users) == ["ann"]
    assert _rebuilt(evaluations).decision_paths == {
        "k.py:2:34": {(True,): untested(1), (False,): untested(2)},
        "k.py:2:46": {
            (True, True): untested(1),
            (False, None): untested(1),
            (True, False): untested(1),
        },
    }


def test_d86a1f06():
    """Example: match order.kind: case "gold" if order.big: return 1 /
    case "silver": return 2, for a big gold, a small gold, a silver and a
    bronze order.
    A small gold order matches gold, fails its guard, then matches nothing;
    a bronze order matches nothing at all. The labels are unchanged."""
    label, evaluations = _measured(KIND_OPENING, "label")
    orders = [
        ("gold", True),
        ("gold", False),
        ("silver", False),
        ("bronze", True),
    ]
    assert _labelled(label, orders) == [1, None, 2, None]
    assert _rebuilt(evaluations).decision_paths == {
        "k.py:2:4": {
            (True, True, None): untested(1),
            (True, False, False): untested(1),
            (False, None, True): untested(1),
            (False, None, False): untested(1),
        }
    }


def test_d86a1f07():
    """Example: the same match with case _ in place of case "silver", for a
    small gold order.
    It is taken, so the path ends with its pattern matched."""
    label, evaluations = _measured(
        KIND_OPENING.replace("case 'silver'", "case _"), "label"
    )
    assert label(SimpleNamespace(kind="gold", big=False)) == 2
    assert _rebuilt(evaluations).decision_paths == {
        "k.py:2:4": {(True, False, True): untested(1)}
    }


def test_d86a1f08():
    """Example: the same match with case "silver" as kind in place of case
    "silver", for a bronze order.
    A last case that names its match still matches only silver, so the
    bronze order's path, no case taken, is counted."""
    label, evaluations = _measured(
        KIND_OPENING.replace("case 'silver'", "case 'silver' as kind"), "label"
    )
    assert label(SimpleNamespace(kind="bronze", big=True)) is None
    assert _rebuilt(evaluations).decision_paths == {
        "k.py:2:4": {(False, None, False): untested(1)}
    }


def test_d86a1f09():
    """Example: a generator suspended inside an if's and, at its yield,
    then resumed in another thread.
    The evaluation is kept by the generator's frame, wherever it resumes,
    so its path is counted: a true, and the value sent, 5, true.
    The generator gives what it would unmeasured."""
    source = source_of(
        "def ask(a):",
        '    if a and (yield "asked"):',
        '        yield "yes"',
    )
    ask, evaluations = _measured(source, "ask")
    asking = ask(True)
    assert next(asking) == "asked"
    answers = []
    thread = threading.Thread(target=lambda: answers.append(asking.send(5)))
    thread.start()
    thread.join(5)
    assert answers == ["yes"]
    assert _rebuilt(evaluations).decision_paths == {
        "k.py:2:4": {(True,): untested(1)},
        "k.py:2:9": {(True, True): untested(1)},
    }


def test_d86a1f18():
    """Example: first_small, a match the last statement of its for's body,
    for orders of size 2 then 1.
    The size 2 order takes no case, going on round the loop; the size 1
    order takes the case. Each path is counted. The result is unchanged."""
    first_small, evaluations = _measured(FIRST_SMALL, "first_small")
    orders = [SimpleNamespace(size=2), SimpleNamespace(size=1)]
    assert first_small(orders) is orders[1]
    assert _rebuilt(evaluations).decision_paths == {
        "k.py:3:8": {(False,): untested(1), (True,): untested(1)}
    }


SMALL = source_of(
    "def small(order):",
    "    match order.size:",
    "        case 1 | 2:",
    "            return True",
    "    return False",
)


def test_d86a1f19():
    """Example: small, a match whose one case is an or-pattern, 1 | 2, for
    orders of size 1, 2 and 3.
    The first alternative failing goes on to the second, so only size 3,
    failing both, takes no case. Each path is counted."""
    small, evaluations = _measured(SMALL, "small")
    assert [small(SimpleNamespace(size=size)) for size in (1, 2, 3)] == [
        True,
        True,
        False,
    ]
    assert _rebuilt(evaluations).decision_paths == {
        "k.py:2:4": {(True,): untested(2), (False,): untested(1)}
    }


LABEL = source_of(
    "def label(order):",
    "    match order.kind:",
    '        case "gold":',
    "            return 1",
    '        case "silver" if order.big:',
    "            return 2",
    "    return 3",
)


def test_d86a1f1a():
    """Example: label, a match whose last case has a pattern and a guard,
    for a gold order, a big silver, a small silver and a bronze.
    The small silver order fails the last guard, the bronze order its
    pattern, so each takes no case. Each path is counted."""
    label, evaluations = _measured(LABEL, "label")
    orders = [
        ("gold", True),
        ("silver", True),
        ("silver", False),
        ("bronze", True),
    ]
    assert _labelled(label, orders) == [1, 2, 3, 3]
    assert _rebuilt(evaluations).decision_paths == {
        "k.py:2:4": {
            (True, None, None): untested(1),
            (False, True, True): untested(1),
            (False, True, False): untested(1),
            (False, False, None): untested(1),
        }
    }


LATE = source_of(
    "def late(orders):",
    "    return any(o.late for o in orders)",
)


def test_d86a1f0a():
    """Example: any(o.late for o in orders), for no orders, two on time,
    then one late.
    Its items are counted, and each answer noted, the last one where any
    stopped. The values that it returns are unchanged."""
    late, evaluations = _measured(LATE, "late")
    on_time, overdue = SimpleNamespace(late=False), SimpleNamespace(late=True)
    assert [late([]), late([on_time, on_time]), late([overdue])] == [
        False,
        False,
        True,
    ]
    assert _rebuilt(evaluations).decision_paths == {
        "k.py:2:11": {
            ("0 items", None): untested(1),
            ("2+ items", False): untested(1),
            ("1 item", True): untested(1),
        },
    }


def test_d86a1f0b():
    """Example: any(o.late for o in orders) in a module defining its own
    any, which counts late orders.
    That any is not the builtin, so its call is no decision; only its own
    filter's paths are counted. It returns the module's own answer."""
    source = source_of(
        "def any(answers):",
        "    return sum(1 for answer in answers if answer)",
        "",
        "def late(orders):",
        "    return any(o.late for o in orders)",
    )
    late, evaluations = _measured(source, "late")
    assert late([SimpleNamespace(late=True), SimpleNamespace(late=True)]) == 2
    assert list(_rebuilt(evaluations).decision_paths) == ["k.py:2:39"]


def test_d86a1f0c():
    """Example: fee with a docstring, then if not rates: return 0, a
    write, if member: total -= 5 and a return, called three ways.
    fee's entry is reached on each call, by its def's decision, and each
    other statement each time it runs, by its name, an arm's too. The early
    return skips the statements after it."""
    source = source_of(
        "def fee(rates, member):",
        '    """The fee."""',
        "    if not rates:",
        "        return 0",
        "    total = 100",
        "    if member:",
        "        total -= 5",
        "    return total",
    )
    fee, evaluations = _measured(source, "fee")
    assert [fee([], True), fee([1], True), fee([1], False)] == [0, 95, 100]
    assert _rebuilt(evaluations).reached == {
        "k.py:1:0": untested(3),
        "k.py:3:4": untested(3),
        "k.py:4:8": untested(1),
        "k.py:5:4": untested(2),
        "k.py:6:4": untested(2),
        "k.py:7:8": untested(1),
        "k.py:8:4": untested(2),
    }
    assert evaluations.decision_paths["k.py:6:4"] == {
        (True,): untested(1),
        (False,): untested(1),
    }


def test_d86a1f0d():
    """Example: depth(1), whose and's second leaf calls depth(0), whose
    first leaf raises, caught back in the outer leaf.
    The inner evaluation raised, so is never counted; the outer one, kept
    by its own frame, completes with the value attempt gives, so its path
    is, as is the conditional expression testing it. The if in check is
    counted both ways."""
    source = source_of(
        "def check(n):",
        "    if n == 0:",
        "        raise ValueError(n)",
        "    return True",
        "def attempt(call):",
        "    try:",
        "        return call()",
        "    except ValueError:",
        "        return False",
        "def depth(n):",
        "    return True if check(n) and attempt(lambda: depth(n - 1))"
        " else False",
    )
    depth, evaluations = _measured(source, "depth")
    assert depth(1) is False
    assert _rebuilt(evaluations).decision_paths == {
        "k.py:2:4": {(False,): untested(1), (True,): untested(1)},
        "k.py:11:28": {(True, False): untested(1)},
        "k.py:11:16": {(False,): untested(1)},
    }


def test_d86a1f0e():
    """Example: describe, a function whose body is its docstring alone,
    called once, and stub, whose body is ... alone.
    Each call is counted at the function's entry."""
    source = source_of(
        "def describe():",
        '    """Describes nothing."""',
        "def stub():",
        "    ...",
    )
    describe, evaluations = _measured(source, "describe")
    describe()
    describe.__globals__["stub"]()
    assert _rebuilt(evaluations).reached == {
        "k.py:1:0": untested(1),
        "k.py:3:0": untested(1),
    }


def test_d86a1f0f():
    """Example: 1 if a and b else (2 if c else 3), called with a and b
    true, then with a false and c true.
    The and that is the outer conditional expression's whole predicate is
    a decision of its own, as is the conditional expression in its else
    arm, each as the manifest names it."""
    source = source_of(
        "def pick(a, b, c):",
        "    return 1 if a and b else (2 if c else 3)",
    )
    pick, evaluations = _measured(source, "pick")
    assert [pick(True, True, False), pick(False, True, True)] == [1, 2]
    assert _rebuilt(evaluations).decision_paths == {
        "k.py:2:13": {(True,): untested(1), (False,): untested(1)},
        "k.py:2:18": {(True, True): untested(1), (False, None): untested(1)},
        "k.py:2:32": {(True,): untested(1)},
    }


def test_d86a1f10():
    """Example: FLAG = a and b, FLAG declared global, called with a true
    and b true
    b, the last operand, is written, its truth tested by no branch, so it
    is no leaf: the and's path is a's alone."""
    source = GLOBAL_FLAG_OPENING + source_of("    FLAG = a and b")
    flag, evaluations = _measured(source, "flag")
    flag(True, "yes")
    assert _rebuilt(evaluations).decision_paths == {
        "k.py:5:13": {(True,): untested(1)}
    }


def test_d86a1f15():
    """Example: t += len(f"{a or b}") and t += (0 < t < 3) or b, called
    twice.
    An and/or's last operand, inside an f-string or a write, is no leaf,
    its truth tested by no branch; a chained comparison whose value is an
    and/or's operand is counted once, by that and/or's test of it."""
    source = source_of(
        "def run(a, b, t):",
        '    t += len(f"{a or b}")',
        "    t += (0 < t < 3) or b",
        "    return t",
    )
    run, evaluations = _measured(source, "run")
    assert [run(False, True, 0), run(True, False, 1)] == [5, 5]
    assert _rebuilt(evaluations).decision_paths == {
        "k.py:2:18": {(False,): untested(1), (True,): untested(1)},
        "k.py:3:21": {(False,): untested(2)},
    }
    assert evaluations.reached == {
        "k.py:1:0": untested(2),
        "k.py:2:4": untested(2),
        "k.py:3:4": untested(2),
        "k.py:4:4": untested(2),
    }


def test_d86a1f16():
    """Example: a match whose last case, 2 | _, only raises, after a case
    whose body is an if that raises, then a return; called with True, 5
    and 2.
    Python copies the last case's raise to each of its alternatives, so it
    is counted at each, as is the case's match; the first case is counted
    once, its if's false branch landing back inside it."""
    run, evaluations = _measured(COPIED, "run")
    returned = []
    for p0 in (True, 5, 2):
        try:
            returned.append(run(p0, False, 1))
        except ValueError:
            returned.append("raised")
    assert returned == [1, "raised", "raised"]
    assert _rebuilt(evaluations).decision_paths == {
        "k.py:2:4": {(True, None): untested(1), (False, True): untested(2)},
        "k.py:4:12": {(False,): untested(1)},
    }
    assert evaluations.reached == {
        "k.py:1:0": untested(3),
        "k.py:2:4": untested(3),
        "k.py:4:12": untested(1),
        "k.py:6:12": untested(2),
        "k.py:7:4": untested(1),
    }


MEMBER = source_of(
    "def member(member, vip):",
    "    ok = member and vip",
    "    return probe(ok)",
    "",
    "def fee(total):",
    "    return probe(total)",
)


def _codes(source):
    """(module code, {name: code of each function}) of source, the file
    k.py, once measured, logging on the Evaluations returned third."""
    module = compile(source, "k.py", "exec")
    evaluations = Evaluations()
    monitor.measure(
        module,
        source_map.Source(File.whole("k.py", source)),
        evaluations,
    )
    # A builtin picks out the code objects, as which other constants
    # co_consts holds besides them differs between Python versions.
    functions = {
        code.co_name: code for code in filter(inspect.iscode, module.co_consts)
    }
    return module, functions, evaluations


def test_d86a1f21():
    """Example: member's module measured, then the test's own references
    to its code dropped.
    Its code objects stay alive while measured. Each one's events are
    found by its id, and an id names one object only while that object
    lives. So a code compiled later never takes a measured code's id, and
    with it, that code's events."""
    module, functions, _ = _codes(MEMBER)
    alive = [weakref.ref(code) for code in (module, *functions.values())]
    del module, functions
    gc.collect()
    assert [ref() is not None for ref in alive] == [True, True, True]


def test_d86a1f22():
    """Example: member's module measured, then forgotten.
    Forgetting stops measuring every code object measured so far: member's
    start is then refused as from code never measured, and its code is no
    longer kept alive, so no test can see what another measured."""
    module, functions, _ = _codes(MEMBER)
    member = functions["member"]
    monitor.forget()
    alive = weakref.ref(module)
    with pytest.raises(KeyError):
        monitor._started(member, 0)
    del module, functions, member
    gc.collect()
    assert alive() is None


def _inside(module, name, callbacks, *args):
    """(what callbacks() gives, the id of the frame it is called from),
    called from inside a call of module's function name with args, as
    sys.monitoring calls a callback while the frame its event happened in
    runs. module's own events are off, so only callbacks log."""
    for code in frames.tree(module):
        monitor.MONITORING.set_local_events(monitor._tool, code, 0)
    found = []

    def probe(value):
        """value, having kept what callbacks gives and its caller's frame
        id: the frame of name's call, which calls probe directly."""
        found.append((callbacks(), id(sys._getframe(1))))
        return value

    namespace = {"probe": probe}
    exec(module, namespace)  # noqa: S102 - the test runs the measured code
    namespace[name](*args)
    [result] = found
    return result


def test_d86a1f24(monkeypatch):
    """Example: fee's own code calling the instruction callback at a mark
    of its own, as sys.monitoring calls it from the frame the event
    happened in, with no frame between.
    The event is logged under fee's frame, found two up from where the
    callback notes it, with no walk up the stack."""
    module, functions, evaluations = _codes(MEMBER)
    fee = functions["fee"]
    for code in frames.tree(module):
        monitor.MONITORING.set_local_events(monitor._tool, code, 0)
    marks = monitor._measured[id(fee)].marks
    mark = min(marks)
    walks = []
    monkeypatch.setattr(frames, "running_code", walks.append)
    namespace = {"probe": functools.partial(monitor._instruction, fee)}
    exec(module, namespace)  # noqa: S102 - the test runs the measured code
    assert namespace["fee"](mark) is None
    [(key, actions)] = evaluations.log
    assert [key[1], actions, walks] == [id(fee), marks[mark], []]


def test_d86a1f11():
    """Example: member and fee measured, then each branch and mark
    callback called as sys.monitoring calls it, from inside a call of the
    function whose code the event is in.
    An event that means something is logged by the id of the frame running
    its code and its code's; one that means nothing is disabled where it
    happens; a right branch that goes where its jump does not is ignored."""
    module, functions, evaluations = _codes(MEMBER)
    member, fee = functions["member"], functions["fee"]
    tables = code_map.tables(
        compile(MEMBER, "k.py", "exec"),
        source_map.Source(File.whole("k.py", MEMBER)),
    )
    member_table, fee_table = (
        table for code, table in tables.items() if code.co_name in functions
    )
    jump = min(member_table.left)
    goes_to, _ = member_table.right[jump]
    in_member, member_frame = _inside(
        module,
        "member",
        lambda: [
            monitor._branched_left(member, jump, 0),
            monitor._branched_right(member, jump, goes_to),
            monitor._branched_right(member, jump, goes_to + 2),
            monitor._branched_left(member, 0, 0),
            monitor._branched_right(member, 0, 0),
            monitor._instruction(member, 0),
        ],
        True,
        True,
    )
    in_fee, fee_frame = _inside(
        module,
        "fee",
        lambda: [monitor._instruction(fee, min(fee_table.marks))],
        100,
    )
    assert [in_member, in_fee] == [[None] * 3 + [DISABLE] * 3, [None]]
    assert [frame for frame, _ in evaluations.log] == [
        (member_frame, id(member)),
        (member_frame, id(member)),
        (fee_frame, id(fee)),
    ]
    assert _rebuilt(evaluations).decision_paths == {
        "k.py:2:16": {(False,): untested(1), (True,): untested(1)}
    }
    assert evaluations.reached == {"k.py:6:4": untested(1)}


def test_d86a1f14():
    """Example: the line callback, called for fee's code at line 6, its
    return, where a mark is on its instruction, and at line 5, its def,
    where none is.
    The line event is kept on a line a mark is on, as Python 3.14 drops
    an instruction event at the start of a line once another tool, eg
    coverage.py, disables its own line event there. It is disabled on
    any other line, so it is never seen there again. Its line alone
    decides it, so no frame is looked for."""
    _, functions, _ = _codes(MEMBER)
    fee = functions["fee"]
    assert [monitor._line_started(fee, 6), monitor._line_started(fee, 5)] == [
        None,
        DISABLE,
    ]


def test_d86a1f13():
    """Example: the start callback, for member's code, for the module's,
    and for code never measured.
    member's start logs its entry, counted once the log is rebuilt; the
    module's, no function's, has no flow, so it is disabled: never seen
    again. Only measured code has its events on, so an event from code
    never measured is refused loudly, as no run can send one."""
    module, functions, evaluations = _codes(MEMBER)
    unmeasured = compile(source_of("RATE = 3"), "k.py", "exec")
    member_started, _ = _inside(
        module,
        "member",
        lambda: monitor._started(functions["member"], 0),
        True,
        True,
    )
    started = [member_started, monitor._started(module, 0)]
    assert [started, [actions for _, actions in evaluations.log]] == [
        [None, DISABLE],
        [(Enter("k.py:1:0"),)],
    ]
    with pytest.raises(KeyError):
        monitor._started(unmeasured, 0)
    evaluations.flush()
    assert evaluations.reached == {"k.py:1:0": untested(1)}


def test_d86a1f17():
    """Example: the start callback for span's generator expression.
    A generator expression has no flow, so its start is disabled. Its
    events are logged by its own code's id as well as its frame's, so,
    though CPython gives its frame a finished call's frame id, they never
    join a way left under way there."""
    _, functions, evaluations = _codes(
        source_of(
            "def span(parts):",
            '    """parts as a tuple, each None as -1."""',
            "    return tuple(-1 if part is None else part for part in parts)",
        )
    )
    [genexpr] = [
        const
        for const in functions["span"].co_consts
        if hasattr(const, "co_code")
    ]
    assert [monitor._started(genexpr, 0), evaluations.log] == [DISABLE, []]


# The statements a finally holds in each of FINALLY_HOLDERS, each deciding
# on a and b.
CLOSINGS = {
    "if": source_of(
        "if a:",
        "    t = 1",
    ),
    "if else": source_of(
        "if a:",
        "    t = 1",
        "else:",
        "    t = 2",
    ),
    "ternary": source_of("t = 1 if a else 2"),
    "and": source_of("t = a and b"),
    "or in an if": source_of(
        "if a or b:",
        "    t = 1",
    ),
    "not": source_of(
        "if not a:",
        "    t = 1",
    ),
    "chained comparison tested": source_of(
        "if 0 < a < 2:",
        "    t = 1",
    ),
    "chained comparison as a value": source_of("t = (0 < a < 2) or b"),
    "match": source_of(
        "match a:",
        "    case True:",
        "        t = 1",
    ),
    "match with a wildcard": source_of(
        "match a:",
        "    case True:",
        "        t = 1",
        "    case _:",
        "        t = 2",
    ),
    "any": source_of("t = any(x for x in (a, b))"),
}

# Functions run(a, b, way) whose try goes on when way is 0, returns when 1
# and raises Stop when 2, its finally's statement filled in at <closing>:
# alone; beside a handler, which catches the raise; and inside an outer try
# whose handler does.
WAY_TRY = source_of(
    "    try:",
    "        if way == 1:",
    "            return 1",
    "        if way == 2:",
    "            raise Stop",
)
FINALLY_HOLDERS = {
    "finally": WAY_TRY
    + source_of("    finally:")
    + "<closing>"
    + source_of("    return 2"),
    "handler and finally": WAY_TRY
    + source_of(
        "    except Stop:",
        "        way = 3",
        "    finally:",
    )
    + "<closing>"
    + source_of("    return 2"),
    "finally in a try": source_of(
        "    try:",
        "        try:",
        "            if way == 1:",
        "                return 1",
        "            if way == 2:",
        "                raise Stop",
        "        finally:",
    )
    + "<deep closing>"
    + source_of(
        "    except Stop:",
        "        return 3",
        "    return 2",
    ),
}


def _counted(instrument, source):
    """(decision_paths, reached, ways) of the Evaluations measuring source,
    instrumented by instrument, monitor's or rewrite's. Its run is called
    on every combination of a and b, each True or False, and way, 0, 1 or
    2; a raise of Stop out of run ends that call alone."""
    evaluations = measured_run(instrument, source, _every_way)
    return evaluations.decision_paths, evaluations.reached, evaluations.ways


def _every_way(namespace):
    """Calls the run namespace defines on every a, b and way, a raise of
    its Stop ending that call alone."""
    for a, b, way in itertools.product((True, False), (True, False), (0, 1, 2)):
        try:
            namespace["run"](a, b, way)
        except namespace["Stop"]:
            pass


@pytest.mark.parametrize(
    "holder", FINALLY_HOLDERS.values(), ids=FINALLY_HOLDERS.keys()
)
@pytest.mark.parametrize("closing", CLOSINGS.values(), ids=CLOSINGS.keys())
def test_d86a1f20(holder, closing):
    """Example: run, a try going on, returning or raising, by way, whose
    finally decides on a and b, called on every combination of them.
    Python compiles a copy of a finally for each way out of its try, so
    each copy's decisions are counted as its source's. Monitoring mode
    counts each decision's paths, each statement's runs and each call's
    ways exactly as rewrite mode does."""
    filled = holder.replace("<closing>", textwrap.indent(closing, " " * 8))
    filled = filled.replace(
        "<deep closing>", textwrap.indent(closing, " " * 12)
    )
    source = (
        source_of(
            "class Stop(Exception):",
            "    pass",
            "def run(a, b, way):",
        )
        + filled
    )
    assert _counted(monitor.instrument, source) == _counted(
        rewrite.instrument, source
    )


def test_d86a1f23():
    """Example: a module of one assignment, compiled as src/orders.py.
    Its code is named by its file's path, as a traceback shows it."""
    tree = ast.parse(source_of("TAX = 20"))
    assert monitor.compiled(tree, "src/orders.py").co_filename == (
        "src/orders.py"
    )
