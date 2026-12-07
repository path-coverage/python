"""The tree of a decision, from decision_tree.tree_of, as its row's fold in
a flow shows it: a grid whose columns are the decision's paths, as page data
holds its rows, each a kind, a branch, a label, where its code is and a cell
per path."""

from . import code_tokens, kinds
from .kinds.block import ITEMS

# The branches joining each operand's row to its operator's. A branch is
# a string of kinds, one letter per cell: t a tee, l an ell, v a bar, h a
# dash, s a space. TEE is the branch to an operand with more after it, ELL
# to the last; BAR the indent under an operand with more after it, its bar
# running on down to them, GAP under the last.
TEE, ELL, BAR, GAP = "ths", "lhs", "vss", "sss"

# [text, mark, hover] of a leaf's or a condition's cell, by the value it
# took on the path: a letter, or a block call's count of items.
OUTCOMES = {
    True: ["T"],
    False: ["F"],
    None: [""],
    **{item: [text] for item, text in zip(ITEMS, "01*")},
}

# [text, mark] of a ternary's arm's cell: taken on a path that took it,
# else blank.
TAKEN = {True: ["", "taken"], False: [""]}

# [text, mark] of the cell of an arm that returns or raises: leaves on a
# path that took it, so left the function there, else blank.
LEAVES = {True: ["", "leaves"], False: [""]}


def rows(decision, colours=code_tokens.PLAIN):
    """The rows of decision's fold, a decision tree as
    decision_locations.located gives it. First comes its own row, naming its
    operator, or its label, eg if/else, each path's count, and where its
    else keyword is, if it has one. Then come the rows of its operands, the
    code of each coloured by colours, its file's, as code_tokens.colours
    gives them."""
    own = {
        "kind": "decision",
        "branch": "",
        "label": code_tokens.label_code(
            decision.get("label", decision["operator"])
        ),
        "at": decision.get("at"),
        "else": decision.get("else_at"),
        "counts": decision["counts"],
    }
    return [own, *_operand_rows(decision, "", colours)]


def values(cells, names=OUTCOMES):
    """The cells of a row, as page data holds them, each [text, mark, hover]
    as names gives it, None for a mark or hover it has none of. Example:
    True and False give ["T", None, None], ["F", None, None]."""
    return [[*names[value], None, None][:3] for value in cells]


def shown(condition):
    """The operands of condition a fold shows: a ternary's arms, as its arms
    are part of its one expression. For any other, eg an if or a filter, it
    shows no arm, as the arm that a path takes follows from its predicate. It
    shows each arm's body, and, for an arm that returns or raises, where paths
    leave the function."""
    operands = condition["operands"]
    if condition["operator"] == "ternary":
        return operands
    found = []
    for operand in operands:
        if "arm" not in operand:
            found.append(operand)
            continue
        found += [part for part in (operand["body"], _leaving(operand)) if part]
    return found


def _leaving(arm):
    """{"leaves": return or raise, "cells", "at"} for arm when it leaves the
    function, as its leaving says; None for an arm that does not. Its cells
    mark the paths that took it, so left the function, and its at is where
    its code is."""
    word = arm["leaving"]
    return word and {"leaves": word, "cells": arm["cells"], "at": arm.get("at")}


def _operand_rows(condition, indent, colours):
    """The rows of a condition's operands, each branching from its operator
    after indent; a nested condition's operands, and those of an arm's
    condition, follow its own row, indented under its branch."""
    operands = shown(condition)
    found = []
    for i, operand in enumerate(operands):
        tip = i == len(operands) - 1
        branch = indent + (ELL if tip else TEE)
        under = indent + (GAP if tip else BAR)
        found += _node_rows(operand, branch, under, colours)
    return found


def _node_rows(operand, branch, under, colours):
    """The rows of one operand of a condition, branching after branch, any
    operands of its own indented to under."""
    if "arm" in operand:
        return _arm_rows(operand, branch, under, colours)
    if "leaves" in operand:
        label = code_tokens.label_code(operand["leaves"])
        cells = values(operand["cells"], LEAVES)
        return [_row("leaves", branch, label, operand["at"], cells)]
    if "operator" not in operand:
        return [_operand_row(operand, branch, colours)]
    label = code_tokens.label_code(operand["operator"])
    cells = values(operand["cells"])
    own = _row("subtree", branch, label, operand.get("at"), cells)
    return [own, *_operand_rows(operand, under, colours)]


def _row(kind, branch, label, at, cells):
    """A row of kind, branching after branch, showing label, for the code
    at at, with its outcome on each path in cells."""
    return {
        "kind": kind,
        "branch": branch,
        "label": label,
        "at": at,
        "cells": cells,
    }


def _arm_rows(arm, branch, under, colours):
    """A ternary's arm's row, ? for then and : for else: an arm holding a
    condition showing the condition's operator and value, its operands
    below; a plain arm its text, as an operand's reads, marking the paths
    taking it."""
    body = arm["body"]
    code = (
        code_tokens.label_code(body["operator"])
        if body
        else colours.span(arm.get("at"), arm["text"])
    )
    label = code_tokens.marked_code(kinds.of("ternary").arm_mark(arm), code)
    cells = values(body["cells"]) if body else values(arm["cells"], TAKEN)
    own = _row("arm", branch, label, arm.get("at"), cells)
    return [own, *_operand_rows(body, under, colours)] if body else [own]


def _operand_row(operand, branch, colours):
    """One operand's row: its branch, text, coloured as the code it is,
    written over more than one line read as one, each line break and the
    indent around it one space, and its outcome on each path."""
    at = operand.get("at")
    label = colours.span(at, operand["text"])
    return _row("operand", branch, label, at, values(operand["cells"]))
