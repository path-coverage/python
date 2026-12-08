import pytest

from measured_runs import counted_on_truths
from path_coverage import monitor, rewrite
from sources import source_of

# Expressions holding a decision, whose outcome is the held decision's,
# turned or kept.
HELD = {
    "not and": "not (a and b)",
    "not or": "not (a or b)",
    "not not": "not (not a)",
    "walrus and": "(w := (a and b))",
    "walrus arm": "(w := ((a and b) if c else 0))",
    "walrus test": "(w := (0 if (a and b) else c))",
    "walrus last": "(w := (c or (a and b)))",
    "walrus first": "(w := ((a and b) or c))",
    "not arm": "not ((a and b) if c else 0)",
    "arm": "((a and b) if c else b)",
    "last": "(c or (a and b))",
}

# Where the holder is: an operand of an or or an and whose value is
# returned, or an if's test, whose truth alone is tested.
PLACES = {
    "or value": "    return {} or ()",
    "and value": "    return {} and [2]",
    "if test": "    if {} or c: return 1",
}


@pytest.mark.parametrize("place", PLACES.values(), ids=PLACES)
@pytest.mark.parametrize("held", HELD.values(), ids=HELD)
def test_3e91b701(held, place):
    """Example: not (a and b), not (a or b), not (not a) and
    (w := (a and b)), each an operand of an or or an and whose value is
    returned, or of an if's test.
    Monitoring mode counts each outcome once, as rewrite mode does: a
    holder whose value Python tests with a jump of its own is decided by
    that jump, not again by the jumps inside it."""
    source = source_of("def run(a, b, c):", place.format(held))
    assert counted_on_truths(monitor.instrument, source) == counted_on_truths(
        rewrite.instrument, source
    )
