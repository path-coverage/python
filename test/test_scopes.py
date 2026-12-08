import ast

import pytest

from path_coverage import scopes
from sources import source_of


def test_2f8b6c01():
    """Example: ship, a def on line 1, then bill, a def after it.
    A cover naming ship keeps ship's code alone: not bill's, and not the
    module's, though the module's code also starts on line 1."""
    source = source_of(
        "def ship(order):",
        "    return order.paid",
        "def bill(order):",
        "    return order.total",
    )
    assert scopes.named(source, "ship") == frozenset({("ship", 1)})


def test_2f8b6c03():
    """Example: a file of RATE, a ternary at the top level, then ship, a
    def holding a lambda.
    A file covered whole keeps the code of each of its scopes, the
    module's among them, each by its key as scopes.code_key gives it."""
    source = source_of(
        "RATE = 2 if FAST else 1",
        "def ship(order):",
        "    return sorted(order, key=lambda o: o.paid)",
    )
    assert scopes.whole(source) == frozenset(
        {("<module>", 1), ("ship", 2), ("<lambda>", 3)}
    )


def test_2f8b6c05():
    """Example: ship, a def whose default is a generator expression and
    whose body holds a lambda.
    A cover naming ship keeps its code and the code of each scope that
    its code makes, the lambda; not the generator expression, which the
    module's code makes, as it evaluates the def's defaults."""
    source = source_of(
        "def ship(order, ids=tuple(i for i in IDS)):",
        "    return sorted(order, key=lambda o: o.paid)",
    )
    assert scopes.named(source, "ship") == frozenset(
        {("ship", 1), ("<lambda>", 2)}
    )


OUTSIDE_FORMS = {
    "a class's keyword": [
        "class Shop(metaclass=Meta if FAST else Base):",
        "    pass",
    ],
    "a lambda's keyword-only default": [
        "pick = lambda *, rate=2 if FAST else 1: rate",
    ],
}


@pytest.mark.parametrize(
    "lines", OUTSIDE_FORMS.values(), ids=OUTSIDE_FORMS.keys()
)
def test_2f8b6c06(lines):
    """Example: a conditional in a part of a scope that Python compiles
    into the code around it, not the scope's own.
    That part is evaluated by the module's code, as the compiler has it:
    its conditional is the module's, (<module>, 1)."""
    tree = ast.parse(source_of(*lines))
    evaluating = scopes.code_scopes(tree)
    [conditional] = [n for n in ast.walk(tree) if isinstance(n, ast.IfExp)]
    assert evaluating[conditional] == ("<module>", 1)


def test_2f8b6c04():
    """Example: RATE, a ternary at the top level; ship, a decorated def
    whose default is a ternary and whose body holds a list comprehension;
    total, a def whose body holds a generator expression.
    Each node is evaluated by the code Python compiles it into, named as
    Python names that code, (name, first line). A default is evaluated by
    the code around its def, the module's, which starts on line 1. A list
    comprehension is evaluated by its def's, which starts at its
    decorator. A generator expression's element is evaluated by its own
    code; the expression itself and its first iterable by its def's."""
    source = source_of(
        "RATE = 2 if FAST else 1",
        "@cache",
        "def ship(order, fee=3 if FAST else 4):",
        "    return [o for o in order if o]",
        "def total(orders):",
        "    return sum(o.amount for o in orders)",
    )
    tree = ast.parse(source)
    evaluating = scopes.code_scopes(tree)
    found = {
        ast.unparse(node): evaluating[node]
        for node in ast.walk(tree)
        if isinstance(
            node, (ast.IfExp, ast.ListComp, ast.GeneratorExp, ast.Attribute)
        )
    }
    assert found == {
        "2 if FAST else 1": ("<module>", 1),
        "3 if FAST else 4": ("<module>", 1),
        "[o for o in order if o]": ("ship", 2),
        "(o.amount for o in orders)": ("total", 5),
        "o.amount": ("<genexpr>", 6),
    }
    [generator] = [n for n in ast.walk(tree) if isinstance(n, ast.GeneratorExp)]
    assert evaluating[generator.generators[0].iter] == ("total", 5)
