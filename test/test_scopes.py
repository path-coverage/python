from path_coverage import scopes


def test_2f8b6c01():
    """Example: ship, a def on lines 1 and 2, then bill, a def on line 3.
    A cover naming ship keeps its lines alone, from its def line to its
    last, not the line of the def after it."""
    source = (
        "def ship(order):\n"
        "    return order.paid\n"
        "def bill(order):\n"
        "    return order.total\n"
    )
    assert scopes.lines(source, "ship") == frozenset({1, 2})


def test_2f8b6c02():
    """Example: the decision src/a:b.py:3:4, its path holding a colon.
    It is kept by the lines kept for src/a:b.py, line 3, the colon in its
    path being no part of its line."""
    name = "src/a:b.py:3:4"
    assert scopes.keeps(name, {"src/a:b.py": frozenset({3})}) is True
