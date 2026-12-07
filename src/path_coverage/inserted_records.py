"""Inserts records into a covered module's parse, each a call of NAME,
which logs actions on Evaluations and gives back what it is given, so the
program runs as written:

    def fee(user, order):
        if user.member and order.paid:
            return 5
    # compiles, in rewrite mode, as
    def fee(user, order):
        __path_coverage__(4)
        if __path_coverage__(
            2,
            __path_coverage__(0, user.member)
            and __path_coverage__(1, order.paid),
        ):
            __path_coverage__(3)
            return 5

Only two forms are inserted: a call wrapping an existing expression, which
gives back its value, or its truth where only its truth is tested; and a
record statement of its own before or after a statement, after any
docstring. Nothing else in the tree changes, and each inserted node takes
the location of the node it wraps or is placed by.

Which records each mode inserts is decided here, in INSERTS, and nowhere
else: monitoring mode inserts only those for the leaves, and the while
tests, no branch tells, as its other events come from sys.monitoring;
rewrite mode inserts every record its events come from."""

import ast
from dataclasses import dataclass

from . import frames, manifest, naming
from .evaluations import (
    Answer,
    Begin,
    End,
    Enter,
    Exhausted,
    Item,
    Matched,
    Opened,
    Outcome,
    Pass,
    Shape,
    Unmatched,
)
from .source_file import File
from .parents import parents
from .source_map import Source, first_line
from .spans import span

# The name the inserted calls call, bound in each measured module.
NAME = "__path_coverage__"

# The kinds of record inserted, besides a call around each leaf no branch
# tells, eg the b of x = a or b, and around each while test no branch
# tells, eg True, which every mode inserts, as nothing else tells its
# outcome: a call around every other leaf too; a record statement
# first in each function's body; one before each counted return and raise;
# a call around each loop's iterable; a match's records, opening it,
# matching each case and leaving it with none taken; and a block call's, eg
# any(...)'s, beginning it, giving each item and answer, and ending it.
LEAVES = "leaves"
ENTRIES = "entries"
REACHES = "reaches"
LOOPS = "loops"
MATCHES = "matches"
BLOCKS = "blocks"

# The kinds of record each mode inserts.
INSERTS = {
    "monitoring": frozenset(),
    "rewrite": frozenset({LEAVES, ENTRIES, REACHES, LOOPS, MATCHES, BLOCKS}),
}

# The nodes whose body a call's entry is recorded first in.
_DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)


def _key(frame):
    """The key frame's events are logged by: its id and its code's."""
    return (id(frame), id(frame.f_code))


@dataclass(frozen=True)
class Leaf:
    """A leaf's record: the actions that its outcome logs, falsy or truthy;
    and whether only its truth is tested, so that its call gives that back."""

    falsy: tuple
    truthy: tuple
    tested: bool

    def logged(self, evaluations, frame, value):
        """value's truth, when only that is tested, else value, having
        logged the actions of that truth in frame. The truth is found once,
        so a value is tested no more often than plain Python tests it where
        only its truth is tested."""
        truth = bool(value)
        evaluations.note(_key(frame), self.truthy if truth else self.falsy)
        return truth if self.tested else value


@dataclass(frozen=True)
class Mark:
    """A record statement's record, or a call's that only reports a run of
    the code that it wraps: the actions it logs."""

    actions: tuple

    def logged(self, evaluations, frame, value):
        """value, unchanged, having logged the actions in frame."""
        evaluations.note(_key(frame), self.actions)
        return value


@dataclass(frozen=True)
class Items:
    """A loop's iterable's record: the actions a pass logs, and those its
    end, all its items given, logs."""

    passed: tuple
    exhausted: tuple

    def logged(self, evaluations, frame, value):
        """An iterator over value's items, logging in frame, where the loop
        runs."""
        return _Passes(self, evaluations, _key(frame), iter(value))


