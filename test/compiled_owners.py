"""Which code runs each decision, as Python's own compiler says: an oracle
for the flows, independent of path_coverage's reading of the tree."""

import ast
import dis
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
    A decision the compiler leaves out, eg in the body of a while False,
    has the code of the def enclosing it, as no instruction can say. It
    raises when the compiled code names more than one owner."""
    tree = ast.parse(text)
    parent = _parents(compile(text, "k.py", "exec"))
    return {
        decision: _owner_of(node, tree, parent)
        for decision, node in nodes.items()
    }


def module_key(text):
    """The (co_name, co_firstlineno) of text's module code, the owner
    owners gives each decision outside every def."""
    return _key(compile(text, "k.py", "exec"))


def _owner_of(node, tree, parent):
    """The key of the one code whose flow runs node: the innermost codes
    with an instruction overlapping node, each folded as _folded folds it.
    The compiler may place a decision's jump outside its own span, eg a
    filter's at its element, so overlap, not containment, finds them. The
    instructions making a def span all of it, so they run none of what it
    holds. With no instruction left, node inside a statement of tree was
    compiled away, and its code is that of the def enclosing it there, as
    _enclosing gives it; a node in no statement of tree has no owner."""
    hits = {
        code
        for code in parent
        for where in _running(code)
        if _overlaps(where, node)
    }
    if not hits and any(_contains(each, node) for each in tree.body):
        return _key(_enclosing(node, tree, parent))
    inner = [code for code in hits if not _holds_any(code, hits, parent)]
    found = {_key(_folded(code, parent)) for code in inner}
    if len(found) != 1:
        raise AssertionError(f"{len(found)} owners of {node!r}: {found}")
    return found.pop()


def _running(code):
    """The positions of code's instructions that run code of its own: each
    but those at a MAKE_FUNCTION's position, which make a def, lambda or
    comprehension and span the whole of it."""
    instructions = list(dis.get_instructions(code))
    making = {
        each.positions
        for each in instructions
        if each.opname == "MAKE_FUNCTION"
    }
    return [
        tuple(each.positions)
        for each in instructions
        if each.positions not in making
    ]


def _enclosing(node, tree, parent):
    """The code compiled for the innermost def of tree enclosing node, found
    by its name and first line, a decorator's when it has one; the
    module's code when no def encloses node."""
    defs = [
        each
        for each in ast.walk(tree)
        if isinstance(each, (ast.FunctionDef, ast.AsyncFunctionDef))
        and _contains(each, node)
    ]
    if not defs:
        return next(code for code, up in parent.items() if up is None)
    innermost = max(defs, key=lambda each: (each.lineno, each.col_offset))
    first = min(
        [innermost.lineno] + [each.lineno for each in innermost.decorator_list]
    )
    (found,) = [
        code
        for code in parent
        if (code.co_name, code.co_firstlineno) == (innermost.name, first)
    ]
    return found


def _contains(outer, node):
    """True when node's span lies within outer's."""
    return (outer.lineno, outer.col_offset) <= (
        node.lineno,
        node.col_offset,
    ) and (node.end_lineno, node.end_col_offset) <= (
        outer.end_lineno,
        outer.end_col_offset,
    )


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
