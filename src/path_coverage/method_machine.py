"""Each method's machine: its states, built from its AST, each step one
event a call of it sends, as Evaluations.ways records it. Walked as a dry
run, step by step, each step doing what Python does, eg a return ending
the method, it gives every path a call can take, before any is taken."""

import ast
import builtins
import functools
from dataclasses import dataclass, replace

from . import decision_paths, manifest, method_statements, naming, stable_names
from .parents import parents
from .spans import holds, span


@dataclass(frozen=True)
class End:
    """The method has ended."""


END = End()

# The nodes whose code runs in a frame of its own, not the method's.
_OWN_FRAMES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)


@dataclass(frozen=True)
class Step:
    """A step sending event, a decision's (name, path) or a row's (name,),
    then going on to then."""

    event: tuple
    then: object


@dataclass(frozen=True)
class Fork:
    """Going on to any one of states, sending nothing: where a decision's
    paths part, before the decisions in its leaves step."""

    states: tuple


@dataclass(frozen=True)
class _Exits:
    """Where the ways out of a block go. raised gives the state that a raise
    of a class, by its name, goes on to. returned is the state that a
    return goes on to. Each is the end of the method unless a try in the
    method holds the block. broke is the state that a break goes on to,
    after the innermost loop holding the block. continued is the state
    that a continue goes on to, the loop's end. Each of the two is None in
    no loop, where Python allows neither. implicit is the state that a
    raise no statement writes, eg a call's, goes on to, from wherever in a
    statement the code raising runs, after the steps that statement took
    before it. It is a fork into each handler of the innermost try with
    handlers whose body holds the block, through the finally of any try
    between, None in no such try's body."""

    raised: object
    returned: object
    broke: object
    continued: object
    implicit: object


def paths(file, loops=False):
    """{def decision: [path, ...]} of each function in file, a
    source_file.File: every path its machine's dry run gives, each its
    steps as Evaluations.ways has a way's; a loop is no fork, as
    _Built._loop says, unless loops is True."""
    return {
        decision: _distinct(entry)
        for decision, (_, entry) in _machines(file, loop_forks=loops).items()
    }


def counts(file, loops=False):
    """{def decision: how many paths} of each function in file, loops as
    paths has them: counted over its machine's states, each once, so a
    function of billions of paths is counted without walking them."""
    return {
        decision: _count(entry, {})
        for decision, (_, entry) in _machines(file, loop_forks=loops).items()
    }


def ways(file, skipping=frozenset(), loops=False):
    """{def decision: {"possible": paths, "impossible": paths}} of each
    function in file but those whose decision is in skipping. Its paths
    are as paths gives them, loops as there: impossible those giving a
    stable name, as stable_names finds it, both outcomes."""
    machines = _machines(file, loop_forks=loops)
    leaves = {
        name: _spans(condition) for name, condition in file.decisions.items()
    }
    never_empty = _never_empty_lines(file.text)
    found = {}
    for decision, (function, entry) in machines.items():
        if decision in skipping:
            continue
        stable = stable_names.of(
            function, [span for spans in leaves.values() for span in spans]
        )
        split = {"possible": [], "impossible": []}
        for way in _distinct(entry):
            impossible = _contradicts(way, leaves, stable) or _empties(
                way, never_empty
            )
            split["impossible" if impossible else "possible"].append(way)
        found[decision] = split
    return found


def witnessed(way, loops=False):
    """The static paths, as paths gives them, loops as there, that way, a
    call's, as Evaluations.ways has it, witnesses: each made of its
    choices, after the same earlier choices. A loop takes no step: a
    pass's way follows inline, and no pass adds nothing. With loops True
    a loop that made passes is 1+ items, then the way of one of its
    passes, for each way they took; one that made none, 0 items."""
    found = {()}
    for step in way:
        if len(step) < 3:
            found = {each + (step,) for each in found}
        elif not step[2]:
            found = (
                {each + ((step[0], ("0 items",)),) for each in found}
                if loops
                else found
            )
        else:
            entered = ((step[0], ("1+ items",)),) if loops else ()
            bodies = {
                body for taken in step[2] for body in witnessed(taken, loops)
            }
            found = {each + entered + body for each in found for body in bodies}
    return found


