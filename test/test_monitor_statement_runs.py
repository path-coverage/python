import pytest

from measured_runs import counted_on_truths
from path_coverage import monitor, rewrite
from sources import source_of

# Conditional expressions with an and or an or in an arm, whose ways meet
# where the arm ends.
EXPRESSIONS = {
    "and then": "(a and b) if c else 0",
    "or then": "(a or b) if c else 0",
    "and else": "0 if c else (a and b)",
    "both": "(a or b) if c else (a and b)",
}

# The statements holding each expression: an if's test, an assignment's
# value and a return's value.
STATEMENTS = {
    "if": "    if {}: return 1",
    "assignment": "    x = {}",
    "return": "    return {}",
}


@pytest.mark.parametrize("statement", STATEMENTS.values(), ids=STATEMENTS)
@pytest.mark.parametrize("expression", EXPRESSIONS.values(), ids=EXPRESSIONS)
def test_6b2d8401(expression, statement):
    """Example: conditional expressions with an and or an or in an arm,
    each held by an if's test, an assignment and a return.
    Monitoring mode counts each statement's runs, each way and each
    decision's paths as rewrite mode does: a statement holding a
    conditional expression whose arm's ways meet is run once per call."""
    source = source_of(
        "def run(a, b, c):",
        statement.format(expression),
        "    return 0",
    )
    assert counted_on_truths(monitor.instrument, source) == counted_on_truths(
        rewrite.instrument, source
    )
