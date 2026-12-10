import ast
import typing


def _reachable(*roots):
    """Every ast node class a tree can hold below a node of roots, by the
    grammar ast declares in each class's _field_types: each class's
    subclasses, and each class any field of one can hold. An abstract
    class, eg ast.pattern, has no fields, only subclasses."""
    found, waiting = set(), list(roots)
    while waiting:
        each = waiting.pop()
        if each in found:
            continue
        found.add(each)
        waiting.extend(each.__subclasses__())
        for field in each._fields:
            waiting.extend(_node_classes(each._field_types[field]))
    return found


def _node_classes(kind):
    """The ast node classes a field of type kind can hold: kind itself, or
    those inside a list[...] or an optional ... | None."""
    if isinstance(kind, type):
        return [kind] if issubclass(kind, ast.AST) else []
    return [
        each for arg in typing.get_args(kind) for each in _node_classes(arg)
    ]


def test_5c19ad01():
    """Example: the classes the grammar lets an expression or a case's
    pattern hold, at any depth.
    None is a statement, a type parameter or a case, so no def, class or
    type alias can sit inside the expression a decision is evaluated in.
    Only a lambda, a generator expression or a comprehension can, which
    each run as part of the code evaluating it. The walk reaches into a
    comprehension and a lambda's arguments, so it sees the whole grammar
    below an expression."""
    below = _reachable(ast.expr, ast.pattern)
    assert {ast.comprehension, ast.arguments, ast.Lambda} <= below
    assert [
        each
        for each in below
        if issubclass(each, (ast.stmt, ast.type_param, ast.match_case))
    ] == []


def test_5c19ad02():
    """Example: the classes the grammar lets an if statement hold.
    Its body holds statements, so a def, a class and a match's case are
    among them: the walk finds a statement wherever the grammar lets one
    be."""
    below = _reachable(ast.If)
    assert {ast.FunctionDef, ast.ClassDef, ast.match_case} <= below
