import pytest

from path_coverage import monitor, rewrite
from measured_runs import measured_run
from sources import source_of

# The patterns of the last case of run(n)'s match, after a case 0: value,
# sequence, mapping and class patterns, or-patterns of them, alone, nested
# or named, and with a guard.
PATTERNS = {
    "an int": "1",
    "None": "None",
    "True": "True",
    "a str": "'a'",
    "a negative int": "-1",
    "a float": "1.5",
    "bytes": "b'x'",
    "an empty sequence": "[]",
    "a one-item sequence": "[1]",
    "a two-item sequence": "[1, 2]",
    "a starred sequence": "[1, *rest]",
    "a tuple capturing": "(1, x)",
    "an empty mapping": "{}",
    "a mapping": "{'k': 1}",
    "a mapping capturing": "{'k': x}",
    "a class": "str()",
    "a class capturing": "int(x)",
    "an or of ints": "1 | 2",
    "an or of None and an int": "None | 1",
    "an or of three kinds": "'a' | None | [1]",
    "an or of sequences": "[1] | [2]",
    "an or in a sequence": "[1 | 2]",
    "an or in a mapping": "{'k': 1 | 2}",
    "an or named": "(1 | 2) as y",
    "an or guarded": "1 | 2 if n",
    "a sequence guarded": "[x, 1] if x",
    "a class guarded": "int(x) if x > 1",
}

# The bodies of run(n) holding the match, its last case at {case}, each
# followed by a return of 9. A match that ends a loop's body with only one
# case jumps into that case when its pattern's test passes, and goes on
# round the loop when it fails; in a function, after a case 0, it jumps
# when its test fails.
HOLDERS = {
    "in a function after a case 0": source_of(
        "    match n:",
        "        case 0:",
        "            return 0",
        "        case {case}:",
        "            return 1",
    ),
    "ending a for's body after a case 0": source_of(
        "    for m in [n]:",
        "        match m:",
        "            case 0:",
        "                return 0",
        "            case {case}:",
        "                return 1",
    ),
    "the only case ending a for's body": source_of(
        "    for m in [n]:",
        "        match m:",
        "            case {case}:",
        "                return 1",
    ),
    "the only case ending a while's body": source_of(
        "    ms = [n]",
        "    while ms:",
        "        match ms.pop():",
        "            case {case}:",
        "                return 1",
    ),
}

# The values each run is called with: some matching each pattern, some
# matching none, and 0, matching the first case.
VALUES = (
    0,
    1,
    2,
    -1,
    1.5,
    None,
    True,
    "a",
    b"x",
    [],
    [1],
    [2],
    [1, 2],
    [3, 1],
    (1, "x"),
    {},
    {"k": 1},
    {"k": 2},
    7,
)


def _counted(instrument, source):
    """(decision_paths, reached, loops' and calls' ways) of the
    Evaluations measuring source, instrumented by instrument, monitor's or
    rewrite's, its run called with each of VALUES."""
    evaluations = measured_run(instrument, source, _each_value)
    return evaluations.decision_paths, evaluations.reached, evaluations.ways


def _each_value(namespace):
    """Calls the run namespace defines with each of VALUES."""
    for value in VALUES:
        namespace["run"](value)


@pytest.mark.parametrize("holder", HOLDERS.values(), ids=HOLDERS.keys())
@pytest.mark.parametrize("pattern", PATTERNS.values(), ids=PATTERNS.keys())
def test_3f8b1d01(holder, pattern):
    """Example: run, a match whose last case has a pattern of each kind,
    in a function or ending a loop's body, called with values matching
    it, matching no case, and matching any case 0 before it.
    Monitoring mode counts the match left with no case taken exactly as
    rewrite mode does, for each kind of pattern in each holder. Its
    pattern's tests may jump when it fails or when it passes, so where it
    goes when it fails is found by where each test's two ways lead."""
    source = (
        source_of("def run(n):")
        + holder.format(case=pattern)
        + source_of("    return 9")
    )
    assert _counted(monitor.instrument, source) == _counted(
        rewrite.instrument, source
    )