@dataclass(frozen=True)
class BlockItems:
    """The record of the iterable of a block call's generator expression,
    eg any(...)'s: it begins the block call, then gives each item."""

    shape: Shape

    def logged(self, evaluations, frame, value):
        """An iterator over value's items, logging each one given, having
        begun the block call, in frame, the caller's, where the iterable is
        made."""
        evaluations.note(_key(frame), (Begin(self.shape),))
        return _Passes(
            Items((Item(self.shape),), ()),
            evaluations,
            _key(frame),
            iter(value),
        )


@dataclass(frozen=True)
class BlockAnswer:
    """The record of the element of a block call's generator expression:
    its answer for the latest item."""

    shape: Shape

    def logged(self, evaluations, frame, value):
        """value's truth, all the block call tests, having logged it as the
        answer in the frame that resumed frame, the generator's, which is
        the block call's caller, where its other actions are logged."""
        truth = bool(value)
        evaluations.note(_key(frame.f_back), (Answer(self.shape, truth),))
        return truth


class _Passes:
    """The items of an iterable, given one at a time, each, and the end,
    logged."""

    def __init__(self, items, evaluations, key, iterator):
        """Gives iterator's items, logging items' actions on evaluations by
        key."""
        self.items = items
        self.evaluations = evaluations
        self.key = key
        self.iterator = iterator

    def __iter__(self):
        """Itself, as a loop asks for an iterator."""
        return self

    def __next__(self):
        """The next item, logged as given; when there is none, the end
        logged and StopIteration raised, as the loop expects."""
        try:
            item = next(self.iterator)
        except StopIteration:
            self.evaluations.note(self.key, self.items.exhausted)
            raise
        self.evaluations.note(self.key, self.items.passed)
        return item


class Recorder:
    """The records the inserted calls make, by each call's key, logging on
    evaluations."""

    def __init__(self, evaluations):
        """No record yet, logging on evaluations, and no code yet that its
        calls are made from."""
        self.evaluations = evaluations
        self.records = []
        self.codes = {}

    def key(self, record):
        """The key of a new call making record."""
        self.records.append(record)
        return len(self.records) - 1

    def calls_from(self, code):
        """Takes code, and every code object nested in it, as what makes the
        calls, so each record is logged from the frame running one of them.
        Keeps them alive, so no id of theirs names other code."""
        self.codes = {id(each): each for each in frames.tree(code)}

    def record(self, key, value=None):
        """What the call keyed key gives back for value, its record logged
        from the frame that made the call: the nearest running code that
        calls_from took, however many frames lie between."""
        return self.records[key].logged(
            self.evaluations, frames.running(self.codes), value
        )


def _kept_marks(source):
    """[(node, action), ...] of source's marks, a source_map.Source's, on
    the lines it keeps."""
    kept = source.kept
    return [
        (node, action)
        for node, action in source.marks
        if naming.line_of(action.name) in kept
    ]


def _reaches(marks):
    """{span: action} of marks, [(node, action), ...], for every node but
    a while, which counts its test instead."""
    return {
        span(node): action
        for node, action in marks
        if not isinstance(node, ast.While)
    }


def _tests_counted(marks):
    """{span of its test: action} of each while among marks, [(node,
    action), ...], whose test counts the while's runs."""
    return {
        span(node.test): action
        for node, action in marks
        if isinstance(node, ast.While)
    }


def _kept_entries(tree, source):
    """{span: entry} of each def in tree, a parse of source, a
    source_map.Source, on a line source keeps: its entry as source names
    it by the def's name and first line."""
    kept = source.kept
    defs = [node for node in ast.walk(tree) if isinstance(node, _DEFS)]
    return {
        span(node): source.entries[(node.name, first_line(node))]
        for node in defs
        if first_line(node) in kept
    }


def _unrecorded(source):
    """{field: value} of an _Inserter of source, a source_map.Source,
    inserting no kind of record: nothing to record but each while whose
    test is fixed, which no branch can tell."""
    return {
        "reaches": {},
        "tests_counted": {},
        "entries": {},
        "loops": {},
        "whiles": source.fixed_whiles,
        "matches": {},
        "blocks": {},
    }


