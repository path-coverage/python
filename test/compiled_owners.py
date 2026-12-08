"""Which code runs each decision, as Python's own compiler says: an oracle
for the flows, independent of path_coverage's reading of the tree."""

import inspect
import types

# The names of the codes with no flow of their own: each folds into the
# code holding it, as path_coverage's flows fold them.
FOLDED = {
    "<lambda>",
    "<genexpr>",
    "<listcomp>",
    "<setcomp>",
    "<dictcomp>",
    "__annotate__",
}


def owners(text, nodes):
    """{decision: (co_name, co_firstlineno)} of the code whose flow runs
    each decision of nodes, {decision: its ast node}, in text compiled as
    a module: a def's own code, or the module's for one outside every def.
    It raises when the compiled code names more than one owner."""
    parent = _parents(compile(text, "k.py", "exec"))
    return {
        decision: _owner_of(node, parent) for decision, node in nodes.items()
    }


def module_key(text):
    """The (co_name, co_firstlineno) of text's module code, the owner
    owners gives each decision outside every def."""
    return _key(compile(text, "k.py", "exec"))


def _owner_of(node, parent):
    """The key of the one code whose flow runs node: the innermost codes
    with an instruction overlapping node, each folded as _folded folds it.
    The compiler may place a decision's jump outside its own span, eg a
    filter's at its element, so overlap, not containment, finds them."""
    hits = {
        code
        for code in parent
        for where in code.co_positions()
        if _overlaps(where, node)
    }
    inner = [code for code in hits if not _holds_any(code, hits, parent)]
    found = {_key(_folded(code, parent)) for code in inner}
    if len(found) != 1:
        raise AssertionError(f"{len(found)} owners of {node!r}: {found}")
    return found.pop()


def _parents(top):
    """{code: the code holding it} for every code inside top, and top
    itself, held by None."""
    parent = {top: None}
    waiting = [top]
    while waiting:
        code = waiting.pop()
        for const in code.co_consts:
            if isinstance(const, types.CodeType):
                parent[const] = code
                waiting.append(const)
    return parent


def _holds_any(code, hits, parent):
    """True when code holds, at any depth, another of hits."""
    for other in hits:
        up = parent[other]
        while up is not None:
            if up is code:
                return True
            up = parent[up]
    return False


def _folded(code, parent):
    """The code whose flow code's instructions belong to: code itself for a
    def's, else that of the code holding it, the module's last of all."""
    while parent[code] is not None and not _is_def(code):
        code = parent[code]
    return code


def _is_def(code):
    """True for a def's own code: optimized, as a class body's and a
    module's are not, and none of FOLDED."""
    optimized = bool(code.co_flags & inspect.CO_OPTIMIZED)
    return optimized and code.co_name not in FOLDED


def _overlaps(position, node):
    """True when an instruction at position, (line, end line, column, end
    column), shares any of node's span; one with no position shares none."""
    line, end_line, column, end_column = position
    if None in position:
        return False
    starts_before_end = (line, column) < (node.end_lineno, node.end_col_offset)
    ends_after_start = (node.lineno, node.col_offset) < (end_line, end_column)
    return starts_before_end and ends_after_start


def _key(code):
    """code's (co_name, co_firstlineno), as path_coverage keys a code."""
    return (code.co_name, code.co_firstlineno)
