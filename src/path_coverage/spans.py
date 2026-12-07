"""Spans: where code is written, (line, col, end_line, end_col), as ast
counts them. The one place a node's span is taken and one span is found
inside another."""


def span(node):
    """Where node is written, (line, col, end_line, end_col), as ast counts
    them."""
    return (node.lineno, node.col_offset, node.end_lineno, node.end_col_offset)


def holds(outer, inner):
    """True when the span outer holds the span inner, ends included. A
    span of None, as an instruction with no place has, lies inside
    nothing."""
    return (
        inner is not None and outer[:2] <= inner[:2] and inner[2:] <= outer[2:]
    )