def _machines(file, loop_forks):
    """{def decision: (def node, its machine's entry state)} of each
    function file measures, its loops forks only when loop_forks is True.
    They are built once for each, kept with file, as a report asks for
    them for counts and again for ways; their states are never changed."""
    return file.once(
        ("machines", loop_forks),
        functools.partial(_built, loop_forks=loop_forks),
    )


def _built(file, loop_forks):
    """_machines of file, built afresh."""
    built = _build(file, loop_forks)
    return {
        file.columns.name(file.path, node.lineno, node.col_offset): (
            node,
            built.block(
                node.body, END, _Exits(_uncaught, END, None, None, None)
            ),
        )
        for node in file.functions()
    }


def top_counter(file):
    """A function that gives how many ways one run can go through rows, a top
    flow's decision rows in file. It counts them as a function's are
    counted: its outermost decisions one after another, each deciding
    those inside it. file is built once, for all its top flows."""
    built = _build(file, False)

    def count(rows):
        """How many ways one run can go through rows, as top_counter says."""
        names = [row.decision for row in rows]
        outermost = [
            name
            for name in names
            if not any(
                built.holds(other, name) for other in names if other != name
            )
        ]
        state = END
        for name in reversed(outermost):
            state = built.decision(name, state)
        return _count(state, {})

    return count


def _build(file, loop_forks):
    """The _Built of the states of file's functions, its loops forks only
    when loop_forks is True."""
    columns, path = file.columns, file.path
    rows = set(method_statements.reaches(file))
    loops = {
        id(node): columns.name(path, *place)
        for node, place in manifest.loop_places(file.text, file.tree).items()
    }
    return _Built(
        (file.decisions, file.nodes, loops),
        file.tree,
        rows,
        lambda node: columns.name(path, node.lineno, node.col_offset),
        (loop_forks, file.disabled),
    )


# The value of each of an and's and an or's operands that leaves the whole
# undecided, so the next operand runs.
_UNDECIDING = {"and": True, "or": False}


def _choices(node, condition):
    """(node, its Condition) of each and or or that the decision of
    condition, its node node, holds whole: the decision itself, or a
    conditional expression's arm folded into it."""
    if isinstance(node, ast.BoolOp):
        yield node, condition
    if isinstance(node, ast.IfExp):
        for arm, written in zip(
            condition.operands[1:], (node.body, node.orelse)
        ):
            if arm.body is not None:
                yield written, arm.body


def _undecided(held, condition, path):
    """Whether path, one of condition's, runs every operand of held, an
    and or an or in condition, and leaves it undecided, as _UNDECIDING
    says."""
    if held.operator not in _UNDECIDING:
        return False
    mine = {id(leaf) for leaf in held.leaves()}
    reached = tuple(
        outcome
        for leaf, outcome in zip(condition.leaves(), path)
        if id(leaf) in mine
    )
    values = [
        value
        for outcomes, value in decision_paths.walk(held)
        if tuple(outcomes.get(id(leaf)) for leaf in held.leaves()) == reached
    ]
    return values == [_UNDECIDING[held.operator]]


def _spans(condition):
    """The (line, col, end_line, end_col) of each leaf of condition, in
    order."""
    return [
        (leaf.line, leaf.col, leaf.end_line, leaf.end_col)
        for leaf in condition.leaves()
    ]


# The comment on a loop's line declaring it is never given no items.
NEVER_EMPTY = "# path: impossible 0 items"


def _never_empty_lines(source):
    """The line numbers of source whose line carries NEVER_EMPTY."""
    return {
        number
        for number, line in enumerate(source.splitlines(), 1)
        if NEVER_EMPTY in line
    }


def _empties(way, lines):
    """Whether way gives no items to a loop on one of lines."""
    return any(
        step[1:] == (("0 items",),) and naming.line_of(step[0]) in lines
        for step in way
    )


def _contradicts(way, leaves, stable):
    """Whether way gives a stable name both outcomes, leaves each
    decision's leaf spans, stable as stable_names.of gives it."""
    given = {}
    for step in way:
        for at, outcome in zip(
            leaves.get(step[0], []), step[1] if len(step) > 1 else ()
        ):
            if at in stable and isinstance(outcome, bool):
                name, flipped = stable[at]
                if given.setdefault(name, outcome != flipped) != (
                    outcome != flipped
                ):
                    return True
    return False


