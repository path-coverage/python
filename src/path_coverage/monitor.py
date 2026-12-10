"""Measures covered code in monitoring mode, with sys.monitoring and one
call around each leaf whose outcome no branch tells: instrument wraps those
leaves, as inserted_records does for this mode, compiles the module, then
has code_map map its code objects, nested
ones included, once, and turns on their own events. Each event's callback
looks up what it means and logs it, by the ids of the frame it happened in
and of its code, on the Evaluations of the run that measures it, which
rebuilds them later;
an event that means nothing is disabled where it happened, so it is never
seen there again. The package is never itself measured, as it would
measure itself."""

import bisect
import importlib.abc
import sys
from dataclasses import dataclass

from . import code_map, frames, inserted_records
from .evaluations import Enter

MONITORING = sys.monitoring
EVENTS = MONITORING.events
DISABLE = MONITORING.DISABLE

# The events of each measured code object.
LOCAL = (
    EVENTS.BRANCH_LEFT
    | EVENTS.BRANCH_RIGHT
    | EVENTS.INSTRUCTION
    | EVENTS.PY_START
    | EVENTS.LINE
)

# The tool ids tried, in order, those Python names for a debugger, a
# profiler or coverage last.
TOOLS = (3, 4, 5, 2, 0, 1)


@dataclass(frozen=True, slots=True)
class Measured:
    """A measured code object, and what each of its events means, logged
    on evaluations. By offset, left holds a branch left's actions, right
    a branch right's (offset gone to, actions), and marks an instruction's
    actions. entry holds its start's actions, a function's entry, or None
    for code with no flow. lines holds the line of each marked
    instruction."""

    code: object
    evaluations: object
    left: dict
    right: dict
    marks: dict
    entry: tuple | None
    lines: frozenset

    def noted(self, actions):
        """None, keeping the event, having noted actions, what it means, on
        evaluations under the key of the frame running code. When actions
        is None, the event means nothing, so it gives DISABLE, with no
        frame looked for. sys.monitoring calls a callback from the frame
        its event happened in, and the callback calls this, so that frame
        is two up, unless something, eg a decorator, puts frames between:
        one that does not run code is passed over for the nearest that
        does."""
        if actions is None:
            return DISABLE
        frame = sys._getframe(2)
        if frame.f_code is not self.code:
            frame = frames.running_code(self.code)
        self.evaluations.note(frames.key(frame), actions)
        return None


# Each measured code object's Measured, by id(code). The Measured holds its
# code, so the code lives as long as its entry does, and its id names no
# other object while the entry is there to be found.
_measured = {}


def compiled(tree, path):
    """tree compiled as the module of the file path, as the import system
    compiles a source file: with none of this module's own compiler
    flags."""
    return importlib.abc.InspectLoader.source_to_code(tree, path)


def instrument(text, name, path, evaluations, compiler, kept):
    """(code, record) of text, the source of the file path, named name as
    decisions name it. Its parse is compiled by compiler, eg compiled, with
    each leaf that manifest.wrapped names in kept code wrapped in a call
    of record. The code is measured where kept, the keys of the code
    measured, eg scopes.whole(text), logging on evaluations. The module
    must bind record as inserted_records.NAME."""
    code, record, source = inserted_records.instrumented(
        text, name, path, evaluations, compiler, kept, "monitoring"
    )
    measure(code, source, evaluations)
    return code, record


def measure(code, source, evaluations):
    """Turns on the events of each code object that source's File
    measures, code, a module's code, or one nested in it. Each logs what
    its events mean on evaluations. A code object's key is (co_name,
    co_firstlineno), as scopes.code_key gives it. Code not measured gets
    no events, so runs as plain Python."""
    evaluations.loops.update(source.loops)
    evaluations.repeats.update(source.repeats)
    for each, table in code_map.tables(code, source).items():
        if not source.file.measures((each.co_name, each.co_firstlineno)):
            continue
        left = {
            **table.left,
            **{
                alias: table.left[offset]
                for alias, offset in table.left_aliases.items()
            },
        }
        right = {
            **table.right,
            **{
                alias: table.right[offset]
                for alias, offset in table.right_aliases.items()
            },
        }
        entry = None if table.entry is None else (Enter(table.entry),)
        _measured[id(each)] = Measured(
            each,
            evaluations,
            left,
            right,
            dict(table.marks),
            entry,
            _lines_of(each, table.marks),
        )
        MONITORING.set_local_events(_tool, each, LOCAL)


def _lines_of(code, offsets):
    """The lines of code's instructions at offsets, as a line event names
    them: by code.co_lines, which says what line each starts. Each line's
    range is looked up in offsets sorted, so a long function's many marks
    are not each tried against each line."""
    ordered = sorted(offsets)
    return frozenset(
        line
        for start, end, line in code.co_lines()
        if _any_within(ordered, start, end)
    )


def _any_within(ordered, start, end):
    """True when ordered, sorted offsets, holds one from start up to, not
    including, end."""
    at = bisect.bisect_left(ordered, start)
    return at < len(ordered) and ordered[at] < end


def forget():
    """Stops measuring every code object measured so far: its events are
    turned off, and it is no longer kept alive. A run measures for the
    life of its process, so only tests forget, that none sees what
    another measured."""
    for measured in _measured.values():
        MONITORING.set_local_events(_tool, measured.code, EVENTS.NO_EVENTS)
    _measured.clear()


def _claim():
    """The first free tool id of TOOLS, taken, with this module's
    callbacks registered for it."""
    tool = next(each for each in TOOLS if MONITORING.get_tool(each) is None)
    MONITORING.use_tool_id(tool, "path_coverage")
    for event, callback in (
        (EVENTS.BRANCH_LEFT, _branched_left),
        (EVENTS.BRANCH_RIGHT, _branched_right),
        (EVENTS.INSTRUCTION, _instruction),
        (EVENTS.PY_START, _started),
        (EVENTS.LINE, _line_started),
    ):
        MONITORING.register_callback(tool, event, callback)
    return tool


def _branched_left(code, offset, _destination):
    """Logs what a left branch at offset in code means."""
    measured = _measured[id(code)]
    return measured.noted(measured.left.get(offset))


def _branched_right(code, offset, destination):
    """Logs what a right branch at offset in code means, when it goes where
    its jump goes: Python 3.14 also reports one from a loop's end that
    names the last jump taken, which it never took."""
    measured = _measured[id(code)]
    found = measured.right.get(offset)
    if found is None:
        return DISABLE
    goes_to, actions = found
    if destination == goes_to:
        measured.noted(actions)


def _instruction(code, offset):
    """Logs what reaching the instruction at offset in code means."""
    measured = _measured[id(code)]
    return measured.noted(measured.marks.get(offset))


def _line_started(code, line):
    """None, keeping the line event, on a line of code a marked
    instruction is on. Python 3.14 drops an instruction event at the start
    of a line once another tool, eg coverage.py, disables its own line
    event there, unless a line event is still wanted. DISABLE on any other
    line. Keeping it wherever on such a line it happens keeps it at every
    marked instruction, with no frame looked for."""
    return None if line in _measured[id(code)].lines else DISABLE


def _started(code, _offset):
    """Logs the start of a measured function, its entry, which starts its
    call's way in its frame. Disables the start of any other code, eg a
    generator expression's, which has no flow. Only measured code has its
    events on, so code never measured raises KeyError: no run sends one."""
    measured = _measured[id(code)]
    return measured.noted(measured.entry)


# This package's tool id, claimed once, as it is first imported.
_tool = _claim()
