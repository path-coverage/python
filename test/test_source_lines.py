from path_coverage.source_file import File
from path_coverage.source_lines import lines_of
from sources import source_of

SOURCE = source_of(
    "def can_attest(user, flow):",
    "    if user.active and user.admin:",
    "        return True",
    "    while (",
    "        flow.public",
    "        or flow.owner == user",
    "    ): break",
)


def test_0d9b5501():
    """Each line has its number and text. A line that a decision spans has the
    decision's span, from the line that the decision's code starts on to
    the line that its last operand ends on. So a multi-line condition is one
    span, even an or named at its keyword on its second line."""
    assert lines_of(File.whole("src/model/flow.py", SOURCE)) == [
        {"number": 1, "text": "def can_attest(user, flow):", "span": None},
        {
            "number": 2,
            "text": "    if user.active and user.admin:",
            "span": (2, 2),
        },
        {"number": 3, "text": "        return True", "span": None},
        {"number": 4, "text": "    while (", "span": None},
        {"number": 5, "text": "        flow.public", "span": (5, 6)},
        {"number": 6, "text": "        or flow.owner == user", "span": (5, 6)},
        {"number": 7, "text": "    ): break", "span": None},
    ]


def test_0d9b5502():
    """Decisions whose spans overlap share one merged span, from the first
    line of the earliest to the last line of the latest. The or's code
    runs to the parenthesis closing its last operand, on line 4."""
    source = source_of(
        "def visible(flows, user):",
        "    return [f for f in flows if f.public or f.owner == user] or (",
        "        user.admin and flows",
        "    )",
    )
    lines = lines_of(File.whole("src/model/flow.py", source))
    assert [line["span"] for line in lines] == [None, (2, 4), (2, 4), (2, 4)]
