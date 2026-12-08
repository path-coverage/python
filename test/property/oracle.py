"""The spy-trace oracle of the generated functions. traced calls a function
with spies: each spy leaf a callable that logs ("leaf", i) and gives its
value; mark a callable that logs ("statement", n, t) before statement n
runs. The trace is the path the call took, as the program itself behaved.

Oracle derives from a trace what path_coverage must report: for each
statement the trace says ran, with t as it was, it evaluates that
statement's own expressions afresh from the call's leaf values, a name
leaf's and a spy's from the inputs, a literal's from the source, short
circuiting as Python does, and notes each decision's path, the outcome of
each leaf it evaluated, None for each it skipped, as path_coverage.json
lists paths; and the runs of each statement path_coverage counts, from the
marks."""

import ast
import itertools
from collections import Counter

from path_coverage import method_statements
from path_coverage.source_file import File

# How many items a block call was given, as path_coverage.json lists them.
ITEMS = ("0 items", "1 item", "2+ items")

# The block calls, by name, and the answer each stops at.
STOPS = {"any": True, "all": False}

# The method evaluating a call, by the name called; any other is a spy's.
CALLS = {"len": "_len", "any": "_block", "all": "_block"}


def combinations(leaves):
    """Every combination of values of leaves parameters, each True or
    False."""
    return list(itertools.product([True, False], repeat=leaves))


def traced(run, spies, values):
    """[run's value, or "raised" for its module's Stop, the trace] of one
    call of run with values, its parameters' in order. A parameter in
    spies, a set of indexes, is passed as a spy giving its value, any other
    as its value; then the mark is passed."""
    trace = []
    args = [
        _spy(trace, index, value) if index in spies else value
        for index, value in enumerate(values)
    ]
    try:
        result = run(*args, _marker(trace))
    except run.__globals__["Stop"]:
        result = "raised"
    return [result, trace]


def _spy(trace, index, value):
    """A spy of parameter index: a callable logging its call on trace and
    giving value."""

    def spy():
        """Logs this call, then gives the value."""
        trace.append(("leaf", index))
        return value

    return spy


def _marker(trace):
    """The mark: a callable logging on trace that a statement is about to
    run, with t's value, None before t is set."""

    def mark(number, t=None):
        """Logs that statement number is about to run with t."""
        trace.append(("statement", number, t))

    return mark


