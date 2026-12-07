import ast

from path_coverage import naming
from path_coverage.source_file import File
from sources import TOTAL

# tag, whose line 2 holds "é", two bytes in UTF-8, before its if.
TAG = (
    "def tag(order):\n"
    '    label = "é" if order["paid"] else "-"\n'
    "    return label\n"
)


def test_9d4e2a01():
    """Example: total, a for loop whose body holds an if, in
    src/loop_orders.py.
    File.of parses the text once: its one decision, the if at 4:8, is named
    in the file's path, and its node is the If in the file's own tree."""
    file = File.of("src/loop_orders.py", TOTAL)
    assert (file.path, file.text) == ("src/loop_orders.py", TOTAL)
    assert list(file.decisions) == ["src/loop_orders.py:4:8"]
    ifs = [node for node in ast.walk(file.tree) if isinstance(node, ast.If)]
    assert [file.nodes["src/loop_orders.py:4:8"]] == ifs


def test_9d4e2a02():
    """Example: tag, whose line 2 holds "é" before its if, at byte 17.
    A File carries the columns of its own text, so a byte column on its
    line is given in characters, one fewer for the é's two bytes."""
    file = File.of("src/tags.py", TAG)
    assert file.columns.place(2, 17) == "2:16"


def test_9d4e2a04():
    """Example: tag, whose line 2 holds "é", 76 bytes in UTF-8.
    A File carries the sha256 of its text's UTF-8 bytes, as shasum gives
    it for the file on disk, so a later step can tell whether the file that
    it reads is the one that this run measured."""
    file = File.of("src/tags.py", TAG)
    assert (
        file.sha256
        == "26006c4bf5abe66db96be95351ffa861df96f170489b6ba55332430f6b57819c"
    )


def test_9d4e2a05():
    """Example: decisions in a class's bases, a method's decorator, its
    defaults, its body, a class attribute, a one-line def, and a lambda's
    default and body.
    Each decision is evaluated by the code of its innermost def, class or
    lambda, given by the first line Python gives that code (its first
    decorator's, when decorated), 0 for the module's own. A default, a
    decorator or a base is evaluated by the code around the def or class,
    not by its own."""
    text = (
        "FAST = True\n"
        "def plain(f):\n"
        "    return f\n"
        "class Order(dict if FAST else object):\n"
        "    @(staticmethod if FAST else plain)\n"
        "    def ship(fast, rate=2 if FAST else 1, *, tax=3 if FAST else 0):\n"
        "        return rate if fast else tax\n"
        "    size = 4 if FAST else 2\n"
        "def bill(total): return total if total else 0\n"
        "retry = lambda n=1 if FAST else 2: n if n else 0\n"
    )
    file = File.of("src/orders.py", text)
    lines = sorted(
        (naming.line_of(name), line) for name, line in file.evaluated_in.items()
    )
    assert lines == [
        (4, 0),
        (5, 4),
        (6, 4),
        (6, 4),
        (7, 5),
        (8, 4),
        (9, 9),
        (10, 0),
        (10, 10),
    ]


def test_9d4e2a03():
    """Example: ship, its if at 2:4 and its return's or at 4:19, keeping
    the or and a decision of another file.
    A kept File keeps its decisions that are named, and only their nodes,
    so its decisions and its nodes name the same decisions."""
    text = (
        "def ship(order, express):\n"
        "    if order.paid:\n"
        "        order.pack()\n"
        "    return express or order.ready\n"
    )
    kept = File.of("src/ship.py", text).kept(
        {"src/ship.py:4:19", "src/fee.py:2:4"}
    )
    assert (list(kept.decisions), list(kept.nodes)) == (
        ["src/ship.py:4:19"],
        ["src/ship.py:4:19"],
    )
