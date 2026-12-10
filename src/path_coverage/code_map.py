"""Maps each code object Python compiled from a covered file to what each
event sys.monitoring reports in it means for the file's decisions, worked
out once per code object, before it runs, from where Python says each of
its instructions came from (its positions, as ast counts them) and the
file's source_map.Source:

- a branch, left or right, gives the outcome of the leaf whose value its
  jump tests, and of each leaf holding it whose outcome that decides, eg
  an if's predicate holding an and; but no outcome of a leaf
  manifest.wrapped names, which inserted_records counts, one source per
  leaf; and, when it decides a while's test, a pass of the while or its
  end, but for a test whose truth manifest.static_truth knows, as
  inserted_records
  counts that one;
- an instruction marks where a match starts trying its cases, where each
  case is reached, where a match is left with no case taken, and where a
  return or raise statement starts, in every copy Python makes of it;
- a function's start is its entry.

A block call, eg any(o.late for o in orders), Python 3.14 runs in its
caller: a check that any is the builtin begins it, its loop gives each item
and its end, and its test of each answer ends it when the answer decides."""

import ast
import dis
from dataclasses import dataclass, field
from itertools import pairwise

from . import frames, manifest
from .evaluations import (
    Answer,
    Begin,
    End,
    Exhausted,
    Item,
    Matched,
    Opened,
    Outcome,
    Pass,
    Unmatched,
)
from .spans import holds, span

# The jumps that test a value, and those of them that test it is None.
JUMPS = (
    "POP_JUMP_IF_TRUE",
    "POP_JUMP_IF_FALSE",
    "POP_JUMP_IF_NONE",
    "POP_JUMP_IF_NOT_NONE",
)
NONE_JUMPS = JUMPS[2:]

# The instructions between a value and the jump testing it, which only copy
# or convert it.
PLUMBING = ("TO_BOOL", "COPY", "NOT_TAKEN", "NOP", "EXTENDED_ARG")

# The instructions that end a block, so the next starts one.
ENDS = (
    "RETURN_VALUE",
    "RAISE_VARARGS",
    "RERAISE",
    "JUMP_FORWARD",
    "JUMP_BACKWARD",
    "JUMP_BACKWARD_NO_INTERRUPT",
)

# The instructions Python fuses from two, the second a read of a local, which
# it places where the first came from.
FUSED = (
    "STORE_FAST_LOAD_FAST",
    "LOAD_FAST_LOAD_FAST",
    "LOAD_FAST_BORROW_LOAD_FAST_BORROW",
)

# What a jump's producer is when no node is where it says it came from: no
# leaf, with no parent.
NOWHERE = ast.Constant(
    None, lineno=0, col_offset=0, end_lineno=0, end_col_offset=0
)


@dataclass
class Table:
    """What each event in one code object means, by where it happens: left,
    {branch offset: actions}; right, {branch offset: (the offset it goes
    to, actions)}; marks, {instruction offset: actions}. Its entry is the
    name its function's start is counted by, None for a code object that is
    no function's. While its instructions are monitored too, Python 3.14
    reports a left branch from the NOT_TAKEN after its jump, and a loop's
    end from the POP_ITER after its END_FOR: left_aliases and right_aliases
    are {that offset: the branch's}."""

    left: dict = field(default_factory=dict)
    right: dict = field(default_factory=dict)
    left_aliases: dict = field(default_factory=dict)
    right_aliases: dict = field(default_factory=dict)
    marks: dict = field(default_factory=dict)
    entry: str | None = None