class Oracle:
    """What path_coverage must report of the run function of source, the
    file path, over every call added. It holds counts, {decision: Counter
    of paths}, and reached, a Counter of each counted statement's runs."""

    def __init__(self, source, path):
        """Starts with no call added."""
        file = File.whole(path, source)
        tree, conditions, nodes, columns = (
            file.tree,
            file.decisions,
            file.nodes,
            file.columns,
        )
        reaches = {
            *method_statements.reaches(file),
            *method_statements.counted(file),
        }
        run = tree.body[1]
        self.entry = columns.name(path, run.lineno, run.col_offset)
        self.sizes = {
            name: len(condition.leaves())
            for name, condition in conditions.items()
        }
        roles = {
            "and": "expressions",
            "or": "expressions",
            "ternary": "expressions",
            "if": "ifs",
            "match": "matches",
            "filter": "filters",
            "any": "blocks",
            "all": "blocks",
        }
        for role in set(roles.values()):
            setattr(self, role, {})
        self.leaf_of = {}
        for name, condition in conditions.items():
            getattr(self, roles[condition.operator])[nodes[name]] = name
            patterns = (
                {pattern for pattern, _ in _case_leaves(nodes[name])}
                if condition.operator == "match"
                else ()
            )
            for index, leaf in enumerate(condition.leaves()):
                if index not in patterns and condition.operator not in STOPS:
                    self.leaf_of.setdefault(
                        (leaf.line, leaf.col, leaf.end_line, leaf.end_col), []
                    ).append((name, index))
        marks = {
            body[at].value.args[0].value: (body[at], body[at + 1])
            for body in _bodies(run)
            for at in range(len(body) - 1)
            if _is_mark(body[at])
        }
        self.marked = {
            number: statement for number, (_, statement) in marks.items()
        }
        self.names = {
            statement: name
            for statement in ast.walk(run)
            if isinstance(statement, ast.stmt)
            if (
                name := columns.name(
                    path, statement.lineno, statement.col_offset
                )
            )
            in reaches
        }
        self.mark_names = {
            number: name
            for number, (mark, _) in marks.items()
            if (name := columns.name(path, mark.lineno, mark.col_offset))
            in reaches
        }
        self.counts = {}
        self.reached = Counter()

    def add(self, values, trace):
        """Adds the paths and statement runs of one call, given values, its
        leaf parameters' in order, which took trace."""
        self.values = values
        self.env = {f"p{index}": value for index, value in enumerate(values)}
        self.open = {name: [] for name in self.sizes}
        self.reached[self.entry] += 1
        for _, number, t in (
            event for event in trace if event[0] == "statement"
        ):
            self.env["t"] = t
            statement = self.marked[number]
            self.reached.update(
                [self.mark_names[number]] if number in self.mark_names else []
            )
            self.reached.update(
                [self.names[statement]] if statement in self.names else []
            )
            getattr(self, f"_{type(statement).__name__}")(statement)

    def _Assign(self, statement):
        """Evaluates a write's value."""
        self.ev(statement.value)

    _AugAssign = _Assign

    def _Return(self, statement):
        """Evaluates nothing: a return of t, or a raise of Stop, holds no
        decision."""

    _Raise = _Return

    def _While(self, statement):
        """Evaluates a while's test, which holds no decision."""
        self.ev(statement.test)

    def _For(self, statement):
        """Evaluates a for's items, which hold no decision."""
        self.ev(statement.iter)

    def _Try(self, statement):
        """Evaluates nothing: a try holds no decision of its own."""

    _Break = _Try

    def _If(self, statement):
        """Evaluates an if's predicate, as its decision when it is one, and,
        when false, an elif's, which has no mark of its own, so its run is
        counted here."""
        truth = self._tested(self.ifs.get(statement), statement.test)
        if (
            not truth
            and statement.orelse
            and isinstance(statement.orelse[0], ast.If)
        ):
            self.reached.update(
                [self.names[statement.orelse[0]]]
                if statement.orelse[0] in self.names
                else []
            )
            self._If(statement.orelse[0])

    def _Match(self, statement):
        """Evaluates a match's subject, then tries its cases in order, as
        its decision, each pattern's outcome noted, and a matching case's
        guard evaluated, until a case is taken."""
        name = self.matches[statement]
        subject = self.ev(statement.subject)
        self._opened(name)
        for case, (pattern, guard) in zip(
            statement.cases, _case_leaves(statement)
        ):
            self.open[name][-1][pattern] = _matches(case.pattern, subject)
            if self.open[name][-1][pattern] and (
                guard is None or self.ev(case.guard)
            ):
                break
        self._closed(name)

    def ev(self, node):
        """node's value, evaluated as Python evaluates it, noting each
        decision node starts, and the outcome of each leaf node is, on the
        decisions' evaluations under way."""
        name = self.expressions.get(node)
        if name is not None:
            self._opened(name)
        value = getattr(self, f"_{type(node).__name__}_value")(node)
        for decision, index in self.leaf_of.get(
            (
                node.lineno,
                node.col_offset,
                node.end_lineno,
                node.end_col_offset,
            ),
            (),
        ):
            self.open[decision][-1][index] = bool(value)
        if name is not None:
            self._closed(name)
        return value

    def _opened(self, name):
        """Starts an evaluation of the decision named name, no leaf
        evaluated yet."""
        self.open[name].append([None] * self.sizes[name])

    def _closed(self, name):
        """Counts the path of the latest evaluation of the decision named
        name, as finished."""
        self.counts.setdefault(name, Counter())[
            tuple(self.open[name].pop())
        ] += 1

    def _Constant_value(self, node):
        """A literal's value."""
        return node.value

    def _Name_value(self, node):
        """A name's value: a parameter's, t's, or one a walrus or a
        comprehension wrote."""
        return self.env[node.id]

    def _Call_value(self, node):
        """A call's value: a lambda's body's; a call of len, any or all;
        else a spy's value, its parameter's."""
        if isinstance(node.func, ast.Lambda):
            return self.ev(node.func.body)
        return getattr(self, CALLS.get(node.func.id, "_spied"))(node)

    def _spied(self, node):
        """A spy's value: the value of the parameter it calls."""
        return self.values[int(node.func.id[1:])]

    def _len(self, node):
        """The length of len's argument."""
        return len(self.ev(node.args[0]))

    def _block(self, node):
        """The value of any or all of a generator, as its decision: each
        item that its generator gives answered in turn, until an answer stops
        it; its path is how many items it was given and its last answer."""
        name = self.blocks[node]
        generator = node.args[0]
        stops = STOPS[node.func.id]
        count, last = 0, None
        for _ in self._items(generator.generators):
            count += 1
            last = bool(self.ev(generator.elt))
            if last == stops:
                break
        self.counts.setdefault(name, Counter())[
            (ITEMS[min(count, 2)], last)
        ] += 1
        return (last == stops) == stops

    def _BoolOp_value(self, node):
        """An and/or's value: each operand's, left to right, until one
        decides it."""
        for operand in node.values:
            value = self.ev(operand)
            if bool(value) != isinstance(node.op, ast.And):
                return value
        return value

    def _IfExp_value(self, node):
        """A conditional expression's value: its arm's that its predicate
        picks."""
        return (
            self.ev(node.body) if self.ev(node.test) else self.ev(node.orelse)
        )

    def _UnaryOp_value(self, node):
        """A not's value."""
        return not self.ev(node.operand)

    def _NamedExpr_value(self, node):
        """A walrus's value, written to its name."""
        self.env[node.target.id] = self.ev(node.value)
        return self.env[node.target.id]

    def _Compare_value(self, node):
        """A comparison's value, of literals and t."""
        return eval(  # noqa: S307 - the generated comparison is the point
            compile(ast.Expression(node), "<oracle>", "eval"),
            {},
            dict(self.env),
        )

    def _JoinedStr_value(self, node):
        """An f-string's value."""
        return "".join(str(self.ev(part)) for part in node.values)

    def _FormattedValue_value(self, node):
        """An f-string part's value."""
        return self.ev(node.value)

    def _List_value(self, node):
        """A list display's value, a starred item's items spread."""
        found = []
        for item in node.elts:
            found += (
                list(self.ev(item.value))
                if isinstance(item, ast.Starred)
                else [self.ev(item)]
            )
        return found

    def _Tuple_value(self, node):
        """A tuple display's value."""
        return tuple(self.ev(item) for item in node.elts)

    def _ListComp_value(self, node):
        """A list comprehension's value: its element for each item its
        generators give, as _items gives them."""
        return [self.ev(node.elt) for _ in self._items(node.generators)]

    def _items(self, generators):
        """Yields once for each item generators give, as Python runs them:
        each generator's items in turn, its target bound to each, kept
        only when its filters keep it, the generators after it run afresh
        for each item it keeps."""
        if not generators:
            yield
            return
        first, rest = generators[0], generators[1:]
        for item in self.ev(first.iter):
            self.env[first.target.id] = item
            if self._kept(first.ifs):
                yield from self._items(rest)

    def _kept(self, tests):
        """True when every filter of tests keeps the current item, each
        evaluated as its decision, in order, until one drops it."""
        for test in tests:
            if not self._tested(self.filters.get(test), test):
                return False
        return True

    def _tested(self, name, test):
        """The truth of test, evaluated as the decision named name, its
        path counted; or plainly when name is None, as a test whose truth
        Python knows is no decision."""
        if name is None:
            return bool(self.ev(test))
        self._opened(name)
        truth = bool(self.ev(test))
        self._closed(name)
        return truth


