"""Finds every condition decision in source without running it: each outermost
`and` or `or`, with the conditions nested in it."""

import ast
import bisect
import functools
import io
import tokenize
from dataclasses import dataclass, field

from . import leaving, naming
from .columns import Columns
from .parents import parents
from .spans import span

OPERATORS = {ast.And: "and", ast.Or: "or"}


@dataclass(frozen=True)
class Leaf:
    """Where one leaf operand is written: 1-based lines, 0-based UTF-8 byte
    columns, end exclusive, exactly as ast reports them. only is "truthy" or
    "falsy" for a leaf whose form allows that one outcome, else None."""

    line: int
    col: int
    end_line: int
    end_col: int
    only: str | None = None


@dataclass(frozen=True)
class Arm:
    """One arm of a choice: kind is "then" or "else", and body the Condition
    it holds, which is part of the choice's decision, or None for a plain
    arm."""

    kind: str
    body: object = None
    # Where the arm's code is, (line, col, end_line, end_col) as ast counts
    # them, for its text and so a flow's row can be placed in the arm
    # holding it: where a conditional expression's arm is written; an if
    # statement's arm's statements, first to last; None for an arm of no
    # code, eg a filter's.
    extent: tuple | None = field(default=None, compare=False)
    # How an if statement's arm leaves the function, as leaving.of gives
    # it, "return" or "raise"; None for an arm that does not leave it.
    leaving: str | None = None

    def leaves(self):
        """The leaves of the condition the arm holds; none for a plain arm."""
        return self.body.leaves() if self.body else []


@dataclass(frozen=True)
class Condition:
    """One decision's condition: its operator as written and its operands. A
    ternary's operands are its predicate, then its then and else Arms."""

    operator: str
    operands: tuple
    # Where the whole of the condition is written, (line, col, end_line,
    # end_col) as ast counts them, so a flow can tell which rows run
    # inside it.
    extent: tuple | None = field(default=None, compare=False)
    # Where each case's body of a match is written, first statement to
    # last, as extent counts them, case by case, so a flow can place a
    # row in the case holding it; none for any other decision.
    cases: tuple = field(default=(), compare=False)
    # The first and last lines of the condition's own code, the lines a
    # page marks for it: an if's to its test's end, a match's to its last
    # case's pattern or guard, so neither's body; any other's the whole of
    # it, its last operand's too, leaf or not.
    lines: tuple = field(kw_only=True)

    def leaves(self):
        """Every Leaf, nested ones and arms' included, left to right; a
        leaf's index here is the index it is recorded under."""
        return [
            leaf
            for operand in self.operands
            for leaf in (
                operand.leaves()
                if isinstance(operand, (Condition, Arm))
                else [operand]
            )
        ]


# The nodes a choice's arm may hold as part of the choice's own decision. A
# conditional expression in an arm is a decision of its own, so each row of a
# flow is one choice, nested in the arm it runs in.
FOLDABLE = (ast.BoolOp,)

# The statements nothing inside is measured in: an assert states what its
# author holds can never be false, so no test can take its false paths.
UNMEASURED = (ast.Assert,)


def measured(tree):
    """Every node of tree, as ast.walk gives them, but those inside an
    UNMEASURED statement, and the statement itself."""
    waiting = [tree]
    while waiting:
        node = waiting.pop(0)
        if not isinstance(node, UNMEASURED):
            yield node
            waiting += ast.iter_child_nodes(node)


