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
    for code with no flow."""

    code: object
    evaluations: object
    left: dict
    right: dict
    marks: dict
    entry: tuple | None

    def noted(self, actions):
        """None, keeping the event, having noted actions, what it means, on
        evaluations under _key(code). When actions is None, the event means
        nothing, so it gives DISABLE, with no frame looked for."""
        if actions is None:
            return DISABLE
        self.evaluations.note(_key(self.code), actions)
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
            each, evaluations, left, right, dict(table.marks), entry
        )
        MONITORING.set_local_events(_tool, each, LOCAL)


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


def _key(code):
    """The key that an event in code is logged by, from a callback called by
    sys.monitoring: the ids of the frame running code and of code itself.
    That pair keeps code with no flow, eg a generator expression, from
    logging into the way of a finished call whose frame id CPython has
    reused."""
    return (id(frames.running({id(code)})), id(code))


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
        measured.evaluations.note(_key(code), actions)


def _instruction(code, offset):
    """Logs what reaching the instruction at offset in code means."""
    measured = _measured[id(code)]
    return measured.noted(measured.marks.get(offset))


def _line_started(code, _line):
    """Keeps the line event where an instruction is marked, at the offset
    the frame running code is at; disables it anywhere else."""
    return _kept(code, frames.running({id(code)}).f_lasti)


def _kept(code, offset):
    """None, keeping the line event, at offset in code when an instruction
    there is marked. Python 3.14 drops an instruction event at the start of
    a line once another tool, eg coverage.py, disables its own line event
    there, unless a line event is still wanted. DISABLE anywhere else."""
    return None if offset in _measured[id(code)].marks else DISABLE


def _started(code, _offset):
    """Logs the start of a measured function, its entry, which starts its
    call's way in its frame. Disables the start of any other code, eg a
    generator expression's, which has no flow. Only measured code has its
    events on, so code never measured raises KeyError: no run sends one."""
    measured = _measured[id(code)]
    return measured.noted(measured.entry)


# This package's tool id, claimed once, as it is first imported.
_tool = _claim()
