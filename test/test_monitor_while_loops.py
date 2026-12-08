import itertools
import textwrap

import pytest

from path_coverage import monitor, rewrite
from measured_runs import measured_run

# The start of the body of a while that it leaves by a break once i is n.
BREAK_AT_N = "    if i >= n:\n        break\n"

# Bodies of run(n, a), between i = 0 and return i, each holding a while loop
# that makes n passes or fewer, as a decides, n being 0, 1 or 3.
WHILES = {
    "a comparison": "while i < n:\n    i += 1\n",
    "True, left by a break": "while True:\n" + BREAK_AT_N + "    i += 1\n",
    "1, left by a break": "while 1:\n" + BREAK_AT_N + "    i += 1\n",
    "not 0, left by a break": "while not 0:\n" + BREAK_AT_N + "    i += 1\n",
    "a walrus of 1, left by a break": (
        "while (k := 1):\n" + BREAK_AT_N + "    i += k\n"
    ),
    "False, with an else": "while False:\n    i += 1\nelse:\n    i = 7\n",
    "an else": "while i < n:\n    i += 1\nelse:\n    i = -i\n",
    "an else a break skips": (
        "while i < n:\n"
        "    if a:\n"
        "        break\n"
        "    i += 1\n"
        "else:\n"
        "    i = -1\n"
    ),
    "a continue": (
        "while i < n:\n    i += 1\n    if a:\n        continue\n    i += 10\n"
    ),
    "an or": "while i < n or (a and i < 2):\n    i += 1\n",
    "an and": "while a and i < n:\n    i += 1\n",
    "a not": "while not i >= n:\n    i += 1\n",
    "a negation": "while -(i - n):\n    i += 1\n",
    "a chained comparison": "while 0 <= i < n:\n    i += 1\n",
    "a walrus compared": "while (j := i) < n:\n    i = j + 1\n",
    "a walrus tested": "while (left := n - i):\n    i += left // left\n",
    "a conditional expression": (
        "while (i < n) if a else (i < 1):\n    i += 1\n"
    ),
    "a literal arm": "while (i < n) if a else False:\n    i += 1\n",
    "a decision in its body": "while i < n:\n    i += 2 if a else 1\n",
    "a return in its body": (
        "while i < n:\n    if a:\n        return -1\n    i += 1\n"
    ),
    "a while in it": (
        "while i < n:\n"
        "    j = 0\n"
        "    while j < i:\n"
        "        j += 1\n"
        "    i += 1\n"
    ),
    "a while starting True's body": (
        "while True:\n    while i < n:\n        i += 1\n" + BREAK_AT_N
    ),
    "a for in it": "while i < n:\n    for _ in (a, a):\n        i += 1\n",
    "it in a for": (
        "for _ in range(n):\n"
        "    j = 0\n"
        "    while j < 2:\n"
        "        j += 1\n"
        "    i += j\n"
    ),
    "it in a try": (
        "try:\n"
        "    while i < n:\n"
        "        if a and i == 1:\n"
        "            raise ValueError(i)\n"
        "        i += 1\n"
        "except ValueError:\n"
        "    i = -1\n"
    ),
    "it in a finally": (
        "try:\n    i = 0\nfinally:\n    while i < n:\n        i += 1\n"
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
        "def run(n, a):\n    i = 0\n"
        + textwrap.indent(loop, "    ")
        + "    return i\n"
    )
    assert _counted(monitor.instrument, source) == _counted(
        rewrite.instrument, source
    )