def _leaf_records(tree, source):
    """No field: the leaves of tree, a parse of source, are wrapped by
    what source holds, every leaf when LEAVES is inserted."""
    return {}


def _entry_records(tree, source):
    """{"entries"} of tree, a parse of source, a source_map.Source: each
    kept def's entry."""
    return {"entries": _kept_entries(tree, source)}


def _reach_records(tree, source):
    """{"reaches", "tests_counted"} of source, a source_map.Source, tree
    its parse: the kept marks of statements counted, and of whiles whose
    tests count their runs."""
    marks = _kept_marks(source)
    return {"reaches": _reaches(marks), "tests_counted": _tests_counted(marks)}


def _loop_records(tree, source):
    """{"loops", "whiles"} of source, a source_map.Source, tree its parse:
    each for's iterable and each while's test."""
    return {"loops": source.fors, "whiles": source.whiles}


def _match_records(tree, source):
    """{"matches"} of source, a source_map.Source, tree its parse: each
    match's shape and its cases' pattern leaf indexes."""
    return {"matches": _match_shapes(source)}


def _block_records(tree, source):
    """{"blocks"} of source, a source_map.Source, tree its parse: each
    block call's shape, by where its builtin is written."""
    return {"blocks": source.blocks}


def _generator_record(child, parent, expression, shape):
    """The record of child, held by parent, in expression, the generator
    expression of a block call of shape: its element's, giving an answer;
    or its first iterable's, beginning it and giving each item. None for
    any other child."""
    if child is expression.elt:
        return BlockAnswer(shape)
    elif parent is expression.generators[0] and child is parent.iter:
        return BlockItems(shape)
    else:
        return None


def _match_shapes(source):
    """{span: (shape, patterns)} of each match in source, a
    source_map.Source, patterns its cases' pattern leaf indexes."""
    return {
        span(node): (shape, patterns)
        for node, shape, patterns in source.matches
    }


# The fields of an _Inserter each kind of record it inserts sets, by kind.
_RECORDS_OF = {
    LEAVES: _leaf_records,
    ENTRIES: _entry_records,
    REACHES: _reach_records,
    LOOPS: _loop_records,
    MATCHES: _match_records,
    BLOCKS: _block_records,
}