class _DecisionFinder(ast.NodeVisitor):
    """Collects each decision, in source order, and its Condition."""

    def __init__(self, path, columns, keywords, builtins, operators, parents):
        """Starts with no decisions found, naming decisions after path, in
        the source's columns. keywords are where the source's if keywords
        are, as if_keywords gives them, and builtins the block calls' names
        the module leaves as builtins. operators are where its and, or and
        if keywords are, as operator_keywords gives them, and parents
        {node: the node holding it} of its parse."""
        self.path = path
        self.columns = columns
        self.keywords = keywords
        self.builtins = builtins
        self.operators = operators
        self.parents = parents
        # {decision: its Condition}, noted once its operands are found.
        self.decisions = {}
        # {decision: the node it is}, eg the BoolOp of an `and`; a
        # filter's is its test. Each is claimed before any decision found
        # inside it, so its order is source order.
        self.nodes = {}

    def _claim(self, decision, node):
        """Claims decision's place in source order, before any decision found
        inside it, noting node as the one it is."""
        self.nodes[decision] = node

    def visit_Call(self, node):
        """Notes a block call, eg any(o.late for o in orders), as a decision,
        named where the call starts: its items, the iterable of its
        generator's first for, then its answer, the generator's element.
        The decisions inside the generator follow it. Any other call is no
        decision, though the decisions inside it are."""
        generator = block_generator(node, self.builtins)
        if generator is None:
            self.generic_visit(node)
            return
        decision = self.columns.name(self.path, node.lineno, node.col_offset)
        self._claim(decision, node)
        self.visit(generator)
        operands = (_leaf(generator.generators[0].iter), _leaf(generator.elt))
        self.decisions[decision] = Condition(
            node.func.id, operands, span(node), lines=_lines(node)
        )

    def visit_Match(self, node):
        """Notes a match statement as a decision, named at its keyword: its
        cases, in order, each its pattern's leaf, true when it matches, and,
        when guarded, a `case` of that leaf and its guard. The decisions inside
        its subject and its cases' bodies follow it."""
        decision = self.columns.name(self.path, node.lineno, node.col_offset)
        self._claim(decision, node)
        self.visit(node.subject)
        clauses = []
        for case in node.cases:
            pattern = _pattern_leaf(case.pattern)
            if case.guard is None:
                clauses.append(pattern)
            else:
                guard = case.guard
                extent = (
                    pattern.line,
                    pattern.col,
                    guard.end_lineno,
                    guard.end_col_offset,
                )
                clauses.append(
                    Condition(
                        "case",
                        (pattern, self._leaf(guard)),
                        extent,
                        lines=(pattern.line, guard.end_lineno),
                    )
                )
        bodies = tuple(_statements_extent(case.body) for case in node.cases)
        last = node.cases[-1]
        self.decisions[decision] = Condition(
            "match",
            tuple(clauses),
            span(node),
            bodies,
            lines=(node.lineno, (last.guard or last.pattern).end_lineno),
        )
        for case in node.cases:
            for statement in case.body:
                self.visit(statement)

    def visit_comprehension(self, node):
        """Notes each filter of a comprehension's for as a decision, named at
        its if keyword, ast giving no place for it: its test, then its then
        arm, which keeps the item, and its else arm, which drops it."""
        self.visit(node.target)
        self.visit(node.iter)
        for test in node.ifs:
            if static_truth(test) is not None:
                continue
            line, col = keyword_before(self.keywords, test)
            decision = self.columns.name(self.path, line, col)
            self._claim(decision, test)
            predicate = self._leaf(test)
            extent = (line, col, test.end_lineno, test.end_col_offset)
            operands = (predicate, Arm("then"), Arm("else"))
            self.decisions[decision] = Condition(
                "filter", operands, extent, lines=(line, test.end_lineno)
            )

    def visit_BoolOp(self, node):
        """Notes node as a decision, named where decision_at says. It claims its
        place first, so a decision found inside one of its leaves follows it.
        One whose truth static_truth knows is none, nor is anything in it,
        as Python compiles none of it."""
        if static_truth(node) is not None:
            return
        self._decision(node)

    def visit_IfExp(self, node):
        """Notes node as a decision, as visit_BoolOp does. One whose test's
        truth static_truth knows is none: only the arm that truth picks is
        visited, as Python compiles only that one."""
        arm = picked_arm(node)
        if arm is None:
            self._decision(node)
        else:
            self.visit(arm)

    def _decision(self, node):
        """Notes node as a decision, named where decision_at says: an and,
        an or or a conditional expression. Its place is claimed first, so a
        decision found inside one of its leaves follows it."""
        line, col = decision_at(self.operators, node)
        decision = self.columns.name(self.path, line, col)
        self._claim(decision, node)
        self.decisions[decision] = self._condition(node, self._decides(node))

    def _decides(self, node):
        """True when a branch forks on node's truth: when it is the test of an
        if, a while or a conditional expression, a filter, a guard, or the
        element of a block call, eg any(...). It decides too when its value
        becomes one of those through any and/or, conditional expression's
        arm, walrus or not holding it. It is False when its value is only
        used, eg x = a or b, so the truth of its last leaf decides nothing."""
        while True:
            parent = self.parents.get(node)
            if tested_by(node, parent):
                return True
            match parent:
                case (
                    ast.BoolOp()
                    | ast.NamedExpr()
                    | ast.UnaryOp(op=ast.Not())
                    | ast.IfExp()
                ):
                    node = parent
                case ast.GeneratorExp():
                    # Its element is the only expression it holds.
                    return (
                        block_generator(self.parents.get(parent), self.builtins)
                        is parent
                    )
                case _:
                    return False

    def visit(self, node):
        """Visits node, as its kind's visit_ method does, but notes nothing
        in an UNMEASURED statement."""
        if not isinstance(node, UNMEASURED):
            super().visit(node)

    def visit_If(self, node):
        """Notes an if or elif statement as a decision, named at its
        keyword: its predicate, then its then arm, then its else arm when it
        has one (an elif being the else arm of the if before it). Its arms
        are plain, as they are statements; the decisions inside them follow
        it. One whose test's truth static_truth knows is none: only the arm
        that truth picks is visited, as Python compiles only that one."""
        arm = picked_arm(node)
        if arm is not None:
            for statement in arm:
                self.visit(statement)
            return
        decision = self.columns.name(self.path, node.lineno, node.col_offset)
        self._claim(decision, node)
        predicate = self._leaf(node.test)
        then = _statement_arm("then", node.body)
        arms = (
            (then, _statement_arm("else", node.orelse))
            if node.orelse
            else (then,)
        )
        self.decisions[decision] = Condition(
            "if",
            (predicate, *arms),
            span(node),
            lines=(node.lineno, node.test.end_lineno),
        )
        for statement in node.body + node.orelse:
            self.visit(statement)

    def _condition(self, node, decides):
        """node as a Condition, decides saying whether a branch forks on
        its truth, as _decides gives it. An `and`/`or`: ast already flattens
        a chain of one operator, so each operand is either the other
        operator, nested, or a leaf. But when its truth decides nothing, its
        last operand is no leaf, only evaluated or not, so it is left out,
        once any decision inside it is noted. A conditional expression: its
        predicate, then its then and else arms."""
        if isinstance(node, ast.IfExp):
            return Condition(
                operator="ternary",
                operands=(
                    self._leaf(node.test),
                    self._arm("then", node.body, decides),
                    self._arm("else", node.orelse, decides),
                ),
                extent=span(node),
                lines=_lines(node),
            )
        *tested, last = node.values
        operands = [self._operand(value, True) for value in tested]
        if decides or isinstance(last, ast.BoolOp):
            operands.append(self._operand(last, decides))
        else:
            self.visit(last)
        return Condition(
            operator=OPERATORS[type(node.op)],
            operands=tuple(operands),
            extent=span(node),
            lines=_lines(node),
        )

    def _arm(self, kind, node, decides):
        """An Arm holding node's condition when node is one that a choice
        folds into its decision, else a plain Arm, once any decision inside
        node is noted. decides says whether a branch forks on the choice's
        truth."""
        if isinstance(node, FOLDABLE):
            return Arm(kind, self._condition(node, decides), extent=span(node))
        self.visit(node)
        return Arm(kind, None, extent=span(node))

    def _operand(self, node, decides):
        """node as a nested Condition when it is an `and`/`or`, decides
        saying whether a branch forks on its truth, else a Leaf, once any
        decision inside the leaf is noted too."""
        if isinstance(node, ast.BoolOp):
            return self._condition(node, decides)
        return self._leaf(node)

    def _leaf(self, node):
        """node as one Leaf, once any decision in it is noted, node itself
        included: a choice's predicate, so an `and`/`or` that is the whole of
        it is a decision of its own, each row of a flow one decision."""
        self.visit(node)
        return Leaf(
            node.lineno,
            node.col_offset,
            node.end_lineno,
            node.end_col_offset,
            _only(node),
        )