class _Reader:
    """What a jump's tested value means, for a file's source_map.Source:
    which node left it, and which leaves' outcomes, and which while's pass
    or end, its truth tells."""

    def __init__(self, source):
        """Reads jumps against source, with each name's reads, in the order
        written, for finding the read a fused instruction makes, and the
        while tests a branch tells, all but those Python compiles to none,
        whose inserted records count them."""
        self.source = source
        self.told_whiles = {
            at: name
            for at, name in source.whiles.items()
            if at not in source.fixed_whiles
        }
        self.reads = {}
        for node in sorted(
            (
                node
                for node in ast.walk(source.tree)
                if isinstance(node, ast.Name)
            ),
            key=span,
        ):
            self.reads.setdefault(node.id, []).append(node)

    def producer(self, ins, jump):
        """The node whose value instruction ins leaves for jump to test: the
        node where ins came from. An instruction that fuses a read into
        another is placed where the other came from. Its node is the read
        name's first node in what reads next after that, as _read_next
        gives it. It is NOWHERE for a name the source never reads, as one
        pytest's assert rewriting makes is, and for an instruction placed
        where no node is."""
        if ins.opname in FUSED:
            name = ins.argval[1]
            if name not in self.reads:
                return NOWHERE
            region = self._read_next(self.source.spans.get(_at(ins)), jump)
            return next(
                node for node in self.reads[name] if holds(region, span(node))
            )
        return self.source.spans.get(_at(ins), NOWHERE)

    def _read_next(self, first, jump):
        """Where the read fused with node first is: what is evaluated
        straight after first, as the read is the very next instruction.
        When first is a comprehension's target, that is its first filter,
        else its next loop's iterable, else its element, of a dict its key.
        Else it is where jump is: the expression it tests, which holds the
        read whose value it tests."""
        generator = self.source.parents.get(first)
        if not isinstance(generator, ast.comprehension):
            return _at(jump)
        comprehension = self.source.parents[generator]
        later = comprehension.generators[
            comprehension.generators.index(generator) + 1 :
        ]
        element = (
            comprehension.key
            if isinstance(comprehension, ast.DictComp)
            else comprehension.elt
        )
        return span(
            [*generator.ifs, *(each.iter for each in later), element][0]
        )

    def outcomes(self, node, opname, jumped, tested):
        """The actions, as _up gives them, of a jump named opname testing
        node's value, when it jumped or not: of node and each node holding
        it whose outcome that decides, up to one of tested. Those are the
        nodes whose value the next jump reached that way tests. A jump on
        None tests node is None."""
        parents = self.source.parents
        if opname in NONE_JUMPS:
            node = parents.get(node)
            if not isinstance(node, ast.Compare):
                return ()
            truth = (jumped == (opname == "POP_JUMP_IF_NONE")) == isinstance(
                node.ops[0], ast.Is
            )
        else:
            truth = jumped == (opname == "POP_JUMP_IF_TRUE")
        return tuple(self._up(node, truth, tested))

    def when_false(self, node, tested):
        """The actions, as _up gives them, of node's outcome false, up to
        one of tested: what a chained comparison's jump before its last
        tells when it jumps, as Python 3.14 compiles each of those to jump
        when false."""
        return tuple(self._up(node, False, tested))

    def values(self, node):
        """node and each node holding it whose value is node's, as _carries
        finds them: every node a jump testing node's value tests."""
        found = {node}
        parents = self.source.parents
        while _carries(parents.get(node), node):
            node = parents[node]
            found.add(node)
        return frozenset(found)

    def _up(self, node, truth, tested):
        """Outcome actions of node, given truth its outcome, as a leaf of
        any decision, unless inserted_records counts it, then of each node
        holding it whose outcome truth decides. For each of those that is a
        while's test a branch tells, they include, after its leaves', a pass
        of the while when true, its end when false, as rewrite mode's call
        around the test counts them. A holder in tested, eg a not whose
        value is kept, is decided by the next jump reached, which tests its
        value, so its outcome is not told here as well."""
        parents = self.source.parents
        if not manifest.wrapped(node, parents.get(node)):
            for shape, index in self.source.leaves.get(span(node), ()):
                yield Outcome(shape, index, truth)
        loop = self.told_whiles.get(span(node))
        if loop is not None:
            yield (Pass if truth else Exhausted)(loop)
        if parents.get(node) in tested:
            return
        for held in _held(parents.get(node), node, truth):
            yield from self._up(parents[node], held, tested)


def _carries(parent, node):
    """Whether parent's value is node's, which it holds: as a walrus does,
    as a conditional expression does an arm, and as an and or an or does
    its last operand."""
    match parent:
        case ast.NamedExpr():
            return True
        case ast.IfExp():
            return node is not parent.test
        case ast.BoolOp():
            return node is parent.values[-1]
        case _:
            return False


def _chosen(choice, node, truth):
    """The outcomes of choice, a conditional expression holding node whose
    outcome is truth, that truth decides: truth for an arm; for its test,
    the truth manifest.static_truth knows of the arm truth picks, none
    when it knows none."""
    if node is not choice.test:
        return (truth,)
    known = manifest.static_truth(choice.body if truth else choice.orelse)
    return () if known is None else (known,)


