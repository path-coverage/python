import ast
import dis

import pytest

from measured_runs import measured_run
from path_coverage import manifest, monitor, rewrite
from sources import source_of

# Comprehensions, each with the number of loops Python compiles for its
# fors. A for after the first, not async, over a list or tuple of one item
# that is not starred, is compiled to an assignment of that item.
FORMS = {
    "[x for x in (a,)]": 1,
    "[x for x in [a]]": 1,
    "[x for x in {a}]": 1,
    "[x for x in (a, b)]": 1,
    "[y for x in a for y in (x,)]": 1,
    "[y for x in a for y in [x]]": 1,
    "[y for x in a for y in [x] if y]": 1,
    "[y for x in a for y in [*x]]": 2,
    "[y for x in a for y in (x, x)]": 2,
    "[y for x in a for y in {x}]": 2,
    "{y for x in a for y in (x,)}": 1,
    "{y: 1 for x in a for y in (x,)}": 1,
    "[(y, z) for x in a for y in (x,) for z in (y,)]": 1,
    "[y for x in a for (y, z) in [(x, x)]]": 1,
    "[y for x in a async for y in [x]]": 2,
    "[y async for x in a for y in [x]]": 1,
    "[y async for x in a async for y in (x,)]": 2,
}


def _compiled_loops(code):
    """The loops Python compiles in code and every code nested in it: its
    FOR_ITER instructions, and its GET_AITER ones, each starting an async
    for."""
    return sum(
        ins.opname in ("FOR_ITER", "GET_AITER")
        for ins in dis.get_instructions(code)
    ) + sum(
        _compiled_loops(each)
        for each in code.co_consts
        if hasattr(each, "co_code")
    )


@pytest.mark.parametrize("form", FORMS, ids=FORMS)
def test_9e4b1701(form):
    """Example: comprehensions whose fors after the first go over one item
    of a list, a tuple or a set, starred or not, or over two, some async.
    The loops path_coverage finds are those Python compiles: none for a
    for that Python compiles to an assignment of its one item."""
    source = source_of("async def run(a, b):", f"    return {form}")
    tree = ast.parse(source)
    assert (
        len(manifest.loop_places(source, tree)),
        _compiled_loops(compile(source, "k.py", "exec")),
    ) == (FORMS[form], FORMS[form])


# Sources whose comprehension has a for Python compiles to an assignment,
# with a filter after it and a decision in its item.
ASSIGNED = {
    "list": source_of(
        "def run(names):",
        "    return [m for n in names for m in (n or 'x',) if m != 'b']",
    ),
    "set": source_of(
        "def run(names):",
        "    return {m for n in names for m in [n and 'y'] if m}",
    ),
}


def _each_names(namespace):
    """Calls the run namespace defines with names none, one and two."""
    for names in ([], ["a"], ["", "b"], ["b", "a", ""]):
        namespace["run"](names)


def _counted(instrument, source):
    """(reached, ways, decision paths) of source measured by instrument,
    monitor's or rewrite's, its run called with each of the names."""
    found = measured_run(instrument, source, _each_names)
    return found.reached, found.ways, found.decision_paths


@pytest.mark.parametrize("source", ASSIGNED.values(), ids=ASSIGNED)
def test_9e4b1702(source):
    """Example: a list and a set comprehension, each with a for over one
    item, then a filter.
    Monitoring mode counts as rewrite mode does: a for Python compiles to
    an assignment is no loop in either."""
    assert _counted(monitor.instrument, source) == _counted(
        rewrite.instrument, source
    )
