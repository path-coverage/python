"""Finds, without running it, the statements of each function in source, one
row each in its flow, and the decisions outside every function, each a row of a
top flow."""

import ast
from dataclasses import dataclass

from . import decision_paths, leaving, naming
from . import totals as path_totals
from .scopes import SCOPES, code_key
from .manifest import (
    INLINED,
    UNMEASURED,
    Arm,
    assigns,
    loop_places,
    if_keywords,
    keyword_before,
    operator_keywords,
    decision_at,
    roles,
)


@dataclass(frozen=True)
class Statement:
    """One row of a function's flow, a top-level statement or a decision at its
    top. It holds where it starts, its column in UTF-8 bytes, as ast counts
    it, and in characters, as the reports give it. It holds its top, what it
    is as written, eg = for a write, and how many paths it has. It holds the
    name of its decision, None when it is no decision, and its own name, by
    where it is, eg "k.py:2:4"."""

    line: int
    column: int
    char_column: int
    top: str
    paths: int
    decision: str | None
    name: str


# The nodes a statement's decisions are never looked for in: a function's body
# runs only when it is called, its decisions rows of its own flow, and a
# lambda's and a comprehension's parts give rows of their own, after the
# statement holding them.
UNSEEN = (
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.Lambda,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)


def of(file):
    """{def decision: [Statement, ...]} for each function in file, a
    source_file.File, in source order. Example: def f(): x = 1; return x
    gives = and return rows."""
    return {decision: rows for decision, (_, rows) in collected(file).items()}


def names(file):
    """{def decision: its name} for each function in file, eg {"k.py:4:4":
    "ship"}, each its flow's title."""
    return {
        decision: node.name for decision, (node, _) in collected(file).items()
    }


def lasts(file):
    """{def decision: its last line} for each function in file, eg
    {"k.py:4:4": 6}, where its flow ends."""
    return {
        decision: node.end_lineno
        for decision, (node, _) in collected(file).items()
    }


def loops(file):
    """{def decision: the names of its loops} for each function in file,
    in source order. Each is a for statement or a generator of a list, set
    or dict comprehension that its own calls run, named by its for keyword.
    There are none inside a nested def, class, lambda or generator
    expression, whose code runs in a frame of its own. Example:
    {"k.py:1:0": ["k.py:3:4"]}."""
    found = {}
    for decision, (node, _) in collected(file).items():
        places = loop_places(file.text, node)
        found[decision] = [
            file.columns.name(file.path, *places[loop])
            for loop in _own_loops(node)
        ]
    return found


def _own_loops(function):
    """The loops in function's body, as loop_places finds them, in source
    order, but those in a scope of their own inside it, or not measured."""
    found = []
    waiting = list(reversed(function.body))
    while waiting:
        node = waiting.pop()
        if isinstance(node, (*SCOPES, *UNMEASURED)):
            continue
        if isinstance(node, ast.For):
            found.append(node)
        if isinstance(node, INLINED):
            found += [
                generator
                for generator in node.generators
                if not assigns(node, generator)
            ]
        waiting += reversed(list(ast.iter_child_nodes(node)))
    return found


def reaches(file):
    """The names of where runs are counted, in every function in file, in
    source order. First comes each function's entry, by its def's decision,
    so its calls are counted. Then comes each of its rows that is no
    decision, named where its statement starts, eg ["k.py:2:0", "k.py:3:4"]."""
    return [
        name
        for decision, rows in of(file).items()
        for name in [
            decision,
            *(row.name for row in rows if row.decision is None),
        ]
    ]


def counted(file):
    """The names of the statements that reaches does not name, in source
    order, function by function, eg ["k.py:3:4"]: those of every function
    in file that collected lists whose runs are counted with no step of a
    way. With reaches, they tell the tests that run any line of a
    function."""
    reached = set(reaches(file))
    return [
        name
        for function, _ in collected(file).values()
        for each in _own_statements(function)
        if (name := file.columns.name(file.path, each.lineno, each.col_offset))
        not in reached
    ]


def _own_statements(function):
    """The statements of function's body that its own frame runs, in source
    order. Those in its arms, loops, withs, trys and matches are among them,
    but none in the body of a def or class inside it, which runs in a frame
    of its own."""
    found = []
    waiting = list(body_of(function))
    while waiting:
        statement = waiting.pop()
        found.append(statement)
        if isinstance(statement, SCOPES):
            continue
        for child in ast.iter_child_nodes(statement):
            if isinstance(child, ast.stmt):
                waiting.append(child)
            if isinstance(child, (ast.excepthandler, ast.match_case)):
                waiting += child.body
    return sorted(found, key=lambda each: (each.lineno, each.col_offset))