def _held(parent, node, truth):
    """The outcomes of parent, holding node whose outcome is truth, that
    truth decides. There is one for a not, a walrus, a conditional
    expression's arm, or an and's operand that is false or its last. There
    is one too for a conditional expression's test picking an arm whose
    truth manifest.static_truth knows, eg False in x if a else False,
    which Python compiles to no test. There is none for any other node,
    nor for any other parent."""
    match parent:
        case ast.UnaryOp(op=ast.Not()):
            return (not truth,)
        case ast.NamedExpr():
            return (truth,)
        case ast.IfExp():
            return _chosen(parent, node, truth)
        case ast.BoolOp():
            return (
                (truth,)
                if node is parent.values[-1]
                or truth == isinstance(parent.op, ast.Or)
                else ()
            )
        case _:
            return ()


def tables(code, source):
    """{code object: Table} for code, a covered file's module code, and
    each code object nested in it, source its source_map.Source."""
    codes = frames.tree(code)
    reader = _Reader(source)
    listed = {each: list(dis.get_instructions(each)) for each in codes}
    found = {
        each: Table(
            entry=source.entries.get((each.co_name, each.co_firstlineno))
        )
        for each in codes
    }
    for each in codes:
        _branches(found[each], listed[each], reader)
    for each in codes:
        scope = source.scopes.get(
            (each.co_name, each.co_firstlineno), source.tree
        )
        handlers = {
            entry.target for entry in dis.Bytecode(each).exception_entries
        }
        found[each].marks = _marks(listed[each], handlers, source, scope)
    return found


def _branches(table, instructions, reader):
    """Adds to table the actions of each branch in instructions: each block
    call's, then each jump's that tests a value whose outcome tells a
    leaf's, as reader reads it."""
    source = reader.source
    index = _positions(instructions)
    _block_branches(table, instructions, index, source)
    _for_branches(table, instructions, index, source)
    producers, copies = _producers(instructions, reader)
    not_taken = _not_taken(instructions)
    _jump_branches(
        table, instructions, reader, (producers, copies, not_taken), index
    )
    _not_taken_aliases(table, instructions, not_taken)


def _not_taken(instructions):
    """{position of each jump in instructions: position of its NOT_TAKEN},
    the instruction Python 3.14 places straight after every jump: where
    code goes on when the jump is not taken, and where it reports the
    jump's left branch from. A NOT_TAKEN after an instruction that is no
    jump, as an async for's END_SEND, is keyed by that instruction, which
    no jump's lookup asks for."""
    return {
        at - 1: at
        for at, ins in enumerate(instructions)
        if ins.opname == "NOT_TAKEN"
    }


def _block_branches(table, instructions, index, source):
    """Adds to table the actions of each block call's branches in
    instructions, index being {offset: position}, source its
    source_map.Source: its begin, each item of its loop and its test's
    answer."""
    blocks = {}
    for ins in instructions:
        if _at(ins) in source.blocks and ins.opname in (*JUMPS, "FOR_ITER"):
            blocks.setdefault(_at(ins), []).append(ins)
    for at, found in blocks.items():
        shape = source.blocks[at]
        for begin, loop, test in zip(*[iter(found)] * 3):
            stops_on = test.opname == "POP_JUMP_IF_TRUE"
            table.left[begin.offset], table.right[begin.offset] = (
                (Begin(shape),),
                (begin.argval, ()),
            )
            _loop(
                table, instructions, index, loop, (Item(shape),), (End(shape),)
            )
            table.left[test.offset] = (Answer(shape, not stops_on),)
            table.right[test.offset] = (
                test.argval,
                (Answer(shape, stops_on), End(shape)),
            )


def _for_branches(table, instructions, index, source):
    """Adds to table the actions of each for loop's FOR_ITER in
    instructions, index being {offset: position}, source its
    source_map.Source: a pass as it gives an item, the loop's end as it
    is exhausted."""
    for ins in instructions:
        if ins.opname == "FOR_ITER" and _at(ins) in source.fors:
            name = source.fors[_at(ins)]
            _loop(
                table,
                instructions,
                index,
                ins,
                (Pass(name),),
                (Exhausted(name),),
            )