class _Built:
    """The states of a file's methods, built from their statements."""

    def __init__(self, found, tree, rows, named, settings):
        """found is ({decision: Condition}, {decision: its node}, {id of a
        comprehension's generator: its loop's name}) in tree, the file's
        parse. rows is the names of the rows that are no decision, eg a
        return's; named gives a statement's name, where it starts. settings
        is (loop_forks, disabled): whether a loop statement is a fork, as
        _loop says, and the line numbers not analysed, as
        manifest.disabled_lines gives them."""
        self.conditions, self.nodes, self.loops = found
        self.loop_forks, self.disabled = settings
        self.filters, self.names = manifest.roles(self.conditions, self.nodes)
        self.spans = {
            span(node): node
            for node in ast.walk(tree)
            if isinstance(node, ast.expr)
        }
        self.parents = parents(tree)
        self.rows = rows
        self.named = named

    def decision(self, name, then):
        """The state of the decision named name taking one of its paths,
        then going on to then. An expression's is as expression runs it, the
        decisions in its arms too. A statement's, eg an if's or a match's,
        or a filter's, is as _decided does, its body not run."""
        node = self.nodes[name]
        if isinstance(node, ast.expr) and self.names.get(node) == name:
            return self.expression(node, then)
        else:
            return self._decided(name, lambda _each: then)

    def holds(self, outer, inner):
        """Whether the decision named outer holds the one named inner: its
        node's span holds inner's, or, the two the same node, outer is the
        filter whose test inner is."""
        if self.nodes[outer] is self.nodes[inner]:
            return self.filters.get(self.nodes[outer]) == outer
        return holds(span(self.nodes[outer]), span(self.nodes[inner]))

    def block(self, statements, then, exits):
        """The state running statements, one after another, then going on
        to then, a raise or return among them going out as exits says."""
        state = then
        for statement in reversed(statements):
            state = self.statement(statement, state, exits)
        return state

    def statement(self, statement, then, exits):
        """The state running statement, then going on to then. An if takes
        its body on a path whose test is true, else its else. A return takes
        a step where it starts, when it is a row, runs its value's
        decisions, then goes on to exits.returned. A raise does likewise, as
        _raise says, then goes on to the state that exits.raised gives its
        class. A with runs its items' decisions, then its body. Code that
        can raise with no raise written goes out by exits.implicit where it
        runs, after the steps before it, as expression says. A statement
        on a line not analysed takes no step, so can raise only before
        going on to then."""
        if statement.lineno in self.disabled or isinstance(
            statement, manifest.UNMEASURED
        ):
            return _raising(then, exits.implicit) if _loud(statement) else then
        elif isinstance(statement, ast.If):
            return self._if(statement, then, exits)
        elif isinstance(statement, ast.Return):
            return self._reached(
                statement,
                self.expression(
                    statement, exits.returned, raising=exits.implicit
                ),
            )
        elif isinstance(statement, ast.Raise):
            raised = exits.raised(_raised_class(statement))
            return self._reached(
                statement, self._raise(statement, raised, exits.implicit)
            )
        elif isinstance(statement, (ast.Try, ast.TryStar)):
            return self._try(statement, then, exits)
        elif isinstance(statement, ast.Match):
            return self._match(statement, then, exits)
        elif isinstance(statement, (ast.With, ast.AsyncWith)):
            return self._in_order(
                statement.items,
                self.block(statement.body, then, exits),
                exits.implicit,
            )
        elif isinstance(statement, ast.For):
            return self._loop(
                statement, statement.iter, (then, exits), self.loop_forks
            )
        elif isinstance(statement, ast.AsyncFor):
            return self._loop(statement, statement.iter, (then, exits), False)
        elif isinstance(statement, ast.While):
            return self._loop(
                statement, statement.test, (then, exits), self.loop_forks
            )
        elif isinstance(statement, ast.Break):
            return exits.broke
        elif isinstance(statement, ast.Continue):
            return exits.continued
        else:
            return self.expression(statement, then, raising=exits.implicit)

    def _raise(self, statement, then, raising):
        """The state running the raise statement's exception and cause,
        each's decisions, then going on to then, the raise. Making and
        raising its exception is the raise's own way out, so only the
        arguments that its exception's call passes, and its cause, go out by
        raising, as expression says, where they can raise with no raise
        written."""
        exc = statement.exc
        if statement.cause is not None:
            then = self.expression(statement.cause, then, raising=raising)
        if isinstance(exc, ast.Call):
            return self.expression(
                exc.func,
                self._in_order([*exc.args, *exc.keywords], then, raising),
            )
        else:
            return then if exc is None else self.expression(exc, then)

    def _loop(self, statement, first, onward, forks):
        """The state running the for, async for or while statement, then
        going on as onward, (then, exits), says. It runs the decisions of
        first, a for's iterable or a while's test, as first run. Then, when
        forks, it runs a fork, walked without iterating. One way is no pass,
        its body in no step. The other is at least one pass, its body walked
        once, a continue ending the pass. Either way, ending without a
        break, it runs its else. The loop
        steps first, by its keyword; its later tests repeat its fork, so
        take no step. Without forks there is no fork and no step: its body
        is walked once, inline."""
        then, exits = onward
        orelse = self.block(statement.orelse, then, exits)
        body = self.block(
            statement.body, orelse, replace(exits, broke=then, continued=orelse)
        )
        return self._passes(
            first,
            (self.named(statement), forks),
            (orelse, body),
            exits.implicit,
        )

    def _passes(self, first, loop, onward, raising):
        """The state running first, a loop's iterable or test, code in it
        able to raise going out by raising, as expression says. It then runs
        the fork of the loop, loop being (its name, forks), onward being (none,
        some): going on to none, its step 0 items, or to some, its step 1+
        items. Without forks, no fork and no step: first, then some."""
        name, forks = loop
        none, some = onward
        if not forks:
            return self.expression(first, some, raising=raising)
        passes = Fork(
            (
                Step((name, ("0 items",)), none),
                Step((name, ("1+ items",)), some),
            )
        )
        return self.expression(first, passes, raising=raising)

    def _match(self, statement, then, exits):
        """The state running the match statement, then going on to then:
        each path runs the body of the case it picks, as
        decision_paths.cases_picked gives it, or picking none goes on to
        then. A subject that can raise, as _loud says, goes out by
        exits.implicit before any case is picked."""
        name = self.names[statement]
        bodies = [
            self.block(case.body, then, exits) for case in statement.cases
        ]
        condition = self.conditions[name]
        picked = dict(
            zip(
                map(tuple, decision_paths.possible(condition)),
                decision_paths.cases_picked(condition),
            )
        )
        decided = self._decided(
            name,
            lambda each: then if picked[each] is None else bodies[picked[each]],
            raising=exits.implicit,
        )
        return (
            _raising(decided, exits.implicit)
            if _loud(statement.subject)
            else decided
        )

    def _try(self, statement, then, exits):
        """The state running the try statement, then going on to then. Its
        body raises to the first handler catching the raise; a raise that no
        statement writes goes to any handler. Raising nothing, the body goes
        on to its else, which its handlers do not guard. Its finally runs on
        each way out of the rest, then goes on out that way; a raise or
        return in the finally itself goes out by exits."""

        def finally_then(onward):
            """The state running the finally, then going on to onward."""
            return self.block(statement.finalbody, onward, exits)

        def through(onward):
            """The state running the finally, then going on to onward, a
            loop's way out or an outer try's handlers; None when onward is,
            in no loop or no try's body."""
            return None if onward is None else finally_then(onward)

        guarded = _Exits(
            lambda raised_class: finally_then(exits.raised(raised_class)),
            finally_then(exits.returned),
            through(exits.broke),
            through(exits.continued),
            through(exits.implicit),
        )
        handlers = [
            (
                handler.type,
                self.block(handler.body, finally_then(then), guarded),
            )
            for handler in statement.handlers
        ]
        implicit = (
            Fork(tuple(state for _, state in handlers))
            if handlers
            else guarded.implicit
        )

        def caught(raised_class):
            """The state a raise in the body of the class named raised_class
            goes on to: the first handler catching it, else out by guarded."""
            for named, state in handlers:
                if _catches(named, raised_class):
                    return state
            return guarded.raised(raised_class)

        orelse = self.block(statement.orelse, finally_then(then), guarded)
        return self.block(
            statement.body,
            orelse,
            replace(guarded, raised=caught, implicit=implicit),
        )

    def _reached(self, statement, then):
        """The state of reaching statement, then going on to then: a step
        when statement is a row."""
        name = self.named(statement)
        return Step((name,), then) if name in self.rows else then

    def _if(self, statement, then, exits):
        """The state running the if statement, then going on to then: on a
        path whose test is true its body, else its else, a decision in its
        test decided first, as _decided says. A test whose truth
        manifest.static_truth knows is no decision: only the arm it picks
        runs."""
        arm = manifest.picked_arm(statement)
        if arm is not None:
            return self.block(arm, then, exits)
        arms = {
            True: self.block(statement.body, then, exits),
            False: self.block(statement.orelse, then, exits),
        }
        return self._decided(
            self.names[statement],
            lambda each: arms[each[0]],
            raising=exits.implicit,
        )

    def expression(self, node, then, gives=None, raising=None):
        """The state running node, then going on to then. A decision takes
        one of its paths, as _decided says, only those whose value is
        gives, unless gives or its value is None. A nested def, class or
        lambda runs in a frame of its own, so takes no step here, as does
        a generator expression, but for its first iterable. A not runs its
        operand, which gives the opposite of what the not gives. Any other
        node runs the decisions in its children, in the order Python runs
        them, as _evaluated gives it, then its own code. A node that is not
        quiet, as _QUIET says, holds code that can raise with no raise
        written. That code goes out by raising where it runs: a def's,
        class's or lambda's making, any other's own code after its
        children's, so after the steps they take, and a decision's in its
        leaves, before it steps. raising is None outside a try's body. A
        node whose truth manifest.static_truth knows runs nothing, and a
        conditional expression whose test's truth it knows runs only the
        arm that truth picks, as Python compiles only that code."""
        if manifest.static_truth(node) is not None:
            return then
        arm = manifest.picked_arm(node) if isinstance(node, ast.IfExp) else None
        if arm is not None:
            return self.expression(arm, then, gives, raising)
        if isinstance(node, _OWN_FRAMES):
            return _raising(then, raising)
        if isinstance(node, ast.GeneratorExp):
            return self.expression(
                node.generators[0].iter, then, raising=raising
            )
        if isinstance(node, manifest.INLINED):
            return self._comprehension(node, node.generators, then, raising)
        name = self.names.get(node)
        if name is not None:
            return self._named(node, name, (then, raising), gives)
        else:
            return self._unnamed(node, then, gives, raising)

    def _named(self, node, name, onward, gives):
        """The state running node, the decision named name, then going on
        as onward, (then, raising), says, as expression has them: a
        conditional expression's arm after its test decides, any other's
        paths deciding alone."""
        then, raising = onward
        if isinstance(node, ast.IfExp):
            condition = self.conditions[name]
            return self._decided(
                name,
                lambda each: self._arm(
                    node, condition, each[0], (then, raising)
                ),
                gives,
                raising,
            )
        else:
            return self._decided(name, lambda _each: then, gives, raising)

    def _unnamed(self, node, then, gives, raising):
        """The state running node, no decision, then going on to then, as
        expression has them. A not runs its operand, giving the opposite of
        what the not gives. Any other node runs the decisions in its
        children, in order, then its own code, which goes out by raising
        unless it is quiet."""
        if _is_not(node):
            return self.expression(
                node.operand,
                then,
                None if gives is None else not gives,
                raising,
            )
        own = then if isinstance(node, _QUIET) else _raising(then, raising)
        return self._in_order(_evaluated(node), own, raising)

    def _arm(self, node, condition, tested, onward):
        """The state running the arm of node, a conditional expression of
        condition, as expression has them. Its test gives tested; it then
        goes on as onward, (then, raising), says. A plain arm's decisions
        run after the expression steps; an arm that is part of condition has
        its decisions among condition's leaves."""
        then, raising = onward
        arm, written = (
            (condition.operands[1], node.body)
            if tested
            else (condition.operands[2], node.orelse)
        )
        return (
            self.expression(written, then, raising=raising)
            if arm.body is None
            else then
        )

    def _decided(self, name, onward, gives=None, raising=None):
        """The state of the decision named name taking one of its paths,
        then going on to the state that onward gives for that path. First
        the decisions in each leaf that the path reaches step, in order, as
        each is decided before the decision is. One that is the whole leaf
        steps only on its paths giving the leaf the path's outcome. Code in
        it able to raise goes out by raising, as expression says. Then the
        decision steps. Only its paths whose value is gives, unless gives or
        that value is None."""
        condition = self.conditions[name]
        branches = []
        for each, value in zip(
            decision_paths.possible(condition), decision_paths.values(condition)
        ):
            if None not in (gives, value) and value != gives:
                continue
            state = Step(
                (name, tuple(each)),
                self._untested(name, tuple(each), onward(tuple(each)), raising),
            )
            for at, outcome in reversed(list(zip(_spans(condition), each))):
                node = self.spans.get(at)
                if (
                    outcome is not None
                    and node is not None
                    and not self._elsewhere(node, self.nodes[name])
                ):
                    state = self.expression(node, state, outcome, raising)
            branches.append(state)
        return Fork(tuple(branches))

    def _untested(self, name, path, then, raising):
        """The state running the untested operands that path, one of the
        decision named name's, reaches, then going on to then. An and's or
        an or's last operand, its value the whole's, is no leaf: it runs
        after the decision steps, able to raise as expression says, on the
        paths whose operands before it leave the whole undecided."""
        condition = self.conditions[name]
        for node, held in _choices(self.nodes[name], condition):
            if _undecided(held, condition, path):
                for operand in node.values[len(held.operands) :]:
                    then = self.expression(operand, then, raising=raising)
        return then

    def _elsewhere(self, node, decision):
        """Whether node, a leaf of decision's node, runs in a frame of its
        own: inside a generator expression inside decision, as a block
        call's element does, but for its first iterable. No leaf is inside
        a def, class or lambda."""
        child, parent = node, self.parents[node]
        while child is not decision:
            if (
                isinstance(parent, ast.GeneratorExp)
                and child is not parent.generators[0]
            ):
                return True
            child, parent = parent, self.parents.get(parent)
        return False

    def _comprehension(self, node, generators, then, raising):
        """The state running generators, the rest of node's, a list, set or
        dict comprehension's, then going on to then. Each is a loop, as a
        for statement is: its iterable's decisions, then a fork by its for
        keyword. One that assigns its one item, as manifest.assigns tells,
        is no loop: its item's decisions, then its filters, run once. The
        fork is no pass, or one, its filters stepping in order, a false one
        ending the pass, then the next generator; with
        none left, the element's decisions. Without loop_forks no generator
        is a fork or takes a step: each pass is walked once, inline. Code in
        any of them able to raise goes out by raising, as expression says."""
        if not generators:
            elements = (
                [node.key, node.value]
                if isinstance(node, ast.DictComp)
                else [node.elt]
            )
            return self._in_order(elements, then, raising)
        generator = generators[0]
        state = self._comprehension(node, generators[1:], then, raising)
        for test in reversed(generator.ifs):
            truth = manifest.static_truth(test)
            if truth is None:
                state = self._decided(
                    self.filters[test],
                    lambda each, onward=state: onward if each[0] else then,
                    raising=raising,
                )
            elif not truth:
                state = then
        if manifest.assigns(node, generator):
            return self.expression(generator.iter, state, raising=raising)
        return self._passes(
            generator.iter,
            (self.loops[id(generator)], self.loop_forks),
            (then, state),
            raising,
        )

    def _in_order(self, nodes, then, raising=None):
        """The state running the decisions of each of nodes, one after
        another, then going on to then. Code in them able to raise goes out
        by raising, as expression says."""
        state = then
        for node in reversed(nodes):
            state = self.expression(node, state, raising=raising)
        return state


