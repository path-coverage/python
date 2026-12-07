"""How the rows of each flow nest: for each row, the decision it runs
inside, the arm of that decision it is in, and the paths of that decision on
which it runs, so a reader can tell which paths reach a row."""

from dataclasses import dataclass

from . import method_statements, decision_paths, decision_tree, naming
from .manifest import Arm
from .spans import holds

# The place of a row inside no other row's decision.
TOP = {"parent": None, "in": None, "on": None, "leaf": None, "gives": None}


@dataclass(frozen=True)
class Region:
    """Part of a decision's code that a row can be inside: an arm of code, or a
    leaf. owner is the key of the decision's row; extent where it is written,
    (line, col, end_line, end_col) as ast counts them. arm is its arm's kind,
    None for a leaf; on the indices of the decision's possible paths that run
    it; leaf a leaf's index among the decision's leaves, None for an arm."""

    owner: str
    extent: tuple
    arm: str | None
    on: tuple
    leaf: int | None


def of(file):
    """{def decision: {"line:col": place}} for each function in file, a
    source_file.File, as nested places its rows. Example: def f(a): if a:
    x = 1 gives the write the if as its parent, in its then arm, on its
    path 0."""
    return {
        decision: nested(file, rows)
        for decision, rows in method_statements.of(file).items()
    }


def nested(file, rows):
    """{"line:col": place} of each of rows, a flow's in file. Each is
    placed in the innermost region of another row's decision holding all
    of its own decision's code, or, for a row that is no decision, where
    it starts. A place is {"parent": the "line:col" of that decision, "in": its
    arm's kind, "on": the indices of that decision's possible paths, as
    decision_paths.possible orders them, that run the row, "leaf": the index of
    the leaf holding it, "gives": None}. It is TOP for a row in no region."""
    decisions = file.decisions
    regions = [
        region
        for row in rows
        if row.decision
        for region in _regions(file.text, key_of(row), decisions[row.decision])
    ]
    places = {}
    for row in rows:
        decision = decisions[row.decision] if row.decision else None
        span = (
            decision.extent
            if decision
            else (row.line, row.column, row.line, row.column + 1)
        )
        places[key_of(row)] = _placed(span, regions, decision)
    return places


def _placed(span, regions, decision):
    """The place of a row, its code written at span, decision its Condition,
    None for a row that is no decision: in the decision owning the innermost
    region holding span; TOP for none. No region of a row's own decision
    holds it, as each lies strictly inside the decision's code."""
    holding = [region for region in regions if holds(region.extent, span)]
    if not holding:
        return dict(TOP)
    own = _owned(holding)
    leaf, gives = _leaf_place(own, decision, span)
    return {
        "parent": own[0].owner,
        "in": _arm_kind(own),
        "on": sorted(set.intersection(*(set(region.on) for region in own))),
        "leaf": leaf,
        "gives": gives,
    }


def _owned(holding):
    """The regions of holding owned by the owner of the innermost of them."""
    owner = min(holding, key=_inward).owner
    return [region for region in holding if region.owner == owner]


def _arm_kind(own):
    """The kind of the innermost arm among own, one decision's regions; None
    when none of them is an arm."""
    return next(
        (region.arm for region in sorted(own, key=_inward) if region.arm), None
    )


def _leaf_place(own, decision, span):
    """(leaf, gives) of a row, decision its Condition, None for a row that
    is no decision, its code written at span, own the regions of the
    decision that it is placed in. leaf is the index of the innermost leaf of
    own holding it, and gives the values that its decision gives when it is
    that whole leaf; None for each it has not."""
    if not decision:
        return None, None
    leaves = (
        (leaf.leaf, _gives(decision, leaf, span))
        for leaf in sorted(own, key=_inward)
        if leaf.arm is None
    )
    return next(leaves, (None, None))


def _gives(decision, leaf, span):
    """The values decision, a row's Condition, gives when leaf, the region
    holding it, is written exactly at span, the decision being the whole
    leaf; else None."""
    return decision_paths.values(decision) if leaf.extent == span else None


def _inward(region):
    """The sort key putting inner regions first. Regions holding one row
    nest, as code does. So of two, the inner starts later, or ends sooner
    when both start together."""
    line, col, end_line, end_col = region.extent
    return (-line, -col, end_line, end_col)


def _regions(source, owner, condition):
    """The regions of condition, the decision of the row keyed owner: its
    arms', then its leaves'."""
    possible = decision_paths.possible(condition)
    node = decision_tree.node(source, condition, possible)
    return (
        _arm_regions(owner, condition, node)
        + _case_regions(owner, condition)
        + _leaf_regions(owner, condition, possible)
    )


def _case_regions(owner, condition):
    """The regions of the case bodies of condition, a match's; none for
    any other decision, which has no cases. A case's body runs on the
    paths that pick it, as decision_paths.cases_picked gives them."""
    if not condition.cases:
        return []
    picked = decision_paths.cases_picked(condition)
    return [
        Region(
            owner,
            body,
            "case",
            tuple(i for i, each in enumerate(picked) if each == index),
            None,
        )
        for index, body in enumerate(condition.cases)
    ]


def _leaf_regions(owner, condition, possible):
    """The regions of condition's leaves, in no arm, each run on the paths
    of possible with an outcome at its index."""
    return [
        Region(
            owner,
            (leaf.line, leaf.col, leaf.end_line, leaf.end_col),
            None,
            tuple(
                i for i, path in enumerate(possible) if path[index] is not None
            ),
            index,
        )
        for index, leaf in enumerate(condition.leaves())
    ]


def _arm_regions(owner, condition, node):
    """The regions of condition's arms, node its tree, each named by its
    kind and run on the paths that take it; none for an arm of no code,
    which holds no row. Its arms are its own operands alone: only a
    choice has arms, and no choice folds into another's condition, as
    manifest.FOLDABLE says."""
    return [
        Region(owner, operand.extent, operand.kind, _taking(operand_node), None)
        for operand, operand_node in zip(condition.operands, node["operands"])
        if isinstance(operand, Arm) and operand.extent is not None
    ]


def _taking(node):
    """The indices of the paths that take the arm whose tree is node."""
    return tuple(i for i, took in enumerate(node["cells"]) if took is True)


def key_of(row):
    """The "line:col" key of row, from its name."""
    return naming.place_of(row.name)