# The builtins whose call of a generator is a decision: each stops early, at
# the first item whose answer decides it.
BLOCK_CALLS = ("any", "all")


def _lines(node):
    """A Condition's lines for node: its first and last. node is an
    expression whose own code is the whole of it."""
    return (node.lineno, node.end_lineno)


def _statements_extent(statements):
    """Where statements are written, from the first's start to the last's
    end, as span counts them."""
    first, last = statements[0], statements[-1]
    return (
        first.lineno,
        first.col_offset,
        last.end_lineno,
        last.end_col_offset,
    )


def _statement_arm(kind, statements):
    """The plain Arm of an if statement whose code is statements. It
    holds how they leave the function, as leaving.of decides it."""
    return Arm(
        kind,
        extent=_statements_extent(statements),
        leaving=leaving.of(statements),
    )


def block_generator(node, builtins):
    """The generator of node when node is a call of one of builtins whose
    one argument is a generator, eg any(o.late for o in orders); else None,
    as for any(flags), whose items have no answer to note."""
    match node:
        case ast.Call(
            func=ast.Name(id=name),
            args=[ast.GeneratorExp() as generator],
            keywords=[],
        ) if name in builtins:
            return generator
        case _:
            return None


def builtin_blocks(tree):
    """The names of BLOCK_CALLS that tree's module never binds itself, so
    each still names the builtin wherever it is called. A star import may
    bind any name, so it leaves none."""
    bound = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            bound.add(node.id)
        elif isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            bound.add(node.name)
        elif isinstance(node, ast.arg):
            bound.add(node.arg)
        elif isinstance(node, ast.alias):
            bound.update(
                BLOCK_CALLS if node.name == "*" else [_alias_name(node)]
            )
        elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)):
            bound.add(node.name)
        elif isinstance(node, ast.MatchMapping):
            bound.add(node.rest)
    return tuple(name for name in BLOCK_CALLS if name not in bound)