def _producers(instructions, reader):
    """({position: node}, {position: copied}) of each jump in instructions.
    They give the node, as reader reads it, whose value it tests, found
    past the plumbing before it, and whether that value is copied before
    the jump tests it."""
    producers = {}
    copies = {}
    for at, ins in enumerate(instructions):
        if ins.opname in JUMPS:
            back = at - 1
            while instructions[back].opname in PLUMBING:
                back -= 1
            producers[at] = reader.producer(instructions[back], ins)
            copies[at] = "COPY" in [
                each.opname for each in instructions[back + 1 : at]
            ]
    return producers, copies


def _jump_branches(table, instructions, reader, produced, index):
    """Adds to table the actions of each jump of produced, (producers,
    copies) as _producers gives them then not_taken as _not_taken does, in
    instructions, index {offset: position}. They are the outcomes, as
    reader reads them, of its node either way, when it tells any. Each way
    tells them
    up to a node whose value the next jump it reaches tests, which tells
    that node's outcome itself. A jump that is not its node's final test
    is a chained comparison's before its last. Python 3.14 compiles each
    to jump when false, so only its jumped side decides, and not when its
    value is copied, kept for a later test to decide on."""
    producers, copies, not_taken = produced

    def later(runs_on):
        """The nodes whose value the next jump running on from runs_on
        tests, as _next_values gives them."""
        return _next_values(instructions, index, producers, runs_on, reader)

    for at, node in producers.items():
        ins = instructions[at]
        runs_on, jumped = not_taken[at], later(index[ins.argval])
        if _final(instructions, index, producers, at, runs_on):
            left, right = (
                reader.outcomes(node, ins.opname, False, later(runs_on)),
                reader.outcomes(node, ins.opname, True, jumped),
            )
        else:
            left, right = (
                (),
                () if copies[at] else reader.when_false(node, jumped),
            )
        if left or right:
            table.left[ins.offset], table.right[ins.offset] = (
                left,
                (ins.argval, right),
            )


def _not_taken_aliases(table, instructions, not_taken):
    """Adds to table's left aliases the NOT_TAKEN, as not_taken gives it,
    of each jump in instructions that table has a left action for, as the
    event a left branch fires at."""
    for jump, after in not_taken.items():
        if instructions[jump].offset in table.left:
            table.left_aliases[instructions[after].offset] = instructions[
                jump
            ].offset


def _final(instructions, index, producers, at, runs_on):
    """Whether the jump at position at in instructions is its node's last
    test in that evaluation of it. It is when, running on from runs_on, its
    NOT_TAKEN, where it goes without jumping, it reaches no other jump
    testing the same node before a jump testing another, a backward jump
    or an instruction leaving the code. Python 3.14 places a chained
    comparison's cleanup straight before where its forward jump goes, so
    running on past that jump reaches the same next test as taking it
    would. producers is {jump's position: the node it tests}. A chained
    comparison's tests but its last run on to its next. Each copy that
    Python compiles of a block, eg a finally's for each way out of its try,
    ends before another starts, so each copy's test of a node is that
    copy's last."""
    stop = _run_on(instructions, index, runs_on)
    if instructions[stop].opname in JUMPS:
        return producers.get(stop) is not producers[at]
    return True


def _run_on(instructions, index, runs_on):
    """The position in instructions, index {offset: position}, where
    running on from runs_on first reaches a jump, a backward jump or an
    instruction leaving the code. At a forward jump, running on goes where
    the jump goes, as the code does."""
    position = runs_on
    while instructions[position].opname not in (*JUMPS, *PASSED):
        ins = instructions[position]
        position = (
            index[ins.argval] if ins.opname == "JUMP_FORWARD" else position + 1
        )
    return position


def _next_values(instructions, index, producers, runs_on, reader):
    """The nodes, as reader's values gives them, whose value the jump that
    running on from runs_on in instructions, index {offset: position},
    reaches next tests, producers {jump's position: the node it tests}.
    There are none when it meets a backward jump or leaves the code first,
    as no later test there decides any."""
    stop = _run_on(instructions, index, runs_on)
    if instructions[stop].opname in JUMPS:
        return reader.values(producers[stop])
    return frozenset()


def _loop(table, instructions, index, loop, given, done):
    """Adds to table the actions of loop, a FOR_ITER among instructions,
    index being {offset: position}: given, as it gives an item, and done,
    as it is exhausted. Exhausted, it goes to its END_FOR, then its
    POP_ITER, which Python 3.14 reports that branch from."""
    pop_iter = instructions[index[loop.argval] + 1]
    table.left[loop.offset] = given
    table.right[loop.offset] = (pop_iter.offset + 2, done)
    table.right_aliases[pop_iter.offset] = loop.offset


