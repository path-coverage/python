from path_coverage import manifest, decision_paths, source_report
from sources import SIZE_OF_N_OPENING, source_of
from tallies import untested


def test_7d61a401():
    """Example: size, a match whose second case is guarded, case count if
    count > 10, no path taken.
    The guarded case is a condition nested in the match, its pattern then
    its guard, so its fold row is placed at its code, from its pattern to
    its guard's end, as every other row of a fold is."""
    source = SIZE_OF_N_OPENING + source_of(
        "        case count if count > 10:",
        '            return "many"',
    )
    rows = _fold(source, "k.py:2:4", "match")
    [case] = [row for row in rows if row["kind"] == "subtree"]
    assert [case["label"]["text"], case["at"]] == ["case", [5, 13, 5, 32]]


def test_7d61a403():
    """Example: pick, an if whose else returns.
    The if's fold is headed by its top, if/else, not its operator, if. It
    says where its else keyword is, line 4, columns 4 to 8, so hovering
    that else can open the fold, as hovering its if does. Its else arm
    returns, so it has a return row, placed at that return."""
    source = source_of(
        "def pick(a):",
        "    if a:",
        "        a = 2",
        "    else:",
        "        return 2",
    )
    rows = _fold(source, "k.py:2:4", "if/else")
    [leaves] = [row for row in rows if row["kind"] == "leaves"]
    assert rows[0]["label"] == {
        "text": "if/else",
        "tokens": [[0, 2, "k"], [3, 7, "k"]],
    }
    assert [rows[0]["else"], leaves["at"]] == [[4, 4, 4, 8], [5, 8, 5, 16]]


def test_7d61a404():
    """Example: size, an if whose else is an elif, and tidy, an if whose
    else keyword has a comment after it.
    An elif is a decision of its own, so the if names no else; nor does an if
    whose else is followed by a comment, as its arm's code does not follow
    the keyword."""
    source = source_of(
        "def size(a):",
        "    if a > 9:",
        "        return 2",
        "    elif a > 1:",
        "        return 1",
        "def tidy(a):",
        "    if a:",
        "        return 1",
        "    else:  # the rest",
        "        return 2",
    )
    elses = [
        _fold(source, decision, "if")[0]["else"]
        for decision in ("k.py:2:4", "k.py:7:4")
    ]
    assert elses == [None, None]


def test_7d61a405():
    """Example: 1 if a else (b or c), its else arm an or.
    Each row is placed at its code: the predicate, each arm, and the or's
    operands, under the else arm whose row stands for the or."""
    source = source_of(
        "def pick(a, b, c):",
        "    while 1 if a else (b or c): break",
    )
    rows = _fold(source, "k.py:2:12", "ternary")
    placed = [
        (row["kind"], row["label"]["text"], row["at"]) for row in rows[1:]
    ]
    assert placed == [
        ("operand", "a", [2, 15, 2, 16]),
        ("arm", "? 1", [2, 10, 2, 11]),
        ("arm", ": or", [2, 23, 2, 29]),
        ("operand", "b", [2, 23, 2, 24]),
        ("operand", "c", [2, 28, 2, 29]),
    ]


def test_7d61a406():
    """Example: [u for u in users if u.active], its filter.
    The filter's arms, keep and drop, have no code, so are placed nowhere;
    its fold is its predicate, placed at its code."""
    source = source_of(
        "def active(users):",
        "    return [u for u in users if u.active]",
    )
    rows = _fold(source, "k.py:2:29", "filter")
    assert [(row["kind"], row["at"]) for row in rows] == [
        ("decision", [2, 29, 2, 40]),
        ("operand", [2, 32, 2, 40]),
    ]


def test_7d61a407():
    """Example: guard, an if with no else, returning early.
    An if with no else arm has no else keyword to name."""
    source = source_of(
        "def guard(a):",
        "    if a:",
        "        return 0",
        "    return 1",
    )
    assert _fold(source, "k.py:2:4", "if")[0]["else"] is None


def _fold(source, decision, top):
    """The rows of the fold of decision in source, as if it were k.py, as the
    source report has them, headed by top, a column for each of its
    possible paths."""
    decisions = manifest.decisions(source, "k.py")
    paths = [
        {"path": path, "tests": untested(0)}
        for path in decision_paths.possible(decisions[decision])
    ]
    return source_report.decision(source, decisions, decision, paths, top)[
        "fold"
    ]
