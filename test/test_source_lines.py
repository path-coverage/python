from path_coverage.manifest import decisions
from path_coverage.source_lines import lines_of
from tallies import untested

SOURCE = (
    "def can_attest(user, flow):\n"
    "    if user.active and user.admin:\n"
    "        return True\n"
    "    while (\n"
    "        flow.public\n"
    "        or flow.owner == user\n"
    "    ): break\n"
)


def test_0d9b5501():
    """Each line has its number and text. A line that a decision spans has the
    decision's status and its span, from the line that the decision's code starts on to
    the line that its last operand ends on. So a multi-line condition is one
    span, even an or named at its keyword on its second line."""
    operands = {
        "src/model/flow.py:2:4": [{"truthy": untested(1), "falsy": untested(1)}],
        "src/model/flow.py:2:19": [{"truthy": untested(1), "falsy": untested(1)}, {"truthy": untested(1), "falsy": untested(1)}],
        "src/model/flow.py:6:8": [{"truthy": untested(2), "falsy": untested(0)}, {"truthy": untested(0), "falsy": untested(0)}],
    }
    found = decisions(SOURCE, "src/model/flow.py")
    assert lines_of(SOURCE, found, operands) == [
        {"number": 1, "text": "def can_attest(user, flow):", "status": None, "span": None},
        {"number": 2, "text": "    if user.active and user.admin:", "status": "covered", "span": (2, 2)},
        {"number": 3, "text": "        return True", "status": None, "span": None},
        {"number": 4, "text": "    while (", "status": None, "span": None},
        {"number": 5, "text": "        flow.public", "status": "gaps", "span": (5, 6)},
        {"number": 6, "text": "        or flow.owner == user", "status": "gaps", "span": (5, 6)},
        {"number": 7, "text": "    ): break", "status": None, "span": None},
    ]


def test_0d9b5502():
    """Decisions whose spans overlap share one merged span, which has gaps when
    any of them has: a covered decision never hides another's gaps."""
    source = (
        "def visible(flows, user):\n"
        "    return [f for f in flows if f.public or f.owner == user] or (\n"
        "        user.admin and flows\n"
        "    )\n"
    )
    operands = {
        "src/model/flow.py:2:61": [{"truthy": untested(3), "falsy": untested(1)}, {"truthy": untested(1), "falsy": untested(1)}, {"truthy": untested(1), "falsy": untested(1)}],
        "src/model/flow.py:2:29": [{"truthy": untested(4), "falsy": untested(2)}],
        "src/model/flow.py:2:41": [{"truthy": untested(4), "falsy": untested(2)}, {"truthy": untested(0), "falsy": untested(2)}],
    }
    found = decisions(source, "src/model/flow.py")
    assert [(line["status"], line["span"]) for line in lines_of(source, found, operands)] == [
        (None, None),
        ("gaps", (2, 3)),
        ("gaps", (2, 3)),
        (None, None),
    ]
