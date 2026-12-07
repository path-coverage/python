import pytest
from rerun_unsplit import runs_with_each_version


def total(prices):
    """The sum of prices, a split under test."""
    return sum(prices)


def _total_skipping_first(prices):
    """The sum of prices but the first: an original that a test of total
    fails."""
    return sum(prices[1:])


def _total_looped(prices):
    """The sum of prices, added one by one: an original that behaves as
    total does."""
    result = 0
    for price in prices:
        result += price
    return result


def _total_refusing(prices):
    """An original that raises for any prices."""
    raise ValueError(f"no total of {prices}")


def items(prices):
    """How many prices there are, a second split under test."""
    return len(prices)


def _items_doubled(prices):
    """Twice how many prices there are: an original that a test of items
    fails."""
    return 2 * len(prices)


def test_c41d7e01():
    """Example: a run pricing a discount, never calling total, with total
    registered as split from _total_skipping_first.
    While any split is registered every run runs again, with its original
    live, even one reaching no split, which gives the same answer."""
    results = runs_with_each_version(
        lambda: [round(10 * 0.9, 2)], [(total, _total_skipping_first)]
    )
    assert results == [9.0, 9.0]


def test_c41d7e02():
    """Example: a run of total([3, 4]), total registered as split from
    _total_skipping_first.
    When a run reaches a split, it runs again with its original live, so
    the original's different answer, 4, follows the split's 7."""
    results = runs_with_each_version(
        lambda: [total([3, 4])], [(total, _total_skipping_first)]
    )
    assert results == [7, 4]


def test_c41d7e03():
    """Example: a run of total([3, 4]), total registered as split from
    _total_looped.
    A split that behaves as its original did gives the same answer with
    each live."""
    results = runs_with_each_version(
        lambda: [total([3, 4])], [(total, _total_looped)]
    )
    assert results == [7, 7]


def test_c41d7e04():
    """Example: total called after a run of total([3, 4]) that reran it with
    _total_skipping_first live.
    The split's own code is live again once the rerun ends."""
    runs_with_each_version(
        lambda: [total([3, 4])], [(total, _total_skipping_first)]
    )
    assert (total.__code__.co_name, total([3, 4])) == ("total", 7)


def test_c41d7e05():
    """Example: a run of total([3, 4]) with no split registered.
    With no split registered, every run runs once."""
    results = runs_with_each_version(lambda: [total([3, 4])], [])
    assert results == [7]


def test_c41d7e06():
    """Example: a run of total([3, 4]), total registered as split from
    _total_refusing, which raises.
    The rerun's error propagates, and the split's own code is live again
    after it."""
    with pytest.raises(ValueError, match=r"no total of \[3, 4\]"):
        runs_with_each_version(
            lambda: [total([3, 4])], [(total, _total_refusing)]
        )
    assert total.__code__.co_name == "total"


def test_c41d7e07():
    """Example: a run of total([3, 4]) and items([3, 4]), total registered
    as split from _total_skipping_first and items from _items_doubled.
    The rerun has every original live at once, and each split's own code
    is live again after it."""
    pairs = [(total, _total_skipping_first), (items, _items_doubled)]
    results = runs_with_each_version(
        lambda: [total([3, 4]), items([3, 4])], pairs
    )
    assert (results, total.__code__.co_name, items.__code__.co_name) == (
        [7, 2, 4, 4],
        "total",
        "items",
    )