def _marks(instructions, handlers, source, scope):
    """{offset: actions} marking instructions of the code of scope: where
    each match starts trying its cases, each case is reached, and the match
    is left with no case taken; and where each counted statement starts.
    handlers are the offsets where the code's exception handlers start."""
    marking = _Marking(instructions, handlers)
    for match, shape, patterns in source.matches:
        if source.scope(match) is scope:
            _match_marks(marking, match, shape, patterns)
    for statement, action in source.marks:
        if source.scope(statement) is scope:
            marking.each_copy(span(statement), span(statement), action)
    return marking.found()


def _match_marks(marking, match, shape, patterns):
    """Adds to marking the marks of match, the decision of shape, patterns
    its cases' pattern leaf indexes. It marks where each copy of its first
    pattern starts, as _Marking.each_copy finds them, as Python compiles a
    copy of a match in a finally for each way out of its try. It marks
    where each case's guard, or its body when it has none, starts, matching
    its pattern. When the match can be left open, as manifest.left_open
    says, it marks where each of its last pattern's failures goes, as
    _failures finds them."""
    first_pattern = span(match.cases[0].pattern)
    marking.each_copy(first_pattern, first_pattern, Opened(shape))
    for case, pattern in zip(match.cases, patterns):
        before = patterns[: patterns.index(pattern)]
        marking.each_copy(
            span(_case_start(case)),
            _case_span(case),
            Matched(shape, pattern, before),
        )
    if manifest.left_open(match):
        for offset in sorted(_failures(marking.instructions, match)):
            marking.add(offset, Unmatched(shape, patterns))


# The jumps that always jump, so code goes on at their target; and the
# instructions that end a block by leaving its code altogether.
ALWAYS = ("JUMP_FORWARD", "JUMP_BACKWARD", "JUMP_BACKWARD_NO_INTERRUPT")
LEAVES = tuple(name for name in ENDS if name not in ALWAYS)

# The instructions code running on from a jump never comes back from to the
# same evaluation: those leaving the code, and the backward jumps, each
# starting a loop's next pass.
PASSED = (*LEAVES, "JUMP_BACKWARD", "JUMP_BACKWARD_NO_INTERRUPT")


def _failures(instructions, match):
    """The offsets where match's last pattern goes when it fails: each
    successor, its target or its NOT_TAKEN, of each test of that
    pattern, a jump, that _fails. Python may jump into the case when the
    pattern matches and go on when it fails, as it does for the only case
    of a match ending a loop's body, or the other way round. So which
    successor fails is found by where each leads, not by which it is."""
    last = match.cases[-1]
    pattern = span(last.pattern)
    case = _case_span(last)
    index = _positions(instructions)
    not_taken = _not_taken(instructions)
    tests = [
        at
        for at, ins in enumerate(instructions)
        if ins.opname in JUMPS and holds(pattern, _at(ins))
    ]
    successors = {
        offset
        for at in tests
        for offset in (
            instructions[at].jump_target,
            instructions[not_taken[at]].offset,
        )
    }
    return {
        offset
        for offset in successors
        if _fails(
            instructions, index, index[offset], (pattern, case, span(match))
        )
    }


def _case_start(case):
    """The node that case runs first once its pattern matches: its guard,
    or its body's first statement when it has none."""
    return case.guard if case.guard is not None else case.body[0]


def _case_span(case):
    """The span of what case runs once its pattern matches: from where it
    starts, as _case_start gives it, to its body's end."""
    start = _case_start(case)
    return (
        start.lineno,
        start.col_offset,
        case.body[-1].end_lineno,
        case.body[-1].end_col_offset,
    )


def _fails(instructions, index, at, spans):
    """True when the code from the instruction at position at, run on
    through always-jumps, leaves match, or leaves its code, before it
    reaches the case, or another test of the pattern, as an or-pattern's
    next alternative is. spans is (pattern, case, match): the spans of the
    last pattern, of its case's guard and body, and of the match. Code
    going on from a test always reaches one or the other, so this ends."""
    pattern, case, whole = spans
    while True:
        ins = instructions[at]
        where = _at(ins)
        if holds(case, where) or (
            holds(pattern, where) and ins.opname in JUMPS
        ):
            return False
        if not holds(whole, where) or ins.opname in LEAVES:
            return True
        at = index[ins.jump_target] if ins.opname in ALWAYS else at + 1