def top_rows(file):
    """A Statement row for each decision in file on no function's flow,
    outside every function, for the flow of its own lines, in the order
    written: its operator, an elif's elif, and its paths. Example: RATE = 2
    if FAST else 1 gives a ternary row at 1:7."""
    found = file.decisions
    in_flows = {row.decision for rows in of(file).values() for row in rows}
    lines = file.text.splitlines()
    rows = [
        _top_row(lines, name, found[name])
        for name in found
        if name not in in_flows
    ]
    return sorted(rows, key=lambda row: (row.line, row.column))


def _top_row(lines, name, condition):
    """The Statement row of the decision named name, its Condition condition,
    outside every function of the source of lines."""
    _, line, char_column = naming.parts(name)
    column = len(lines[line - 1][:char_column].encode())
    top = _top_of_decision(lines, line, column, condition)
    paths = len(decision_paths.possible(condition))
    return Statement(line, column, char_column, top, paths, name, name)


def top_level(file, paths):
    """[taken, possible] of the paths of the decisions in file on no
    function's flow, as top_rows gives them; paths as result.paths gives
    them. Example: RATE = 2 if FAST else 1, with its then taken, gives
    [1, 2]."""
    names = [row.decision for row in top_rows(file)]
    return path_totals.alone({name: paths[name] for name in names})


def totals(file, paths, reached):
    """{def decision: [taken, size]} of each function's flow in file, its
    rows' taken as taken gives them from paths and reached; a row not known
    counts as not taken, never more than it ran. Example: {"k.py:1:0": [2,
    4]}, 2 of ship's 4 paths taken."""
    return {
        decision: [
            sum(count or 0 for count in taken(rows, paths, reached)),
            size(rows),
        ]
        for decision, rows in of(file).items()
    }


def flows(files, paths, reached):
    """{def decision: [taken, size]} of every function's flow in files,
    {path relative to root: source_file.File}, as totals gives them. Each
    file that measures its module's code adds its top level's, as
    top_level gives it, named for line 0, which no function is on.
    Example: {"k.py:1:0": [2, 4], "k.py:0:0": [1, 2]}."""
    found = {}
    for path, file in files.items():
        found.update(totals(file, paths, reached))
        if file.measures(code_key(file.tree)):
            found[f"{path}:0:0"] = top_level(file, paths)
    return found


def label(statement):
    """statement's line:column as its flow shows it, the column in
    characters, two digits, so a flow's columns line up. Example: "3:04"."""
    return f"{statement.line}:{statement.char_column:02d}"


def size(rows):
    """The paths a function's tests are to take: its rows' paths added up,
    each row's taken on its own. Example: rows of 1, 2 and 2 paths give 5."""
    return sum(row.paths for row in rows)


def complexity(rows):
    """The paths through a function as a whole: its rows' paths multiplied,
    each path of one row going on to each of the next. Example: rows of 1,
    2 and 2 paths give 4."""
    product = 1
    for row in rows:
        product *= row.paths
    return product


def taken(rows, paths, reached=None):
    """How many paths of each row were taken. For a decision's row it is its
    paths with a count, paths being as result.paths gives them. For any
    other row it is 1, its one path, when reached has a count for it, 0 when
    not, and None, not known, without reached. Example: an if row with only
    its then taken gives 1."""
    return [
        _taken_decision(row, paths)
        if row.decision
        else None
        if reached is None
        else int(row.name in reached)
        for row in rows
    ]


def _taken_decision(row, paths):
    """How many of a decision row's paths some test took, in paths."""
    return sum(1 for each in paths[row.decision] if each["tests"].total > 0)


def collected(file):
    """{def decision: (def node, rows)} for each function in file whose own
    code file measures, in source order, its rows found in the very tree
    the manifest found its decisions in, so each decision is known by its
    node."""
    finder = _Rows(file)
    return {
        file.columns.name(file.path, node.lineno, node.col_offset): (
            node,
            finder.rows(node),
        )
        for node in _defs(file.tree)
        if file.measures(code_key(node))
    }


def _defs(tree):
    """The def and async def nodes in tree, in source order, a nested one
    after the def holding it and before the next."""
    found = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    return sorted(found, key=lambda node: (node.lineno, node.col_offset))


def body_of(node):
    """The statements of node's body, a function's or a class's, that might
    give a row. A first statement that is a constant alone, eg its docstring
    or ..., is left out, as it runs no code."""
    body = node.body
    return body[1:] if runs_no_code(body[0]) else body