# The nodes whose own running raises nothing, only their children's can:
# reading or binding a name, a constant, the statements that only bind,
# return, run an expression or do nothing, an argument passed by keyword,
# and the operators and contexts, which name what the node holding them
# runs. A unary operator other than not, eg -, can call a method, so its
# node is loud.
_QUIET = (
    ast.Name,
    ast.Constant,
    ast.Assign,
    ast.AnnAssign,
    ast.Return,
    ast.Expr,
    ast.Pass,
    ast.keyword,
    ast.expr_context,
    ast.operator,
    ast.boolop,
    ast.unaryop,
    ast.cmpop,
)


def _loud(node):
    """Whether running node can raise with no raise written: it is not
    quiet, as _quiet says, or one of its children is loud."""
    return not _quiet(node) or _loud_child(node)


def _quiet(node):
    """Whether node's own code cannot raise: it is _QUIET, or a not, which
    only tests its operand."""
    return isinstance(node, _QUIET) or (
        isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not)
    )


def _loud_child(node):
    """Whether any of node's children is loud, as _loud says."""
    return any(_loud(child) for child in ast.iter_child_nodes(node))


@dataclass(frozen=True)
class _OrRaise(Fork):
    """A fork whose states are (onward, raising): going on, or raising with
    no raise written, out by raising, the implicit way out of a try's
    body."""