class _Marking:
    """The marks of one code object as they are found: the actions at each
    offset of its instructions, handlers being the offsets where its
    exception handlers start."""

    def __init__(self, instructions, handlers):
        """A marking of instructions with no mark yet, knowing which of
        them reach which, as _reaching has it, for every mark to come."""
        self.instructions = instructions
        self.handlers = handlers
        self.reaching = _reaching(instructions)
        self.actions = {}

    def add(self, offset, action):
        """Adds action to those at offset, after any added before."""
        self.actions.setdefault(offset, []).append(action)

    def each_copy(self, first, whole, action):
        """Adds action where each copy of the code of the span whole starts:
        Python copies a small block, eg a case's body or a return, to each
        place that reaches it, back to back or apart. A copy starts where
        code outside whole enters it, by going on from an instruction that
        ends no block, or by a jump. It starts at an instruction from the
        same place as the first within first, the part of whole that runs
        first, though Python may pick another form of the instruction for
        each copy. It adds none where an exception handler starts, which
        runs only on a raise. A code object's first instruction, its RESUME
        or set-up, is placed at its def, outside every body, so no copy
        starts there. It adds none for code Python compiles to no
        instruction, eg a global."""
        entered = _entered(self.instructions, self.reaching, whole)
        opening = _opening(self.instructions, first)
        for offset in sorted((entered & opening) - self.handlers):
            self.add(offset, action)

    def found(self):
        """{offset: (action, ...)} of every mark added, in the order added."""
        return {offset: tuple(each) for offset, each in self.actions.items()}


def _entered(instructions, reaching, whole):
    """The offsets at which code outside the span whole enters it: by going
    on from an instruction that ends no block, or by a jump from outside,
    as _inside tells them apart, reaching being instructions' _reaching."""
    inside = _inside(instructions, reaching, whole)
    went_on = {
        ins.offset
        for (before, was_inside), (ins, now) in pairwise(
            zip(instructions, inside)
        )
        if now and not was_inside and before.opname not in ENDS
    }
    jumped = {
        ins.jump_target
        for ins, now in zip(instructions, inside)
        if ins.jump_target is not None and not now
    }
    return went_on | jumped


def _inside(instructions, reaching, whole):
    """[whether each of instructions is part of the code of the span
    whole], reaching being instructions' _reaching. One with a place is
    when whole holds its place. One with no place is part of what reaches
    it: it is inside when every instruction reaching it has a place whole
    holds. Python gives no place to a jump that it adds where two ways
    meet, for one. One that no jump and no going on reaches is reached by
    a raise, from wherever it was raised, so it is outside."""
    placed = {
        at for at, ins in enumerate(instructions) if holds(whole, _at(ins))
    }
    return [
        at in placed
        if _at(ins) is not None
        else bool(reaching[at]) and reaching[at].issubset(placed)
        for at, ins in enumerate(instructions)
    ]


def _reaching(instructions):
    """{position: the set of positions of instructions that reach the one
    there}, for each of instructions: by going on from it, when it ends no
    block, or by jumping to it. Python ends a code object's instructions
    with one that ends a block, so going on never runs past the last."""
    position = _positions(instructions)
    reaching = {at: set() for at in range(len(instructions))}
    for at, ins in enumerate(instructions):
        if ins.jump_target is not None:
            reaching[position[ins.jump_target]].add(at)
        if ins.opname not in ENDS:
            reaching[at + 1].add(at)
    return reaching


def _positions(instructions):
    """{offset: position} of each of instructions, for going from where a
    jump goes to the instruction there."""
    return {ins.offset: at for at, ins in enumerate(instructions)}


def _opening(instructions, first):
    """The offsets of every instruction from the same place as the first
    one within the span first; none when no instruction is within it, as
    for code Python compiles to no instruction, eg a global."""
    openings = [_at(ins) for ins in instructions if holds(first, _at(ins))]
    if not openings:
        return set()
    return {ins.offset for ins in instructions if _at(ins) == openings[0]}


def _at(ins):
    """Where the code of instruction ins came from, as span gives it; None
    when Python gives it no whole place, as for a try's cleanup or a
    generator's set-up."""
    at = ins.positions
    parts = (at.lineno, at.col_offset, at.end_lineno, at.end_col_offset)
    return None if None in parts else parts
