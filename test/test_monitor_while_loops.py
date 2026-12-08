import itertools
import textwrap

import pytest

from path_coverage import monitor, rewrite
from measured_runs import measured_run
from sources import source_of

# The start of the body of a while that it leaves by a break once i is n.
BREAK_AT_N = source_of(
    "    if i >= n:",
    "        break",
)

# Bodies of run(n, a), between i = 0 and return i, each holding a while loop
# that makes n passes or fewer, as a decides, n being 0, 1 or 3.
WHILES = {
    "a comparison": source_of(
        "while i < n:",
        "    i += 1",
    ),
    "True, left by a break": (
        source_of("while True:") + BREAK_AT_N + source_of("    i += 1")
    ),
    "1, left by a break": (
        source_of("while 1:") + BREAK_AT_N + source_of("    i += 1")
    ),
    "not 0, left by a break": (
        source_of("while not 0:") + BREAK_AT_N + source_of("    i += 1")
    ),
    "a walrus of 1, left by a break": (
        source_of("while (k := 1):") + BREAK_AT_N + source_of("    i += k")
    ),
    "False, with an else": source_of(
        "while False:",
        "    i += 1",
        "else:",
        "    i = 7",
    ),
    "an else": source_of(
        "while i < n:",
        "    i += 1",
        "else:",
        "    i = -i",
    ),
    "an else a break skips": source_of(
        "while i < n:",
        "    if a:",
        "        break",
        "    i += 1",
        "else:",
        "    i = -1",
    ),
    "a continue": source_of(
        "while i < n:",
        "    i += 1",
        "    if a:",
        "        continue",
        "    i += 10",
    ),
    "an or": source_of(
        "while i < n or (a and i < 2):",
        "    i += 1",
    ),
    "an and": source_of(
        "while a and i < n:",
        "    i += 1",
    ),
    "a not": source_of(
        "while not i >= n:",
        "    i += 1",
    ),
    "a negation": source_of(
        "while -(i - n):",
        "    i += 1",
    ),
    "a chained comparison": source_of(
        "while 0 <= i < n:",
        "    i += 1",
    ),
    "a walrus compared": source_of(
        "while (j := i) < n:",
        "    i = j + 1",
    ),
    "a walrus tested": source_of(
        "while (left := n - i):",
        "    i += left // left",
    ),
    "a conditional expression": source_of(
        "while (i < n) if a else (i < 1):",
        "    i += 1",
    ),
    "a literal arm": source_of(
        "while (i < n) if a else False:",
        "    i += 1",
    ),
    "a decision in its body": source_of(
        "while i < n:",
        "    i += 2 if a else 1",
    ),
    "a return in its body": source_of(
        "while i < n:",
        "    if a:",
        "        return -1",
        "    i += 1",
    ),
    "a while in it": source_of(
        "while i < n:",
        "    j = 0",
        "    while j < i:",
        "        j += 1",
        "    i += 1",
    ),
    "a while starting True's body": (
        source_of(
            "while True:",
            "    while i < n:",
            "        i += 1",
        )
        + BREAK_AT_N
    ),
    "a for in it": source_of(
        "while i < n:",
        "    for _ in (a, a):",
        "        i += 1",
    ),
    "it in a for": source_of(
        "for _ in range(n):",
        "    j = 0",
        "    while j < 2:",
        "        j += 1",
        "    i += j",
    ),
    "it in a try": source_of(
        "try:",
        "    while i < n:",
        "        if a and i == 1:",
        "            raise ValueError(i)",
        "        i += 1",
        "except ValueError:",
        "    i = -1",
    ),
    "it in a finally": source_of(
        "try:",
        "    i = 0",
        "finally:",
        "    while i < n:",
        "        i += 1",
    ),
}


def _counted(instrument, source):
    """(decision_paths, reached, loops' and calls' ways) of the
    Evaluations measuring source, instrumented by instrument, monitor's or
    rewrite's, its run called with n 0, 1 and 3, and a True and False."""
    evaluations = measured_run(instrument, source, _every_pass)
    return evaluations.decision_paths, evaluations.reached, evaluations.ways


def _every_pass(namespace):
    """Calls the run namespace defines with n 0, 1 and 3, and a True and
    False."""
    for n, a in itertools.product((0, 1, 3), (True, False)):
        namespace["run"](n, a)


@pytest.mark.parametrize("loop", WHILES.values(), ids=WHILES.keys())
def test_7c4e1910(loop):
    """Example: run, a while loop of each shape, making 0, 1 or 3 passes.
    Its test is a comparison, a constant, an and, or, not, walrus or
    conditional expression; it has an else, a break, a continue, a return
    or nested loops, or sits in a try or a finally.
    Monitoring mode counts each pass and each end of a while, each
    decision's paths, each statement's runs and each call's ways exactly
    as rewrite mode does, its test's decisions stepping once per run of
    the loop."""
    source = (
        source_of(
            "def run(n, a):",
            "    i = 0",
        )
        + textwrap.indent(loop, "    ")
        + source_of("    return i")
    )
    assert _counted(monitor.instrument, source) == _counted(
        rewrite.instrument, source
    )