def runs_no_code(statement):
    """True for a statement that is a constant alone, eg a docstring or
    ...: the one place this is decided, for the rows."""
    return isinstance(statement, ast.Expr) and isinstance(
        statement.value, ast.Constant
    )


def _top_of_decision(lines, line, column, condition):
    """The top of the decision named at line and column, a UTF-8 byte column,
    in lines, its Condition condition. It is its operator, but for an if
    statement its keyword, if or elif, then /else when it has an else arm
    that is no elif, eg if/else."""
    if condition.operator != "if":
        return condition.operator
    own = (
        "elif" if _written_at(lines, line, column).startswith(b"elif") else "if"
    )
    if _has_else(lines, condition):
        return f"{own}/else"
    else:
        return own


def _has_else(lines, condition):
    """True when condition, an if statement's, written in lines, has an
    else arm that is no elif."""
    arms = {
        operand.kind: operand
        for operand in condition.operands
        if isinstance(operand, Arm)
    }
    if "else" not in arms:
        return False
    return not _written_at(lines, *arms["else"].extent[:2]).startswith(b"elif")


def _written_at(lines, line, column):
    """The bytes of line of lines from column, a UTF-8 byte column, on."""
    return lines[line - 1].encode()[column:]


@dataclass(frozen=True)
class _Filter:
    """A comprehension's filter as a node of its own: where its if keyword
    is, which names its decision, and its test."""

    lineno: int
    col_offset: int
    test: ast.expr