def _alias_name(alias):
    """The name an import binds: its as name, else the first part of the
    module or name imported."""
    return alias.asname if alias.asname else alias.name.split(".")[0]


def _leaf(node):
    """A Leaf where node is written."""
    return Leaf(
        node.lineno, node.col_offset, node.end_lineno, node.end_col_offset
    )


def irrefutable(pattern):
    """True for a case's pattern that matches any subject, as Python itself
    decides it. Such a pattern is _ or a bare capture name, an as-pattern
    of an irrefutable pattern, eg _ as size, or an or-pattern with an
    irrefutable alternative, eg 2 | _."""
    match pattern:
        case ast.MatchAs(pattern=None):
            return True
        case ast.MatchAs(pattern=inner):
            return irrefutable(inner)
        case ast.MatchOr(patterns=alternatives):
            return any(map(irrefutable, alternatives))
        case _:
            return False


def tested_by(node, parent):
    """True when parent itself tests node's truth: node is the test of
    parent, an if, a while or a conditional expression, one of its filters,
    a comprehension's, or its guard, a case's."""
    match parent:
        case ast.If() | ast.While() | ast.IfExp():
            return node is parent.test
        case ast.comprehension():
            return node in parent.ifs
        case ast.match_case():
            return node is parent.guard
        case _:
            return False


def wrapped(node, parent):
    """True for node, a leaf held by parent, whose outcome a call around it
    counts, as no branch tells it. Such a leaf is the last operand of an
    and/or that is no and/or itself, which no branch tests when the
    and/or's value is used, eg x = a or b. So is a leaf whose form fixes
    its outcome, eg 0, which Python compiles to no test. So is a
    conditional expression, whose literal arm Python compiles to no test,
    eg if a if b else True. The one place this is decided, for the rewrite
    that wraps it and for code_map, which counts no branch for it."""
    last = (
        isinstance(parent, ast.BoolOp)
        and parent.values[-1] is node
        and not isinstance(node, ast.BoolOp)
    )
    return last or _only(node) is not None or isinstance(node, ast.IfExp)


def static_truth(node):
    """The truth of node, an expression, that Python knows without
    running anything, so compiles no branch for it; None when it must run
    it. It knows a constant's, a not's of one it knows, and an and's or an
    or's whose operands it knows up to the one deciding it, eg True or x.
    It knows no other, eg (1,), -1 or (k := 1). A test whose truth it
    knows is no decision. The one place this is decided."""
    if isinstance(node, ast.Constant):
        return bool(node.value)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        inner = static_truth(node.operand)
        return None if inner is None else not inner
    if isinstance(node, ast.BoolOp):
        return _static_operands(node)
    return None


def picked_arm(choice):
    """The arm of choice, an if statement or a conditional expression,
    that Python compiles alone, as static_truth knows its test's truth:
    its body for a true test, its else for a false one. It is None for a
    test that Python must run, as it then compiles both."""
    truth = static_truth(choice.test)
    if truth is None:
        return None
    return choice.body if truth else choice.orelse


def _static_operands(node):
    """The truth of node, an and or an or, from its operands, as
    static_truth gives it. It is the truth of the first operand deciding
    it, an or's first truthy one or an and's first falsy one, else the
    last's; None once an operand's truth is not known."""
    stops = isinstance(node.op, ast.Or)
    for value in node.values:
        truth = static_truth(value)
        if truth is None or truth == stops:
            return truth
    return truth


