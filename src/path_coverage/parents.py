"""Parents: which node of a parse holds which. The one place a parse's
{child: parent} is made."""

import ast


def parents(tree):
    """{node: the node holding it} of every node in tree but tree itself,
    which nothing in it holds."""
    return {
        child: parent
        for parent in ast.walk(tree)
        for child in ast.iter_child_nodes(parent)
    }