def _is_not(node):
    """True when node is a not, a unary op whose operator is not."""
    return isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not)


def _raising(then, raising):
    """The state going on to then, or, raising with no raise written, to
    raising. It is then itself when raising is None, in no try's body. It
    is then itself too when then already goes on, or out to raising, with
    no step between, as a raise there takes the same way."""
    if raising is None or (
        isinstance(then, _OrRaise) and then.states[1] is raising
    ):
        return then
    return _OrRaise((then, raising))


def _evaluated(node):
    """node's children in the order Python runs them, so their steps and
    raises are in that order. An assignment's value comes before its
    targets, an annotation never, as a function's annotations are not run.
    A dict's each key comes just before its value, a ** item's key None;
    any other node's are as ast lists them."""
    if isinstance(node, ast.Assign):
        parts = [node.value, *node.targets]
    elif isinstance(node, ast.AnnAssign):
        parts = [node.value, node.target]
    elif isinstance(node, ast.Dict):
        parts = [part for pair in zip(node.keys, node.values) for part in pair]
    else:
        parts = list(ast.iter_child_nodes(node))
    return [part for part in parts if part is not None]


def _uncaught(_raised_class):
    """The state a raise no try in the method catches goes on to: the end
    of the method."""
    return END


def _raised_class(statement):
    """The name of the class a raise statement raises, as written, eg
    KeyError for raise KeyError(sku) and yaml.YAMLError for raise
    yaml.YAMLError(text); None for a class it does not name, eg a bare
    raise or raise errors[0]."""
    exc = (
        statement.exc.func
        if isinstance(statement.exc, ast.Call)
        else statement.exc
    )
    return _class_name(exc)