class _Rows:
    """Finds the rows of a function's statements."""

    def __init__(self, file):
        """Finds rows in file's tree, a source_file.File's, named after its
        path, each decision known by its node there."""
        self.path = file.path
        self.columns = file.columns
        self.found = file.decisions
        self.filters, self.named = roles(file.decisions, file.nodes)
        self.keywords = if_keywords(file.text)
        self.operators = operator_keywords(file.text)
        self.lines = file.text.splitlines()

    def rows(self, function):
        """The Statement rows of function's body that shape a path, flat, in
        the order written. There is one for each decision, and one for each
        statement that leaves the function, as leaving decides it, as each
        cuts a path short. There is no row for any other statement, whose
        one path tells the reader nothing."""
        nodes = self._rows_in(body_of(function))
        return [
            self._row(node)
            for node in nodes
            if self._decision_of(node) or leaving.word(node)
        ]

    def _rows_in(self, statements):
        """The nodes statements' rows are for, flat, in the order written:
        each statement's tops, each followed by the decisions of their own
        inside it, then the rows of its arms' statements; then the rows of
        the statement's bodies. Example: if a: x = 1 gives the if, then the
        write."""
        nodes = []
        for statement in statements:
            for top in self._decisions_in(statement) or [statement]:
                named = sorted([top, *self._inner_decisions(top)], key=self._at)
                nodes += [*named, *self._rows_in(_arms_of(top))]
            nodes += self._body_rows(statement)
        return nodes

    def _decisions_in(self, node):
        """[node] when it is a decision, else the outermost decisions in its
        heads, in order; none in a node UNSEEN holds. Example:
        x = (1 if a else 2) + (3 if b else 4) gives both ternaries."""
        if self._decision_of(node):
            return [node]
        elif isinstance(node, UNSEEN):
            return []
        else:
            return [
                decision
                for head in self._heads(node)
                for decision in self._decisions_in(head)
            ]

    def _inner_decisions(self, decision):
        """The decisions inside decision that are decisions of their own, in
        the order written: in its heads, not its arms nor its bodies, which
        have rows of their own, each its own node, found once. None for a
        top that is no decision. Example: valid(a if x else b) and ok gives
        the ternary."""
        if not self._decision_of(decision):
            return []
        return [
            node
            for head in self._heads(decision)
            for node in self._decisions_within(head)
        ]

    def _decisions_within(self, node):
        """node when it is a decision, then each decision within its heads, in
        order; none in a node UNSEEN holds."""
        if isinstance(node, UNSEEN):
            return []
        own = [node] if self._decision_of(node) else []
        return own + [
            decision
            for head in self._heads(node)
            for decision in self._decisions_within(head)
        ]

    def _body_rows(self, node):
        """The rows of the bodies in node, each as _bodies_in gives it: a
        list of statements' rows, or the decision rows of a lambda's or a
        comprehension's parts."""
        rows = []
        for statements, parts in self._bodies_in(node):
            rows += (
                self._rows_in(statements)
                if parts is None
                else self._part_rows(parts)
            )
        return rows

    def _bodies_in(self, node):
        """(statements, None) for each body of statements in node, run 0 or
        more times or on a raise: a loop's, a with's, a class's, and a
        try's parts. node's own body comes last, as _statements_of gives
        it, and is empty when node has none. (None, node) for each lambda
        and comprehension. There are none in a function, whose rows are its
        own flow's, nor in an arm, whose rows follow its decision's."""
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return []
        if isinstance(node, UNSEEN):
            return [(None, node)]
        inner = [
            body for head in self._heads(node) for body in self._bodies_in(head)
        ]
        return [*inner, (_statements_of(node), None)]

    def _part_rows(self, node):
        """The nodes of the rows of node's parts, a lambda's or a
        comprehension's: each decision in them, then those of the lambdas and
        comprehensions inside them."""
        heads = self._heads(node)
        decisions_in = [
            decision
            for head in heads
            for decision in self._decisions_within(head)
        ]
        return decisions_in + [
            row for head in heads for row in self._body_rows(head)
        ]

    def _heads(self, node):
        """node's children outside its arms and its bodies of statements.
        They are an if's and a while's test, a match's subject and guards, a
        for's target and items, a with's items, none of a try, a class's
        decorators and bases, a comprehension's target, items and filters.
        Any other node gives all of them."""
        if isinstance(node, (ast.If, ast.While)):
            return [node.test]
        elif isinstance(node, ast.Match):
            return [
                node.subject,
                *(case.guard for case in node.cases if case.guard),
            ]
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            return [node.target, node.iter]
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            return list(node.items)
        elif isinstance(node, (ast.Try, ast.TryStar)):
            return []
        elif isinstance(node, ast.ClassDef):
            return [*node.decorator_list, *node.bases, *node.keywords]
        elif isinstance(node, ast.comprehension):
            return [
                node.target,
                node.iter,
                *(self._filter(test) for test in node.ifs),
            ]
        elif isinstance(node, _Filter):
            return [node.test]
        else:
            return list(ast.iter_child_nodes(node))

    def _filter(self, test):
        """The _Filter of a comprehension filter's test, at its if
        keyword."""
        line, column = keyword_before(self.keywords, test)
        return _Filter(line, column, test)

    def _decision_of(self, node):
        """The name of the decision that node is, eg "k.py:2:4" for an if
        statement there; it is known by its node, as the manifest found it.
        It is None when node is no decision."""
        if isinstance(node, _Filter):
            return self.filters.get(node.test)
        return self.named.get(node)

    def _name(self, node):
        """The name of where node is, as _at places it, eg "k.py:2:4"."""
        line, column = self._at(node)
        return self.columns.name(self.path, line, column)

    def _at(self, node):
        """(line, column) of node's row: where its decision is named, as
        decision_at says, an and or an or at its keyword, a conditional
        expression at its if; where any other node starts."""
        return (
            decision_at(self.operators, node)
            if isinstance(node, (ast.BoolOp, ast.IfExp))
            else (
                node.lineno,
                node.col_offset,
            )
        )

    def _row(self, node):
        """The Statement row of node, where it starts. A decision has as many
        paths as its Condition has, its top its operator, an elif's elif. A
        statement that leaves the function has 1, its top leaving's word for
        it, return or raise."""
        decision = self._decision_of(node)
        line, column = self._at(node)
        char_column = self.columns.char(line, column)
        if decision is None:
            return Statement(
                line,
                column,
                char_column,
                leaving.word(node),
                1,
                None,
                self._name(node),
            )
        condition = self.found[decision]
        top = _top_of_decision(self.lines, line, column, condition)
        paths = len(decision_paths.possible(condition))
        return Statement(
            line, column, char_column, top, paths, decision, decision
        )


def _arms_of(node):
    """The statements of node's arms, in order: an if's then's, then its
    else's, an elif being a statement of it; each of a match's cases' in
    turn; none for any other node."""
    if isinstance(node, ast.If):
        return node.body + node.orelse
    elif isinstance(node, ast.Match):
        return [statement for case in node.cases for statement in case.body]
    else:
        return []


def _statements_of(node):
    """The statements of node's bodies, in order: a loop's body, then its
    else's; a with's; a class's, its docstring left out; a try's body, each
    handler's, its else's and its finally's; none for any other node."""
    if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
        return node.body + node.orelse
    elif isinstance(node, (ast.With, ast.AsyncWith)):
        return node.body
    elif isinstance(node, ast.ClassDef):
        return body_of(node)
    elif isinstance(node, (ast.Try, ast.TryStar)):
        handled = [
            statement for handler in node.handlers for statement in handler.body
        ]
        return node.body + handled + node.orelse + node.finalbody
    else:
        return []
