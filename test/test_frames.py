import json
import sys
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

import path_coverage
from path_coverage import frames, inserted_records, monitor
from path_coverage.frames import running, running_code

SHOP = '''\
def fee(member, orders):
    """The fee for member's orders."""
    if member and any(order.paid for order in orders):
        return 5
    total = 0
    for order in orders:
        total += 10 if order.big else 20
    return total
'''

# The callbacks sys.monitoring calls, by the event each is registered for.
CALLBACKS = {
    monitor.EVENTS.BRANCH_LEFT: "_branched_left",
    monitor.EVENTS.BRANCH_RIGHT: "_branched_right",
    monitor.EVENTS.INSTRUCTION: "_instruction",
    monitor.EVENTS.PY_START: "_started",
    monitor.EVENTS.LINE: "_line_started",
}

# Every function of monitor's an event runs through, callbacks included.
MONITOR_FUNCTIONS = list(CALLBACKS.values())


def _passed_through(function):
    """function, one frame further from whatever calls it, as a decorator
    or mutmut's trampoline puts it."""

    def passed(*args, **kwargs):
        """function's answer for args and kwargs."""
        return function(*args, **kwargs)

    return passed


@contextmanager
def _through_extra_frames(monkeypatch):
    """Every function an event or an inserted call runs through, each one
    frame further from what calls it, sys.monitoring's callbacks included,
    until the with-block ends."""
    for name in MONITOR_FUNCTIONS:
        monkeypatch.setattr(
            monitor, name, _passed_through(getattr(monitor, name))
        )
    monkeypatch.setattr(
        monitor.Measured, "noted", _passed_through(monitor.Measured.noted)
    )
    monkeypatch.setattr(frames, "key", _passed_through(frames.key))
    monkeypatch.setattr(
        frames, "running_code", _passed_through(frames.running_code)
    )
    monkeypatch.setattr(
        inserted_records.Recorder,
        "record",
        _passed_through(inserted_records.Recorder.record),
    )
    for event, name in CALLBACKS.items():
        monitor.MONITORING.register_callback(
            monitor._tool, event, getattr(monitor, name)
        )
    try:
        yield
    finally:
        monkeypatch.undo()
        for event, name in CALLBACKS.items():
            monitor.MONITORING.register_callback(
                monitor._tool, event, getattr(monitor, name)
            )


def _shop_report(root, events):
    """The JSON report of a run, in events mode, of shop.py, written into
    root's src/, covering it, as it charges three members' orders."""
    (root / "src").mkdir(parents=True)
    (root / "src" / "shop.py").write_text(SHOP)
    exits = []
    path_coverage.start(
        root=root,
        cover=["src/**/*.py"],
        coverage_dir=root / "report",
        report=(),
        events=events,
        on_exit=exits.append,
    )
    sys.path.insert(0, str(root / "src"))
    try:
        shop = __import__("shop")
        paid, unpaid_big = (
            SimpleNamespace(paid=True, big=False),
            SimpleNamespace(paid=False, big=True),
        )
        assert [
            shop.fee(True, [paid]),
            shop.fee(False, [unpaid_big]),
            shop.fee(True, [unpaid_big, paid]),
        ] == [5, 10, 5]
    finally:
        sys.path.remove(str(root / "src"))
        sys.modules.pop("shop", None)
        path_coverage.stop()
    [report] = exits
    report()
    return json.loads((root / "report" / "path_coverage.json").read_text())


def _frame_running_here():
    """The frame running(...) finds for this function's caller's code, from
    one frame further down."""
    return running({id(sys._getframe(1).f_code)})


def test_9e3b5c01():
    """The frame running gives is the nearest one up the stack whose code
    is one of those given, however many frames lie between."""
    assert _frame_running_here() is sys._getframe()


def test_9e3b5c04():
    """The search starts at the caller's own frame, so code asking for the
    frame running its own code is given its own frame, as an inserted
    call made from a covered function's body is."""
    here = sys._getframe()
    assert running({id(here.f_code)}) is here


def test_9e3b5c02():
    """No frame up the stack running any of the codes given is refused,
    so an event is never logged under the wrong frame's key."""
    with pytest.raises(
        LookupError, match=r"no frame runs any of 1 code objects"
    ):
        running({id(SHOP)})


def _frame_running_code_here():
    """The frame running_code finds for this function's caller's code, from
    one frame further down."""
    return running_code(sys._getframe(1).f_code)


def test_9e3b5c05():
    """The frame that running_code gives is the nearest one up the stack
    that runs the code given, however many frames lie between. So a
    callback wrapped by a decorator still finds its event's frame."""
    assert _frame_running_code_here() is sys._getframe()


def test_9e3b5c06():
    """running_code's search starts at the caller's own frame, so code
    asking for the frame running its own code is given its own frame."""
    here = sys._getframe()
    assert running_code(here.f_code) is here


def test_9e3b5c07():
    """running_code refuses when no frame up the stack runs the code
    given, naming it, so an event is never logged under the wrong frame's
    key."""
    fee = compile(SHOP, "shop.py", "exec").co_consts[0]
    with pytest.raises(LookupError, match=r"^no frame runs fee$"):
        running_code(fee)


@pytest.mark.parametrize("events", ["monitoring", "rewrite"])
def test_9e3b5c03(tmp_path, monkeypatch, events):
    """A run counts the same whether or not every callback and inserted
    call is reached through an extra frame, as a decorator or a mutant's
    trampoline adds. An event's frame is found by the code it runs, never
    by how deep it lies."""
    plain = _shop_report(tmp_path / "plain", events)
    with _through_extra_frames(monkeypatch):
        wrapped = _shop_report(tmp_path / "wrapped", events)
    assert plain["totals"] == {"alone": [7, 12], "combined": [9, 14]}
    assert wrapped == plain
