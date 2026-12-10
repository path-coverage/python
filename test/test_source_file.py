import ast

import pytest

from path_coverage import naming, scopes
from path_coverage.source_file import File
from sources import TOTAL, source_of

# tag, whose line 2 holds "é", two bytes in UTF-8, before its if.
TAG = source_of(
    "def tag(order):",
    '    label = "é" if order["paid"] else "-"',
    "    return label",
)


def test_9d4e2a01():
    """Example: total, a for loop whose body holds an if, in
    src/loop_orders.py.
    File.of parses the text once: its one decision, the if at 4:8, is named
    in the file's path, and its node is the If in the file's own tree."""
    file = File.whole("src/loop_orders.py", TOTAL)
    assert (file.path, file.text) == ("src/loop_orders.py", TOTAL)
    assert list(file.decisions) == ["src/loop_orders.py:4:8"]
    ifs = [node for node in ast.walk(file.tree) if isinstance(node, ast.If)]
    assert [file.nodes["src/loop_orders.py:4:8"]] == ifs


def test_9d4e2a02():
    """Example: tag, whose line 2 holds "é" before its if, at byte 17.
    A File carries the columns of its own text, so a byte column on its
    line is given in characters, one fewer for the é's two bytes."""
    file = File.whole("src/tags.py", TAG)
    assert file.columns.place(2, 17) == "2:16"


def test_9d4e2a04():
    """Example: tag, whose line 2 holds "é", 76 bytes in UTF-8.
    A File carries the sha256 of its text's UTF-8 bytes, as shasum gives
    it for the file on disk, so a later step can tell whether the file that
    it reads is the one that this run measured."""
    file = File.whole("src/tags.py", TAG)
    assert (
        file.sha256
        == "26006c4bf5abe66db96be95351ffa861df96f170489b6ba55332430f6b57819c"
    )


ORDERS = source_of(
    "FAST = True",
    "def plain(f):",
    "    return f",
    "class Order(dict if FAST else object):",
    "    @(staticmethod if FAST else plain)",
    "    def ship(fast, rate=2 if FAST else 1, *, tax=3 if FAST else 0):",
    "        def pack(box):",
    "            return box if fast else None",
    "        return rate if fast else tax",
    "    size = 4 if FAST else 2",
    "def bill(total): return total if total else 0",
    "retry = lambda n=1 if FAST else 2: n if n else 0",
)


def test_9d4e2a05():
    """Example: decisions in a class's bases, a method's decorator, its
    defaults, a def nested in it, its body, a class attribute, a one-line
    def, and a lambda's default and body.
    Each decision is evaluated by the code of its innermost def, class or
    lambda, else the module's, named as Python names it: (name, first
    line), its first decorator's when decorated, and line 1 for the
    module's. A default, a decorator or a base is evaluated by the code
    around the def or class, not by its own."""
    file = File.whole("src/orders.py", ORDERS)
    evaluated = sorted(
        (naming.line_of(name), file.evaluating[node])
        for name, node in file.nodes.items()
    )
    assert evaluated == [
        (4, ("<module>", 1)),
        (5, ("Order", 4)),
        (6, ("Order", 4)),
        (6, ("Order", 4)),
        (8, ("pack", 7)),
        (9, ("ship", 5)),
        (10, ("Order", 4)),
        (11, ("bill", 11)),
        (12, ("<lambda>", 12)),
        (12, ("<module>", 1)),
    ]


def test_9d4e2a06():
    """Example: orders, covered as ::Order.
    A File holds only what its cover keeps: the decisions Order's code and
    ship's evaluate, ship's defaults and decorator among them, and the defs
    whose own code is kept, ship's and pack's, nested in it."""
    file = File.of("src/orders.py", ORDERS, scopes.named(ORDERS, "Order"))
    assert sorted(file.decisions) == [
        "src/orders.py:10:13",
        "src/orders.py:5:19",
        "src/orders.py:6:26",
        "src/orders.py:6:51",
        "src/orders.py:8:23",
        "src/orders.py:9:20",
    ]
    assert list(file.collected) == [
        "src/orders.py:6:4",
        "src/orders.py:7:8",
    ]


@pytest.mark.parametrize(
    "cover",
    [
        "src/orders.py",
        "src/orders.py::Order",
        "src/orders.py::Order.ship",
        "src/orders.py::Order.ship.pack",
        "src/orders.py::bill",
    ],
)
def test_9d4e2a07(cover):
    """Example: orders, covered whole and as each of four qualnames.
    Whatever the cover, a File's decisions are exactly those that its kept
    code evaluates, and its defs exactly those whose own code is kept."""
    _, keeping = scopes.parse(cover)
    kept = keeping(ORDERS, "src/orders.py")
    whole = File.of("src/orders.py", ORDERS, scopes.whole(ORDERS))
    file = File.of("src/orders.py", ORDERS, kept)
    assert list(file.decisions) == [
        name
        for name, node in whole.nodes.items()
        if whole.evaluating[node] in kept
    ]
    assert list(file.collected) == [
        name
        for name, (node, _) in whole.collected.items()
        if scopes.code_key(node) in kept
    ]


def test_9d4e2a03():
    """Example: ship, its if at 2:4 and its return's or at 4:19, keeping
    the or and a decision of another file.
    A kept File keeps its decisions that are named, and only their nodes,
    so its decisions and its nodes name the same decisions."""
    text = source_of(
        "def ship(order, express):",
        "    if order.paid:",
        "        order.pack()",
        "    return express or order.ready",
    )
    kept = File.whole("src/ship.py", text).kept(
        {"src/ship.py:4:19", "src/fee.py:2:4"}
    )
    assert (list(kept.decisions), list(kept.nodes)) == (
        ["src/ship.py:4:19"],
        ["src/ship.py:4:19"],
    )


def test_9d4e2a08():
    """Example: Order, covered whole, its functions collected twice.
    A File's functions are collected once, as every reader of its rows,
    names, lasts and loops asks for them, and a run reads them from each
    covered file many times."""
    file = File.whole("src/orders.py", ORDERS)
    assert file.collected is file.collected


def test_9d4e2a09():
    """Example: Order, covered whole, its File made twice, as a run makes
    it to instrument the file and again to report it, its measured keys
    given once as a set and once as a list; and made of other text.
    A File depends only on its path, text and measured keys, so one is
    made once for each, and all found from it once with it; other text
    gets a File of its own."""
    measured = scopes.whole(ORDERS)
    first = File.of("src/orders.py", ORDERS, set(measured))
    again = File.of("src/orders.py", ORDERS, list(measured))
    edited = File.of("src/orders.py", ORDERS + "\nTAX = 20\n", measured)
    assert [again is first, edited is first] == [True, False]


def test_9d4e2a0a():
    """Example: Order, covered whole, asked twice for what one finder
    finds of it under one key, and once under another key.
    What is found from a File under a key is found once, then kept with
    it, as a report asks for each function's machine many times; another
    key finds afresh."""
    file = File.whole("src/orders.py", ORDERS)
    asked = []

    def defs(found_in):
        """The names of found_in's functions, noting each time it is asked."""
        asked.append(found_in)
        return [node.name for node in found_in.functions()]

    found = [file.once("defs", defs), file.once("defs", defs)]
    file.once(("defs", True), defs)
    assert [found[1] is found[0], asked] == [True, [file, file]]