def _class_name(node):
    """The dotted name node writes, eg yaml.YAMLError for an attribute of a
    name. It is None for a node that is no name or attribute of one, eg
    errors[0], or for no node, as a bare raise has."""
    if isinstance(node, ast.Name):
        return node.id
    elif isinstance(node, ast.Attribute):
        owner = _class_name(node.value)
        return None if owner is None else f"{owner}.{node.attr}"
    else:
        return None


def _catches(named, raised_class):
    """Whether a handler of named, its type's node, catches a raise of the
    class named raised_class. It always does for a bare except, its named
    None; for a tuple, when any of its classes does. It never does when
    either class has no name. Else it does when it names that class, or
    both are builtin classes and that class is a subclass of the handler's."""
    if named is None:
        return True
    if isinstance(named, ast.Tuple):
        return any(_catches(each, raised_class) for each in named.elts)
    handled_class = _class_name(named)
    if handled_class is None or raised_class is None:
        return False
    handled, raised = (
        getattr(builtins, handled_class, None),
        getattr(builtins, raised_class, None),
    )
    if isinstance(handled, type) and isinstance(raised, type):
        return issubclass(raised, handled)
    else:
        return handled_class == raised_class


def _count(state, known):
    """How many paths go from state, as _walked gives them, known holding
    the count of each state already counted, by its id, as forks share
    the states they go on to."""
    if state is END:
        return 1
    if id(state) not in known:
        onward = (state.then,) if isinstance(state, Step) else state.states
        known[id(state)] = sum(_count(each, known) for each in onward)
    return known[id(state)]


def _distinct(entry):
    """Every path from entry, as _walked gives them, each once, in the
    order first walked. Two forks that send nothing can end in the same
    steps, eg a raise that no statement writes going to a handler before
    either of two statements with no step between them."""
    return list(dict.fromkeys(_walked(entry)))


def _walked(state):
    """Every path from state, each a tuple of steps, depth first, a fork's
    states in order."""
    if state is END:
        yield ()
    elif isinstance(state, Step):
        for rest in _walked(state.then):
            yield (state.event, *rest)
    else:
        for each in state.states:
            yield from _walked(each)
