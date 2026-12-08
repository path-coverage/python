"""A covered module for the plugin tests: two functions, one decision each."""


def is_late(order):
    """True when order is past its due day and still unpaid."""
    return order["due"] < order["today"] and not order["paid"]


def label(order):
    """The label of order: rush when it is express."""
    if order["express"]:
        return "rush"
    return "standard"
