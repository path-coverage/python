"""Where in its source each part of a decision's tree is, as [line, col,
end_line, end_col], so a page can light the code a fold row stands for."""

import re

from .columns import Columns
from .manifest import Arm, Condition


def located(source, condition, tree):
    """tree with an "at" of [line, col, end_line, end_col] on it and on
    each of its operands, columns counted in characters, so the page can
    mark them in the source. A condition's and an arm's come from its
    extent, a leaf's from where it is written."""
    operands = []
    for operand, node in zip(condition.operands, tree["operands"]):
        if isinstance(operand, Condition):
            node = located(source, operand, node)
        elif isinstance(operand, Arm):
            body = (
                located(source, operand.body, node["body"])
                if operand.body
                else None
            )
            node = {
                **node,
                "body": body,
                "at": position(source, *operand.extent)
                if operand.extent
                else None,
            }
        else:
            node = {
                **node,
                "at": position(
                    source,
                    operand.line,
                    operand.col,
                    operand.end_line,
                    operand.end_col,
                ),
            }
        operands.append(node)
    return {
        **tree,
        "at": position(source, *condition.extent),
        "operands": operands,
    }


def else_at(source, condition):
    """[line, col, line, col] of the else keyword of condition, an if, in
    source, so hovering it can open its fold, as hovering its if does. It
    is None for any other condition, for an if with no else, and for one
    whose else arm is an elif, as an elif is a decision of its own."""
    arms = [
        operand
        for operand in condition.operands
        if isinstance(operand, Arm) and operand.kind == "else"
    ]
    if condition.operator != "if" or not arms:
        return None
    line, col = arms[0].extent[:2]
    lines = source.encode().splitlines(keepends=True)
    before = b"".join(lines[: line - 1]) + lines[line - 1][:col]
    found = re.search(rb"\belse\s*:\s*\Z", before)
    if not found:
        return None
    preceding = before[: found.start()]
    else_line = preceding.count(b"\n") + 1
    else_col = len(preceding) - (preceding.rfind(b"\n") + 1)
    return position(source, else_line, else_col, else_line, else_col + 4)


def position(source, line, col, end_line, end_col):
    """[line, col, end_line, end_col] with the byte columns ast gives as
    character columns."""
    columns = Columns(source)
    return [
        line,
        columns.char(line, col),
        end_line,
        columns.char(end_line, end_col),
    ]
