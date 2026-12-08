from pathlib import Path

from path_coverage import paths_tree, decision_paths
from path_coverage.source_file import File
from sources import SIZE, source_of

TOP = (None, None, None, None, None)


def _places(source):
    """(parent, in, on, leaf, gives) of each row of source's one flow, its
    def on line 1, as if source were k.py."""
    rows = paths_tree.of(File.whole("k.py", source))["k.py:1:0"]
    keys = ("parent", "in", "on", "leaf", "gives")
    return {
        key: tuple(place[name] for name in keys) for key, place in rows.items()
    }


def test_5be7c008():
    """Example: refund, an if of not (a and b) whose then arm returns.
    The and is a row in the if's one leaf, but only part of it, as the not
    is outside it, so what it gives the leaf is not known. It gives
    nothing, though it names the leaf that it is in."""
    source = source_of(
        "def refund(a, b):",
        "    if not (a and b):",
        "        return 1",
    )
    assert _places(source) == {
        "2:4": TOP,
        "2:14": ("2:4", None, [0, 1], 0, None),
        "3:8": ("2:4", "then", [0], None, None),
    }


def test_5be7c001():
    """Example: pick, an if of a and b holding an if of b, each arm of
    which returns.
    Each row names its parent, the decision whose arm it is in, that arm, and
    on, the parent's possible paths it runs on, by index: the inner if runs
    only on the outer's one path that takes its then arm. A row at the top
    of the function has none of these. The and, the outer if's predicate,
    is a row in that if's one leaf, giving it true only where a and b
    are."""
    source = source_of(
        "def pick(a, b):",
        "    if a and b:",
        "        if b:",
        "            return 1",
        "        else:",
        "            return 2",
    )
    assert _places(source) == {
        "2:4": TOP,
        "2:9": ("2:4", None, [0, 1], 0, [True, False, False]),
        "3:8": ("2:4", "then", [0], None, None),
        "4:12": ("3:8", "then", [0], None, None),
        "6:12": ("3:8", "else", [1], None, None),
    }


def test_5be7c002():
    """Example: odd, an if of a whose then arm passes, a conditional
    expression returned in its else.
    The pass is no row; the conditional expression runs in the else, on the
    if's false path."""
    source = source_of(
        "def odd(a, b):",
        "    if a:",
        "        pass",
        "    else:",
        "        return 1 if b else 2",
    )
    assert _places(source) == {
        "2:4": TOP,
        "5:17": ("2:4", "else", [1], None, None),
    }


def test_5be7c003():
    """Example: kept, an and of a and an any of a generator.
    A row inside a leaf of its parent is in no arm, names that leaf by its
    index, and runs on each of its parent's paths that evaluate the leaf.
    The any runs where a was true, not where it was false.
    The any is the whole of that leaf, so it also names what each of its
    own possible paths gives the leaf: its value, False with 0 items, else
    its last answer."""
    source = source_of(
        "def kept(a, xs):",
        "    while a and any(x > 1 for x in xs): break",
    )
    gives = [False, True, False, True, False]
    assert _places(source) == {
        "2:12": TOP,
        "2:16": ("2:12", None, [0, 1], 1, gives),
    }


def test_5be7c004():
    """Example: each_if, an and of a and a conditional expression of b
    whose else arm is an any.
    A row inside an arm of a decision runs only on that decision's paths
    that take the arm: the any runs where b was false. The conditional
    expression itself is a row, the whole of the and's second leaf, giving
    it a value not known on each of its paths, as neither arm's truthiness
    is noted.
    The any is in an arm, in no leaf, so gives nothing."""
    source = source_of(
        "def each_if(a, b, xs):",
        "    while a and (3 if b else any(x for x in xs)): break",
    )
    assert _places(source) == {
        "2:12": TOP,
        "2:19": ("2:12", None, [0, 1], 1, [None, None]),
        "2:29": ("2:19", "else", [1], None, None),
    }


def test_5be7c006():
    """Example: size, a conditional expression whose else arm is another.
    The inner conditional expression is a decision of its own, not part of
    the outer one's, so it is a row of its own, placed in the outer's else
    arm, on its false path."""
    source = source_of(
        "def size(n, big):",
        '    return "big" if big else ("some" if n > 1 else "none")',
    )
    assert _places(source) == {
        "2:17": TOP,
        "2:37": ("2:17", "else", [1], None, None),
    }


def test_5be7c007():
    """Example: pick, a conditional expression whose else arm is an or of b
    and an any.
    The any is in the else arm and in the or's second leaf, the
    expression's third. So it runs only on the paths that take the else
    arm and evaluate that leaf: where a and b were both false. It is the
    whole of its leaf, so gives the leaf its value."""
    source = source_of(
        "def pick(a, b, xs):",
        "    while 1 if a else (b or any(x for x in xs)): break",
    )
    assert _places(source) == {
        "2:12": TOP,
        "2:28": ("2:12", "else", [2, 3], 2, [False, True, False, True, False]),
    }


def test_5be7c009():
    """Example: size, a match of four cases, each returning.
    A case's body is a region of the match, run on the paths that pick
    that case, as decision_paths.cases_picked gives them: each return is
    placed in its case, on its own path."""
    assert _places(SIZE) == {
        "2:4": TOP,
        "4:12": ("2:4", "case", [0], None, None),
        "6:12": ("2:4", "case", [1], None, None),
        "8:12": ("2:4", "case", [2], None, None),
        "10:12": ("2:4", "case", [3], None, None),
    }


def test_5be7c005():
    """Example: every Python file of the package's src and test.
    Every row placed in a parent is placed in a row of its own flow, on
    some of that parent's possible paths and on none it does not have: no
    row hangs from nothing, or runs on no path. And no row is its own
    ancestor: following parents from any row reaches the top."""
    root = Path(__file__).resolve().parent.parent
    files = sorted(
        [*root.glob("src/path_coverage/**/*.py"), *root.glob("test/*.py")]
    )
    misplaced = {
        str(path.relative_to(root)): _misplaced(path.read_text())
        for path in files
    }
    assert misplaced == {name: [] for name in misplaced}


def _misplaced(source):
    """Each misfit of every flow of source, as if it were k.py. The misfits
    are a parent that is no row of its flow, a row on no path, a path that
    its parent does not have, and a row that is its own ancestor."""
    file = File.whole("k.py", source)
    decisions = file.decisions
    found = []
    for rows in paths_tree.of(file).values():
        inner = [place for place in rows.values() if place["parent"]]
        for place in inner:
            parent = place["parent"]
            possible = range(
                len(decision_paths.possible(decisions[f"k.py:{parent}"]))
            )
            found += sorted({parent} - set(rows))
            found += ["no path"] * (place["on"] == [])
            found += sorted(set(place["on"]) - set(possible))
        found += _looped(rows)
    return found


def _looped(rows):
    """The key each row of rows, a flow's places, reaches after as many
    steps up its parents as rows has rows: none, unless a row is its own
    ancestor, as every other walk reaches the top."""
    reached = []
    for key in rows:
        at = key
        for _ in rows:
            at = rows.get(at, {}).get("parent")
        reached.append(at)
    return list(filter(None, reached))