def _matches(pattern, value):
    """True when pattern matches value, as Python itself matches it: a
    match of value with pattern as its one case is run, so any kind of
    pattern is matched exactly."""
    namespace = {"value": value, "matched": False}
    source = "\n".join(
        [
            "match value:",
            f"    case {ast.unparse(pattern)}:",
            "        matched = True",
        ]
    )
    exec(source, namespace)  # noqa: S102 - Python's own matching is the point
    return namespace["matched"]


def _case_leaves(match):
    """[(pattern leaf index, guard leaf index or None), ...] of each of
    match's cases, in the manifest's leaf order."""
    found = []
    at = 0
    for case in match.cases:
        guarded = case.guard is not None
        found.append((at, at + 1 if guarded else None))
        at += 1 + guarded
    return found


def _bodies(run):
    """Every list of statements in run, its own body and each nested one:
    an if's, an else's, a case's, a handler's, a finally's."""
    lists = [run.body]
    for node in ast.walk(run):
        fields = ("body", "orelse", "finalbody")
        lists += [
            getattr(node, field)
            for field in fields
            if isinstance(getattr(node, field, None), list)
        ]
    return [body for body in lists if body]


def _is_mark(statement):
    """True for a statement that is a call of mark, as every expression
    statement run holds is."""
    return isinstance(statement, ast.Expr)
