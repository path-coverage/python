import pytest

from path_coverage.gaps import code, has_gap, lines
from listings import CAN_ATTEST_PATHS
from tallies import untested

DECISION = "src/model/flow.py:2:11"
TEXTS = {DECISION: ["user.active", "user.admin", "flow.public"]}
# The operand counts of DECISION with two of its four paths taken.
TWO_TAKEN = {
    DECISION: [
        {"truthy": untested(2), "falsy": untested(1)},
        {"truthy": untested(0), "falsy": untested(2)},
        {"truthy": untested(2), "falsy": untested(0)},
    ]
}


def test_d40e6a01():
    """Example: user.active and (user.admin or flow.public), with two of
    its four paths taken.
    One line per path never taken, in possible-path order.
    Each names the outcome of every leaf the path reaches, by its text.
    A leaf the path never reaches is left out."""
    paths = {DECISION: CAN_ATTEST_PATHS}
    assert lines(TWO_TAKEN, paths, TEXTS) == [
        f"{DECISION} path never taken: `user.active` true, `user.admin` true",
        f"{DECISION} path never taken: `user.active` true,"
        " `user.admin` false, `flow.public` false",
    ]


@pytest.mark.parametrize(
    ("paths", "texts"),
    [({DECISION: CAN_ATTEST_PATHS}, {}), ({}, TEXTS)],
)
def test_d40e6a05(paths, texts):
    """Example: user.active and (user.admin or flow.public), with two of
    its four paths taken, and no texts, or no paths, for it.
    Every decision counted has its paths and its leaves' texts, so one
    lost fails loudly, naming it, rather than printing a line naming no
    leaf, or no line at all."""
    with pytest.raises(KeyError) as raised:
        lines(TWO_TAKEN, paths, texts)
    assert raised.value.args == (DECISION,)


def test_d40e6a02():
    """Example: a decision none of whose leaves ever ran.
    It gets one line, `never reached`, not a line per path."""
    operands = {DECISION: [{"truthy": untested(0), "falsy": untested(0)}] * 3}
    paths = {DECISION: [{"path": [True, True, None], "tests": untested(0)}]}
    assert lines(operands, paths, TEXTS) == [f"{DECISION} never reached"]


def test_d40e6a04():
    """Example: the operands of tags or [] and of user.active and
    user.admin, each run as their counts say.
    An operand has a gap when it never ran, or was never true or never
    false; [] can only be falsy, so having run it has no gap, though it
    was never true; one taken both ways has none."""
    counts = [
        {"truthy": untested(1), "falsy": untested(1)},
        {"truthy": untested(0), "falsy": untested(1), "only": "falsy"},
        {"truthy": untested(0), "falsy": untested(0), "only": "falsy"},
        {"truthy": untested(0), "falsy": untested(0)},
        {"truthy": untested(0), "falsy": untested(3)},
        {"truthy": untested(2), "falsy": untested(0)},
    ]
    assert [has_gap(each) for each in counts] == [
        False,
        False,
        True,
        True,
        True,
        True,
    ]


def test_d40e6a03():
    """Example: leaf texts holding backticks, or spread over lines.
    Each is quoted as a Markdown code span on one line.
    Its fence is one backtick longer than any run inside it."""
    assert code("tags\n    or []") == "`tags or []`"
    assert code("x == '`'") == "``x == '`'``"