def left_open(match):
    """True for a match statement that can be left with no case taken while
    its evaluation is still open. That is one whose last case's pattern can
    fail, as a failed pattern gives no outcome that ends it, while a
    guard's false outcome does. Only such a match needs its evaluation
    ended where it is left. The one place this is decided, for code_map's
    marks and the rewrite's records alike."""
    return not irrefutable(match.cases[-1].pattern)


def _pattern_leaf(pattern):
    """The Leaf of a case's pattern, only truthy for an irrefutable one."""
    return Leaf(
        pattern.lineno,
        pattern.col_offset,
        pattern.end_lineno,
        pattern.end_col_offset,
        "truthy" if irrefutable(pattern) else None,
    )


def _only(node):
    """The one outcome node's form allows, eg "falsy" for `''` and "truthy"
    for `[None]`; None for a form that can have either. Only forms whose
    truth Python itself fixes count: a call or a name may be either."""
    truth = static_truth(node)
    if truth is not None:
        return "truthy" if truth else "falsy"
    elif isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return _display(
            node.elts, [not isinstance(e, ast.Starred) for e in node.elts]
        )
    elif isinstance(node, ast.Dict):
        return _display(node.keys, [key is not None for key in node.keys])
    elif isinstance(node, ast.Lambda):
        return "truthy"
    elif isinstance(node, ast.JoinedStr):
        # An f-string's literal text is never empty, so any part of it makes
        # the string truthy.
        literal = any(isinstance(value, ast.Constant) for value in node.values)
        return "truthy" if literal else None
    else:
        return None


def _display(items, plain):
    """The outcome of a list, tuple, set or dict display of items, where
    plain says which items are not *x or **x unpackings: falsy when empty,
    truthy when one plain item guarantees it is not, else None."""
    if not items:
        return "falsy"
    return "truthy" if any(plain) else None


def decisions(source, path):
    """{decision: Condition} for each decision in source, each decision named
    "path:line:col" of where decision_at places it, its col in characters."""
    return found(source, path, Columns(source))[1]


def found(source, path, columns):
    """(tree, decisions, nodes, disabled) of source, columns its Columns,
    which name each decision's column: its parse; {decision:
    Condition}, as decisions gives it; {decision: the node of tree it is}.
    A filter's node is its test, so what Python compiled from a node can be
    traced to its decision. disabled is the line numbers not analysed, as
    disabled_lines gives them, on which neither holds a decision.
    ValueError naming a statement that starts on such a line and ends on
    an analysed one."""
    tree = ast.parse(source)
    operators = operator_keywords(source)
    finder = _DecisionFinder(
        path,
        columns,
        if_keywords(source),
        builtin_blocks(tree),
        operators,
        parents(tree),
    )
    finder.visit(tree)
    disabled = disabled_lines(source, path)
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.stmt)
            and node.lineno in disabled
            and node.end_lineno not in disabled
        ):
            raise ValueError(
                f"{path}:{node.lineno} the statement starting here"
                f" ends after its {ENABLE}"
            )
    kept = [
        name for name in finder.nodes if naming.line_of(name) not in disabled
    ]
    return (
        tree,
        {name: finder.decisions[name] for name in kept},
        {name: finder.nodes[name] for name in kept},
        disabled,
    )


def roles(decisions, nodes):
    """({test: filter}, {node: decision}) of the decisions and nodes that
    found gives: each decision known by its node. A filter's node is its
    test, which may be the node of a decision too, eg its and, so filters
    are kept apart from the other decisions."""
    filters = {
        node: name
        for name, node in nodes.items()
        if decisions[name].operator == "filter"
    }
    others = {
        node: name
        for name, node in nodes.items()
        if decisions[name].operator != "filter"
    }
    return filters, others


# The comments around lines that are not analysed: no decision there counts.
DISABLE, ENABLE = "# path: disable", "# path: enable"
# The start of the line straight after a DISABLE, saying why.
REASON = "# reason:"


def disabled_lines(source, path):
    """The line numbers of source, at path, between a DISABLE comment's
    line and the next ENABLE comment's line, which are not analysed;
    ValueError naming a DISABLE with no REASON line straight after it, or
    with no ENABLE after it. A marker is a comment that is the whole of its
    line: the same text inside a string is no marker."""
    lines = source.splitlines()
    markers = _markers(lines, _comment_lines(source))
    disabled, opened = set(), None
    for number, _ in enumerate(lines, start=1):
        marker = markers.get(number)
        if marker in (DISABLE, ENABLE):
            opened = _opened_by(marker, lines, number, path)
        elif opened is not None:
            disabled.add(number)
    if opened is not None:
        raise ValueError(f"{path}:{opened} {DISABLE} has no {ENABLE} after it")
    return disabled


