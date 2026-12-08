import ast
import dis

import pytest

from path_coverage import manifest
from sources import source_of

# Test forms, each with the truth Python knows it has without running
# anything, None when it must run it.
FORMS = {
    "x": None,
    "True": True,
    "0": False,
    "None": False,
    "'s'": True,
    "not False": True,
    "not not 1": True,
    "not x": None,
    "(1,)": None,
    "[]": None,
    "(lambda: 0)": None,
    "f'a{x}'": None,
    "-1": None,
    "(k := 1)": None,
    "True or x": True,
    "False and x": False,
    "x or True": None,
    "True and x": None,
    "False or True": True,
    "True and 0": False,
    "False or 0": False,
    "True and 1": True,
    "not (True or x)": False,
    "(not 0) or x": True,
    "(False or 1) and x": None,
    "x or (True or x)": None,
}

STATIC = [form for form, truth in FORMS.items() if truth is not None]
DYNAMIC = [form for form, truth in FORMS.items() if truth is None]

# Statements holding a test at {test}, as a function's, each with the name
# of its own decision, whatever its test; a while's test is none, as its
# passes are counted instead.
HOLDERS = {
    "an if": (
        source_of(
            "def run(x):",
            "    if {test}:",
            "        return 1",
            "    return 2",
        ),
        "k.py:2:4",
    ),
    "an elif": (
        source_of(
            "def run(x):",
            "    if x:",
            "        return 0",
            "    elif {test}:",
            "        return 1",
            "    return 2",
        ),
        "k.py:4:4",
    ),
    "a ternary": (
        source_of(
            "def run(x):",
            "    return 1 if {test} else 2",
        ),
        "k.py:2:13",
    ),
    "a list's filter": (
        source_of(
            "def run(x):",
            "    return [u for u in x if {test}]",
        ),
        "k.py:2:25",
    ),
    "a generator's filter": (
        source_of(
            "def run(x):",
            "    return any(u for u in x if {test})",
        ),
        "k.py:2:28",
    ),
}
WHILE = source_of(
    "def run(x):",
    "    while {test}:",
    "        x()",
)
SOURCES = {
    **{label: source for label, (source, _) in HOLDERS.items()},
    "a while": WHILE,
}


def test_5c7a2e01():
    """Example: tests of each form, constants, nots, ands and ors of them,
    displays, names and calls.
    static_truth gives the truth that a test's form fixes, as Python
    finds it without running anything: a constant's, a not's of one, and
    an and's or an or's whose constants decide it; None for any other."""
    found = {form: manifest.static_truth(_test(form)) for form in FORMS}
    assert found == FORMS


@pytest.mark.parametrize("source", SOURCES.values(), ids=SOURCES.keys())
@pytest.mark.parametrize("form", FORMS)
def test_5c7a2e02(source, form):
    """Example: an if, an elif, a ternary, filters and a while, each
    testing each of FORMS.
    FORMS says what Python itself finds: it compiles no branch for a test
    whose truth is static, and one, as for a name, for any other."""
    branches = _branches(source.format(test=form))
    plain = _branches(source.format(test="x"))
    assert branches - plain == (0 if FORMS[form] is None else -1)


@pytest.mark.parametrize("holder", HOLDERS.values(), ids=HOLDERS.keys())
@pytest.mark.parametrize("form", STATIC)
def test_5c7a2e03(holder, form):
    """Example: an if, an elif, a ternary and filters, each testing each
    form of FORMS whose truth is static.
    A test whose truth is static is no decision, nor is any decision in
    it, as Python compiles none of it: the holder keeps only the
    decisions it has around a name."""
    source, own = holder
    found = manifest.decisions(source.format(test=form), "k.py")
    plain = manifest.decisions(source.format(test="x"), "k.py")
    assert set(found) == set(plain) - {own}


@pytest.mark.parametrize("form", STATIC)
def test_5c7a2e04(form):
    """Example: a while testing each form of FORMS whose truth is static.
    A while's test is no decision, and no decision in a static one is
    either, as Python compiles none of it."""
    assert manifest.decisions(WHILE.format(test=form), "k.py") == {}


@pytest.mark.parametrize("holder", HOLDERS.values(), ids=HOLDERS.keys())
@pytest.mark.parametrize("form", DYNAMIC)
def test_5c7a2e05(holder, form):
    """Example: an if, an elif, a ternary and filters, each testing each
    form of FORMS whose truth is not static.
    A test that Python must run is its holder's decision."""
    source, own = holder
    assert own in manifest.decisions(source.format(test=form), "k.py")


def test_5c7a2e06():
    """Example: rushed, a list comprehension over orders with a filter on
    1, then one on o.rush.
    A filter whose truth is static is no decision, and the filter after
    it still is one."""
    source = source_of(
        "def rushed(orders):",
        "    return [o for o in orders if 1 if o.rush]",
    )
    assert list(manifest.decisions(source, "k.py")) == ["k.py:2:35"]


def _test(form):
    """The expression node of form, as a test holds it."""
    return ast.parse(form, mode="eval").body


def _branches(source):
    """How many conditional jumps Python compiles for source, its nested
    code included."""
    count = 0
    pending = [compile(source, "k.py", "exec")]
    while pending:
        code = pending.pop()
        count += sum(
            1
            for ins in dis.get_instructions(code)
            if ins.opname.startswith("POP_JUMP_IF")
        )
        pending += [c for c in code.co_consts if hasattr(c, "co_code")]
    return count
