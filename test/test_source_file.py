import ast

from path_coverage.source_file import File
from sources import TOTAL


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
    text = 'def tag(order):\n    label = "é" if order["paid"] else "-"\n    return label\n'
    file = File.of("src/tags.py", text)
    assert file.columns.place(2, 17) == "2:16"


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
    kept = File.of("src/ship.py", text).kept({"src/ship.py:4:19", "src/fee.py:2:4"})
    assert (list(kept.decisions), list(kept.nodes)) == (["src/ship.py:4:19"], ["src/ship.py:4:19"])