def _markers(lines, commented):
    """{line number: its text stripped} of each of lines, numbered from 1,
    whose number is in commented, a line holding a comment, so a marker
    can be the whole of it."""
    return {
        number: line.strip()
        for number, line in enumerate(lines, 1)
        if number in commented
    }


def _opened_by(marker, lines, number, path):
    """The line number of the DISABLE that marker leaves open, marker being
    a DISABLE or ENABLE comment on line number of lines, in the file at
    path. It is number for a DISABLE, None for an ENABLE. ValueError naming
    a DISABLE with no REASON line straight after it."""
    if marker == ENABLE:
        return None
    # lines[number] is the next line; the slice is empty after the last.
    if not "".join(lines[number : number + 1]).strip().startswith(REASON):
        raise ValueError(
            f"{path}:{number} {DISABLE} needs a {REASON} line straight after it"
        )
    return number


@functools.lru_cache(maxsize=64)
def tokens(source):
    """The tokens of source, a tuple, as the tokenizer gives them: found
    once for each source, however many readers ask, the few most recent
    kept."""
    return tuple(tokenize.generate_tokens(io.StringIO(source).readline))


def _comment_lines(source):
    """The line numbers of source holding a comment, as the tokenizer finds
    them. So text inside a string, eg a docstring, holds none."""
    return {
        token.start[0]
        for token in tokens(source)
        if token.type == tokenize.COMMENT
    }


def if_keywords(source):
    """[(line, col), ...] of every if keyword in source, in order, columns
    counted in UTF-8 bytes, as ast counts them."""
    return _keywords(source, ("if",))


def operator_keywords(source):
    """[(line, col), ...] of every and, or and if keyword in source, in
    order, columns counted as if_keywords counts them: where decision_at names
    the operators' decisions."""
    return _keywords(source, ("and", "or", "if"))


def _keywords(source, words):
    """[(line, col), ...] of every keyword of words in source, in order,
    columns counted in UTF-8 bytes, as ast counts them."""
    lines = source.splitlines()
    return [
        (line, len(lines[line - 1][:col].encode()))
        for kind, text, (line, col), _, _ in tokens(source)
        if kind == tokenize.NAME and text in words
    ]


# The comprehensions Python runs in the frame of the code holding them.
INLINED = (ast.ListComp, ast.SetComp, ast.DictComp)


def loop_places(source, tree):
    """{loop node: (line, col) of its for keyword} of every loop in tree,
    source's parse, run in the frame of the code holding it. Those are each
    for statement, and each generator of a list, set or dict comprehension
    that assigns no item, as assigns tells. There is none of a generator
    expression, which runs in a frame of its own, and none that is not
    measured."""
    fors = _keywords(source, ("for",))
    places = {}
    for node in measured(tree):
        if isinstance(node, ast.For):
            places[node] = (node.lineno, node.col_offset)
        if isinstance(node, INLINED):
            places.update(
                {
                    generator: keyword_before(fors, generator.target)
                    for generator in node.generators
                    if not assigns(node, generator)
                }
            )
    return places


def assigns(comprehension, generator):
    """Whether Python compiles generator, one of comprehension's, to an
    assignment of one item rather than to a loop. It does so for a for
    after the first, not async, over a list or a tuple of one item that is
    not starred, eg the second for of [y for x in a for y in (x,)]."""
    items = generator.iter
    return (
        generator is not comprehension.generators[0]
        and not generator.is_async
        and isinstance(items, (ast.List, ast.Tuple))
        and len(items.elts) == 1
        and not isinstance(items.elts[0], ast.Starred)
    )


def decision_at(operators, node):
    """The (line, col) that names node's decision, an and, an or or a
    conditional expression, operators being where operator_keywords finds
    them. An and or an or is named at its first keyword, after its first
    operand; a conditional expression at its if, after its then value. So
    no two decisions share a name, eg any(...) or b, whose any starts where
    the or does. Example: a or b at line 2, col 4 gives (2, 6)."""
    first = node.values[0] if isinstance(node, ast.BoolOp) else node.body
    return operators[
        bisect.bisect_left(operators, (first.end_lineno, first.end_col_offset))
    ]


def keyword_before(keywords, test):
    """The (line, col) of the last of keywords before where test starts: a
    filter's if, as only space, comments and brackets come between."""
    return keywords[
        bisect.bisect_left(keywords, (test.lineno, test.col_offset)) - 1
    ]
