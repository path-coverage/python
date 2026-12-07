from path_coverage import scopes


def test_2f8b6c01():
    """Example: ship, a def on lines 1 and 2, then bill, a def on line 3.
    A cover naming ship keeps its lines alone, from its def line to its
    last, not the line of the def after it."""
    source = "def ship(order):\n    return order.paid\ndef bill(order):\n    return order.total\n"
    assert scopes.lines(source, "ship") == frozenset({1, 2})


def test_2f8b6c02():
    """Example: the decision src/a:b.py:3:4, its path holding a colon.
    Its line is read from the end of its name, so a colon in the path is
    no part of it, and it is kept by the lines kept for src/a:b.py."""
    name = "src/a:b.py:3:4"
    assert (scopes.line(name), scopes.keeps(name, {"src/a:b.py": frozenset({3})})) == (3, True)