class _Inserter(ast.NodeTransformer):
    """Inserts the records of the kinds given into a parse of a file."""

    def __init__(self, tree, source, recorder, inserts):
        """Inserts into tree, a parse of source, a source_map.Source, the
        records of the kinds in inserts, keying each call on recorder."""
        self.source = source
        self.recorder = recorder
        self.inserts = inserts
        self.parents = parents(tree)
        found = _unrecorded(source)
        for kind in inserts:
            found.update(_RECORDS_OF[kind](tree, source))
        self.reaches = found["reaches"]
        self.tests_counted = found["tests_counted"]
        self.entries = found["entries"]
        self.loops = found["loops"]
        self.whiles = found["whiles"]
        self.matches = found["matches"]
        self.blocks = found["blocks"]

    def generic_visit(self, node):
        """node, what is inside its children inserted first, then each
        child that takes a call wrapped, and each record statement put by
        the statement it goes with."""
        super().generic_visit(node)
        for field, value in ast.iter_fields(node):
            if isinstance(value, list):
                setattr(node, field, self._listed(value, node, field))
            else:
                setattr(node, field, self._wrapped(value, node))
        return node

    def _listed(self, items, parent, field):
        """items, the list parent holds as field, each wrapped as a child
        is, with a reach's record statement before each statement counted
        and a match's, saying no case was taken, after it. First in a body
        is a function's entry's, after its docstring, or a case's, saying
        its pattern matched, when it has no guard."""
        found = []
        for item in items:
            found.extend(self._item_records(item, parent))
        if field == "body":
            self._body_marked(found, parent)
        return found

    def _item_records(self, item, parent):
        """item, held by parent, wrapped as a child is: after a reach's
        record statement when it is a statement counted, and before a
        match's, saying no case was taken, when it is a match left open."""
        return [
            *self._reach_marks(item),
            self._wrapped(item, parent),
            *self._unmatched_marks(item),
        ]

    def _reach_marks(self, item):
        """[the record statement of item's reach] when item is a statement
        counted; else []."""
        if isinstance(item, ast.stmt) and span(item) in self.reaches:
            return [self._mark(item, self.reaches[span(item)])]
        return []

    def _unmatched_marks(self, item):
        """When item is a match whose records are inserted, left open, [the
        record statement saying no case of item was taken]; else []."""
        if (
            isinstance(item, ast.Match)
            and span(item) in self.matches
            and manifest.left_open(item)
        ):
            shape, patterns = self.matches[span(item)]
            return [self._mark(item, Unmatched(shape, patterns))]
        return []

    def _body_marked(self, found, parent):
        """Marks found, the statements of parent's body, in place: a
        function's entry's record statement after its docstring, or a
        case's, saying its pattern matched, first, when it has no guard."""
        if isinstance(parent, _DEFS):
            self._entry_marked(found, parent)
        elif isinstance(parent, ast.match_case) and parent.guard is None:
            found[:0] = [
                self._mark(found[0], action) for action in self._matched(parent)
            ]

    def _entry_marked(self, found, function):
        """Marks found, the statements of function's body, in place: its
        entry's record statement after its docstring, when its entry is
        recorded."""
        if span(function) in self.entries:
            found.insert(
                _docstring(found),
                self._mark(function, Enter(self.entries[span(function)])),
            )

    def _matched(self, case):
        """(the Matched action of case,) when its match's records are
        inserted; else ()."""
        match = self.parents[case]
        if span(match) not in self.matches:
            return ()
        shape, patterns = self.matches[span(match)]
        pattern = patterns[match.cases.index(case)]
        return (Matched(shape, pattern, patterns[: patterns.index(pattern)]),)

    def _mark(self, statement, action):
        """A record statement logging action, placed where statement is."""
        call = self._call(Mark((action,)), [], statement)
        return ast.copy_location(ast.Expr(value=call), statement)

    def _wrapped(self, child, parent):
        """child, held by parent, in each call that makes a record of it,
        innermost first; else child unchanged. Those calls are a leaf's; a
        for's iterable's; a while's test's, each true run a pass, a false
        one the loop's end; a block call's, its element's or its first
        iterable's; or a match's subject's."""
        if not isinstance(child, ast.expr):
            return child
        wrapped = self._loop_wrapped(child, self._leaf_wrapped(child, parent))
        record = self._record_of(child, parent)
        if record is not None:
            wrapped = self._call(record, [wrapped], child)
        return wrapped

    def _record_of(self, child, parent):
        """The record of child, held by parent, as part of a block call,
        as _block_record gives it, or as a match's subject, as
        _subject_record does; None when it is neither."""
        block = self._block_record(child, parent)
        return self._subject_record(parent) if block is None else block

    def _leaf_wrapped(self, child, parent):
        """child, an expression held by parent, in the call that records
        its outcome when it is a leaf counted, after the match's case's
        outcome when parent is a case; else child unchanged."""
        at = span(child)
        if not (at in self.source.leaves and self._counted(child, parent)):
            return child
        before = (
            self._matched(parent) if isinstance(parent, ast.match_case) else ()
        )
        truths = [
            (
                *before,
                *(
                    Outcome(shape, index, truth)
                    for shape, index in self.source.leaves[at]
                ),
            )
            for truth in (False, True)
        ]
        return self._call(Leaf(*truths, self._tested(child)), [child], child)

    def _loop_wrapped(self, child, wrapped):
        """wrapped, child as wrapped so far, in the call that records a
        for's items when child is its iterable, and in the one that
        records a while's passes and end when child is its test. Each
        run of a test is counted first when the while is counted. No
        expression is both a for's iterable and a while's test."""
        at = span(child)
        if at in self.loops:
            name = self.loops[at]
            return self._call(
                Items((Pass(name),), (Exhausted(name),)), [wrapped], child
            )
        elif at in self.whiles:
            name = self.whiles[at]
            counts = (
                (self.tests_counted[at],) if at in self.tests_counted else ()
            )
            return self._call(
                Leaf((*counts, Exhausted(name)), (*counts, Pass(name)), True),
                [wrapped],
                child,
            )
        else:
            return wrapped

    def _block_record(self, child, parent):
        """The record of child, held by parent, as part of a block call:
        the call's, ending it; its generator expression's element's, giving
        an answer; or its first iterable's, beginning it and giving each
        item. None for any other child."""
        if isinstance(child, ast.Call) and span(child.func) in self.blocks:
            return Mark((End(self.blocks[span(child.func)]),))
        expression = self._expression_holding(parent)
        call = self.parents.get(expression)
        if not (
            isinstance(expression, ast.GeneratorExp)
            and isinstance(call, ast.Call)
            and span(call.func) in self.blocks
        ):
            return None
        return _generator_record(
            child, parent, expression, self.blocks[span(call.func)]
        )

    def _expression_holding(self, parent):
        """parent when it is a generator expression, else parent's own
        parent: the node a child of a generator's comprehension sits in,
        two levels up, or one up for its element."""
        return (
            parent
            if isinstance(parent, ast.GeneratorExp)
            else self.parents.get(parent)
        )

    def _subject_record(self, parent):
        """The record of parent's subject, opening the match, when parent is
        a match whose records are inserted; else None. A match holds one
        expression only, its subject."""
        if isinstance(parent, ast.Match) and span(parent) in self.matches:
            return Mark((Opened(self.matches[span(parent)][0]),))
        return None

    def _counted(self, leaf, parent):
        """True when leaf, held by parent, is one whose outcome a call
        around it counts in these inserts: every leaf, or only those no
        branch tells."""
        return LEAVES in self.inserts or manifest.wrapped(leaf, parent)

    def _tested(self, node):
        """True when only node's truth is tested, as the test of an if, a
        while, a conditional expression, a not, a filter or a guard,
        through any and/or or conditional expression's arm holding
        it, whose value it may be. False when its value may be used."""
        while True:
            parent = self.parents.get(node)
            if manifest.tested_by(node, parent):
                return True
            match parent:
                case ast.BoolOp() | ast.IfExp():
                    node = parent
                case ast.UnaryOp(op=ast.Not()):
                    return True
                case _:
                    return False

    def _call(self, record, arguments, at):
        """A call of NAME, keyed for record, given arguments, placed where
        the node at is."""
        key = ast.Constant(self.recorder.key(record))
        call = ast.Call(func=ast.Name(id=NAME), args=[key, *arguments])
        for part in (call, call.func, key):
            ast.copy_location(part, at)
        return call


def _docstring(body):
    """1 when body starts with a docstring, so an inserted statement goes
    after it; else 0."""
    first = body[0]
    return int(
        isinstance(first, ast.Expr)
        and isinstance(first.value, ast.Constant)
        and isinstance(first.value.value, str)
    )


def instrumented(text, name, path, evaluations, compiler, kept, mode):
    """(code, record, source) of text, the source of the file path, named
    name as decisions name it, with kept the line numbers measured. They
    are its source_map.Source; its parse with the records mode inserts,
    logging on evaluations, compiled by compiler; and the function the
    inserted calls call, which the module must bind as NAME."""
    source = Source(File.of(name, text), kept)
    recorder = Recorder(evaluations)
    code = compiler(rewrite(ast.parse(text), source, recorder, mode), path)
    recorder.calls_from(code)
    return code, recorder.record, source


def rewrite(tree, source, recorder, mode):
    """tree, the parse of source, a source_map.Source, changed in place and
    returned, with the records mode inserts, as INSERTS lists them, each
    call keyed on recorder."""
    return _Inserter(tree, source, recorder, INSERTS[mode]).visit(tree)
