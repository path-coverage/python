"""Rebuilds each evaluation of a decision from what sys.monitoring saw of it,
in the order it happened: the outcome of each leaf a branch tested, or a
call around an and/or's last operand counted, each case a match reached,
and each item a block call was given. Events of evaluations of
the same decision in different frames, as a leaf calling the function
holding it makes, can interleave, so each evaluation under way is kept by
its frame."""

from dataclasses import dataclass

from .kinds.block import ITEMS
from . import tally
from .tally import NO_TEST, Tally
from .walk import Walk

# How many events the log holds before they are rebuilt.
LIMIT = 100_000

# How many sequences of a finished call's events an Evaluations keeps the
# counts of at once; past that it forgets them all, so a run whose calls
# take ever new sequences holds only so many.
REMEMBERED = 10_000

# The count each outcome of a leaf adds to. Only True and False are
# outcomes, so a lost outcome fails loudly instead of counting as false.
_COUNTED = {True: "truthy", False: "falsy"}


class Shape:
    """What rebuilding needs of one decision: its name, and its possible
    paths, as decision_paths.possible gives them."""

    def __init__(self, name, possible):
        """The shape of the decision named name, with possible its paths."""
        self.name = name
        self.possible = frozenset(map(tuple, possible))
        self.size = len(possible[0])
        self.partial = _partial(self.possible)


def _partial(possible):
    """The outcomes so far of every evaluation under way along one of
    possible's paths, a leaf still to be reached. Leaves are reached in
    index order. Example: `a and b` gives {(None, None), (True, None)}."""
    partial = set()
    for path in possible:
        so_far = [None] * len(path)
        for index in (
            index for index, outcome in enumerate(path) if outcome is not None
        ):
            partial.add(tuple(so_far))
            so_far[index] = path[index]
    return partial


class Evaluations:
    """The counts that the reports carry, each a Tally by the test that made
    it: test is the one under way, NO_TEST outside every test. counts,
    {(decision, leaf index): {"truthy": Tally, "falsy": Tally}}, counts
    every leaf reached; decision_paths, {decision: {path: Tally}}, every
    evaluation completed; reached, {name: Tally}, every statement reached.
    ways, {function's entry: {way: Tally}}, counts each way, the steps one
    call took, in order, each a decision's (name, path) or a statement's
    (name,).
    Events are logged as they happen, as (frame, actions), and rebuilt
    into these counts by flush. A frame is the key of the code running,
    the ids of its frame and of its code. Two runs therefore share one
    only when they are one call, or a new call of the same function whose
    frame reuses a finished one's id, which enters before anything else."""

    def __init__(self, limit=LIMIT, remembered=REMEMBERED):
        """Starts with nothing counted; the log is rebuilt once it holds
        limit events, outside every test. The counts of up to remembered
        sequences of a finished call's events are kept at once."""
        self.test = NO_TEST
        self.remembered = remembered
        self._effects = {}
        self.counts = {}
        self.decision_paths = {}
        self.reached = {}
        self.ways = {}
        self.loops = {}
        self.repeats = {}
        self.log = []
        self.limit = limit
        self._open = {}
        self._blocks = {}
        self._walking = {}
        self._parked = {}

    def note(self, frame, actions):
        """Logs actions, seen in the code run keyed frame; rebuilds the log
        once it is full."""
        self.log.append((frame, actions))
        if len(self.log) >= self.limit:
            self.flush()

    def switch(self, test):
        """Counts from now on under test, a test's id, or NO_TEST: first
        closes, so everything the test before made counts under it."""
        self.close()
        self.test = test

    def flush(self):
        """Applies every logged action, emptying the log, counting just as
        applying each in the order logged does; every call under way stays
        under way."""
        self._flushed(closing=False)

    def close(self):
        """Applies every logged action, then ends every way still under
        way, as a test or the run is over, counting each in ways."""
        self._flushed(closing=True)
        for frame in list(self._walking):
            self._walked(frame)

    def _flushed(self, closing):
        """Applies every logged action and empties the log. The counts come
        out just as applying each in the order logged would give them, and
        when closing, every way is ended too.
        A frame's events are its calls', each starting with its entry,
        after any of a call under way before the log began, which are
        applied in place. A call's entry ends the way of the call before it
        in its frame and drops all that call left open. So every call
        another follows in its frame is finished, and counts alike wherever
        it is applied. When closing, so is each frame's last call, as its
        way is ended too. Those calls, often one repeated many times in one
        test, are applied once for each sequence of events, apart from
        every frame, counted times over, as often as the log holds it. A
        last call applied so still leaves what it left open in its frame,
        kept for any later events of that call, as a generator's."""
        log, self.log = self.log, []
        finished = _Finished()
        for frame, calls in _calls_by_frame(log).items():
            self._resumed(frame, calls[0])
            if len(calls) > 1:
                self._ended(frame)
                self._sorted(frame, calls[1:], closing, finished)
        self._parked.update(finished.left(self._replayed))

    def _resumed(self, frame, first):
        """Applies first, frame's events before any entry, of a call under
        way, in place, first opening again what that call left open when a
        closing flush applied it apart from its frame."""
        left = self._parked.pop(frame, None)
        if first:
            if left is not None:
                self._left_again(frame, left)
            self._applied(frame, first)

    def _sorted(self, frame, calls, closing, finished):
        """Counts each of calls, frame's calls after any under way, on
        finished, as each another follows is finished; its last too when
        closing, as its way is ended, else applies it in place, as it may
        go on."""
        for call in calls[:-1]:
            finished.add(call)
        if closing:
            finished.add_last(frame, calls[-1])
        else:
            self._applied(frame, calls[-1])

    def _applied(self, frame, call):
        """Applies each action of call, a list of events' actions, in
        frame, in order."""
        for actions in call:
            for action in actions:
                action.apply(self, frame)

    def _replayed(self, sequence, call, times):
        """Counts call, a finished call's events' actions, sequence the
        ids of them, as times calls, under the test under way; gives what
        it left open, as _ended does. One sequence of events always counts
        alike, so its counts are found once, by _effects_of, and kept for
        every later call of it, up to remembered sequences at once."""
        effects = self._effects.get(sequence)
        if effects is None:
            if len(self._effects) >= self.remembered:
                self._effects.clear()
            effects = self._effects[sequence] = self._effects_of(call)
        _, tallies, left = effects
        for counted, count in tallies:
            counted.add(self.test, count * times)
        return left

    def _effects_of(self, call):
        """(call, [(Tally, n)], left) of call, a finished call's events'
        actions: each Tally of this one's that one call of it counts in,
        and how often, and what it leaves open, as _ended gives it. They
        are found by applying it, apart from every frame, on an
        Evaluations of its own. Only Evaluations and its walks make or
        count a Tally of theirs, never replacing one, so each found stays
        the one counted. call is kept, so the ids its sequence is keyed by
        name no other objects."""
        apart = Evaluations()
        apart.loops, apart.repeats = self.loops, self.repeats
        apart._applied(_FINISHED, call)
        left = apart._ended(_FINISHED)
        tallies = []
        for at, sides in apart.counts.items():
            mine = self._counts_of(at)
            tallies.extend(
                (mine[side], counted.total)
                for side, counted in sides.items()
                if counted.by_test
            )
        tallies.extend(_tallies_in(self.reached, apart.reached))
        for name, paths in apart.decision_paths.items():
            mine = self.decision_paths.setdefault(name, {})
            tallies.extend(_tallies_in(mine, paths))
        for name, ways in apart.ways.items():
            tallies.extend(_tallies_in(self.ways.setdefault(name, {}), ways))
        return call, tallies, left

    def _ended(self, frame):
        """Ends the call under way in frame, as a new call's entry does:
        counts its way, and takes out every evaluation and block call it
        left open, giving them, ({shape: outcomes}, {shape: [items,
        answer]}); None when it left none."""
        self._walked(frame)
        opened = self._open.pop(frame, None)
        blocks = self._blocks.pop(frame, None)
        if opened or blocks:
            return (opened or {}, blocks or {})
        return None

    def _left_again(self, frame, left):
        """Opens again in frame, each a copy, every evaluation and block
        call of left, as _ended gave them, as a call's later events go on
        with them."""
        opened, blocks = left
        self._open[frame] = {
            shape: list(each) for shape, each in opened.items()
        }
        self._blocks[frame] = {
            shape: list(each) for shape, each in blocks.items()
        }

    def outcome(self, frame, shape, index, outcome):
        """Notes outcome of leaf index of shape's evaluation in frame. A leaf
        already noted starts a new evaluation, the one before it never
        completed, as one that raised."""
        self._set(
            frame, shape, self._evaluation(frame, shape, index), index, outcome
        )

    def matched(self, frame, shape, pattern, earlier):
        """On a match's evaluation in frame, it notes its case's pattern,
        leaf index pattern, as matched, and each of earlier, the earlier
        cases' patterns, not yet matched, as not."""
        outcomes = self._evaluation(frame, shape, pattern)
        self._unreached(shape, outcomes, earlier)
        self._set(frame, shape, outcomes, pattern, True)

    def opened(self, frame, shape):
        """Starts a match's evaluation in frame, as it starts trying its
        cases, none matched yet."""
        self._keep_open(frame, shape, [None] * shape.size)

    def unmatched(self, frame, shape, patterns):
        """Notes each of patterns, a match's every case's pattern, not yet
        matched as not, as no case was taken, completing its evaluation in
        frame. Nothing when none is open, as when a case was taken and its
        body went on past the match."""
        outcomes = self._reopened(frame, shape)
        if outcomes is not None:
            self._unreached(shape, outcomes, patterns)
            self._settle(frame, shape, outcomes)

    def begin(self, frame, shape):
        """Starts an evaluation in frame of shape, a block call, given no
        items yet."""
        self._blocks.setdefault(frame, {})[shape] = [0, None]

    def item(self, frame, shape):
        """Counts one more item given to the block call in frame."""
        self._blocks[frame][shape][0] += 1

    def answer(self, frame, shape, outcome):
        """Notes outcome as the block call's answer for its latest item,
        counted as leaf 1's."""
        self._blocks[frame][shape][1] = outcome
        self._count(shape, 1, outcome)

    def end(self, frame, shape):
        """Completes the block call's evaluation in frame: its path is how
        many items it was given, 0, 1 or 2+, and its last answer; leaf 0
        counts true when there were any items."""
        items, answer = self._blocks[frame].pop(shape)
        self._count(shape, 0, items > 0)
        self._taken(frame, shape, (ITEMS[min(items, 2)], answer))

    def reach(self, name):
        """Counts a run of the statement named name."""
        tally.add(self.reached, name, self.test)

    def enter(self, frame, name):
        """Starts the way of a call of the function whose entry is named
        name, in frame, counting the entry as reached. A way still under
        way in a frame of that id ends first: CPython gives a new frame
        the id of one that has finished, and a new call always enters
        before anything else happens in it. Every evaluation and block
        call still open in frame is the finished call's, so it is dropped,
        as one that raised."""
        self._ended(frame)
        self._walking[frame] = Walk(
            name, self.ways, self.loops, self.repeats, self.test
        )
        self.reach(name)

    def ran(self, frame, name):
        """Counts a run of the statement named name, a step of the way
        under way in frame."""
        self.reach(name)
        self._step(frame, (name,))

    def passed(self, frame, loop):
        """Starts a pass of the loop named loop on the way under way in
        frame."""
        self._walk(frame, Walk.passed, loop)

    def exhausted(self, frame, loop):
        """Ends the loop named loop, its items all given, on the way under
        way in frame."""
        self._walk(frame, Walk.exhausted, loop)

    def _walked(self, frame):
        """Counts the way under way in frame, when there is one, as taken
        once more."""
        walk = self._walking.pop(frame, None)
        if walk is not None:
            walk.finish()

    def _step(self, frame, step):
        """Adds step to the way under way in frame."""
        self._walk(frame, Walk.step, step)

    def _walk(self, frame, move, argument):
        """Moves the way under way in frame by move, given argument;
        nothing in a frame no measured function entered, eg a module's top
        level."""
        walk = self._walking.get(frame)
        if walk is not None:
            move(walk, argument)

    def _evaluation(self, frame, shape, index):
        """The outcomes of shape's evaluation under way in frame, taken out
        of those open; a new evaluation's, none noted yet, when there is
        none, or its leaf index is already noted."""
        outcomes = self._reopened(frame, shape)
        if outcomes is None or outcomes[index] is not None:
            outcomes = [None] * shape.size
        return outcomes

    def _reopened(self, frame, shape):
        """The outcomes of shape's evaluation open in frame, taken out of
        those open; None when there is none."""
        opened = self._open.get(frame)
        return None if opened is None else opened.pop(shape, None)

    def _set(self, frame, shape, outcomes, index, outcome):
        """Notes outcome of leaf index on outcomes, counting it, then
        settles the evaluation."""
        outcomes[index] = outcome
        self._count(shape, index, outcome)
        self._settle(frame, shape, outcomes)

    def _settle(self, frame, shape, outcomes):
        """Counts outcomes' path when it is complete; else keeps it open
        in frame while it waits for a leaf; an evaluation no possible path
        agrees with is dropped."""
        path = tuple(outcomes)
        if path in shape.possible:
            self._taken(frame, shape, path)
        elif path in shape.partial:
            self._keep_open(frame, shape, outcomes)

    def _keep_open(self, frame, shape, outcomes):
        """Keeps outcomes as shape's evaluation open in frame, waiting for
        a leaf."""
        self._open.setdefault(frame, {})[shape] = outcomes

    def _unreached(self, shape, outcomes, patterns):
        """Notes each of patterns not yet matched on outcomes as not."""
        for index in patterns:
            if outcomes[index] is None:
                outcomes[index] = False
                self._count(shape, index, False)

    def _count(self, shape, index, outcome):
        """Counts outcome, True or False, of shape's leaf index; any other
        outcome, eg a lost one's None, raises KeyError."""
        self._counts_of((shape.name, index))[_COUNTED[outcome]].add(self.test)

    def _counts_of(self, at):
        """{"truthy": Tally, "falsy": Tally} of the leaf at, (decision's
        name, leaf index), made, both empty, on its first count."""
        counts = self.counts.get(at)
        if counts is None:
            counts = self.counts[at] = {"truthy": Tally(), "falsy": Tally()}
        return counts

    def _taken(self, frame, shape, path):
        """Counts one more evaluation of shape taking path, a step of the
        way under way in frame."""
        tally.add(
            self.decision_paths.setdefault(shape.name, {}), path, self.test
        )
        self._step(frame, (shape.name, path))


# The frame a finished call's events are applied in, counted apart from
# every frame's, whose keys are pairs of ids.
_FINISHED = object()


def _calls_by_frame(log):
    """{frame: calls} of log, (frame, actions) events, each frame's calls
    in order, each a list of its events' actions. A call starts with the
    event of its entry, its first action an Enter; a frame's first holds
    its events before any entry, often none, of a call under way. An
    event may have no actions, as a copy of a chained comparison's branch
    in a finally has, and starts nothing."""
    by_frame = {}
    for frame, actions in log:
        calls = by_frame.get(frame)
        if calls is None:
            calls = by_frame[frame] = [[]]
        if actions and type(actions[0]) is Enter:
            calls.append([actions])
        else:
            calls[-1].append(actions)
    return by_frame


def _tallies_in(mine, theirs):
    """[(Tally, n)] of theirs, {at: Tally}, each n its Tally's total, each
    Tally mine's at the same at, made when mine has none."""
    return [
        (tally.of(mine, at), counted.total) for at, counted in theirs.items()
    ]


class _Finished:
    """The finished calls of one flush, each a list of its events'
    actions, counted by the sequence of its events, each event's actions
    one object for every event of its kind and place: calls, {sequence:
    [call, times]}. lasts, {frame: sequence}, holds each frame's last
    call's, when a closing flush counts it."""

    def __init__(self):
        """No call counted yet."""
        self.calls = {}
        self.lasts = {}

    def add(self, call):
        """Counts call once more under its sequence; gives that sequence."""
        sequence = tuple(map(id, call))
        seen = self.calls.get(sequence)
        if seen is None:
            self.calls[sequence] = [call, 1]
        else:
            seen[1] += 1
        return sequence

    def add_last(self, frame, call):
        """Counts call, frame's last, noting it as frame's."""
        self.lasts[frame] = self.add(call)

    def left(self, replayed):
        """{frame: left} of each frame whose last call left something open,
        as Evaluations._ended gives it, once replayed(sequence, call,
        times) has counted each sequence and given what its call leaves."""
        left_by = {}
        for sequence, (call, times) in self.calls.items():
            left = replayed(sequence, call, times)
            if left is not None:
                left_by[sequence] = left
        return {
            frame: left_by[sequence]
            for frame, sequence in self.lasts.items()
            if sequence in left_by
        }


@dataclass(frozen=True)
class Outcome:
    """The outcome of leaf index of shape's decision, as a branch tells it,
    or as the call around an and/or's last operand does."""

    shape: Shape
    index: int
    outcome: bool

    def apply(self, evaluations, frame):
        """Notes the leaf's outcome on its evaluation in frame."""
        evaluations.outcome(frame, self.shape, self.index, self.outcome)


@dataclass(frozen=True)
class Matched:
    """A match's case reached, its pattern leaf index pattern, earlier the
    earlier cases' patterns."""

    shape: Shape
    pattern: int
    earlier: tuple

    def apply(self, evaluations, frame):
        """Notes the pattern matched, on the evaluation in frame."""
        evaluations.matched(frame, self.shape, self.pattern, self.earlier)


@dataclass(frozen=True)
class Opened:
    """A match starting to try its cases."""

    shape: Shape

    def apply(self, evaluations, frame):
        """Opens the match's evaluation in frame."""
        evaluations.opened(frame, self.shape)


@dataclass(frozen=True)
class Unmatched:
    """A match left with no case taken, patterns its cases' patterns."""

    shape: Shape
    patterns: tuple

    def apply(self, evaluations, frame):
        """Notes every pattern not yet matched as not, on the evaluation in
        frame."""
        evaluations.unmatched(frame, self.shape, self.patterns)


@dataclass(frozen=True)
class Begin:
    """A block call started, given no items yet."""

    shape: Shape

    def apply(self, evaluations, frame):
        """Starts the block call's evaluation in frame."""
        evaluations.begin(frame, self.shape)


@dataclass(frozen=True)
class Item:
    """A block call given one more item."""

    shape: Shape

    def apply(self, evaluations, frame):
        """Counts the item on the evaluation in frame."""
        evaluations.item(frame, self.shape)


@dataclass(frozen=True)
class Answer:
    """A block call's answer for its latest item."""

    shape: Shape
    outcome: bool

    def apply(self, evaluations, frame):
        """Notes the answer on the evaluation in frame."""
        evaluations.answer(frame, self.shape, self.outcome)


@dataclass(frozen=True)
class End:
    """A block call done."""

    shape: Shape

    def apply(self, evaluations, frame):
        """Completes the evaluation in frame."""
        evaluations.end(frame, self.shape)


@dataclass(frozen=True)
class Reach:
    """A run of the statement named name."""

    name: str

    def apply(self, evaluations, frame):
        """Counts the run, a step of the way under way in frame."""
        evaluations.ran(frame, self.name)


@dataclass(frozen=True)
class Count:
    """A run of the statement named name that is no row, so no step of any
    way."""

    name: str

    def apply(self, evaluations, frame):
        """Counts the run, for the test running it, leaving the way under
        way in frame as it was."""
        evaluations.reach(self.name)


@dataclass(frozen=True)
class Enter:
    """The entry of a call of the function whose entry is named name."""

    name: str

    def apply(self, evaluations, frame):
        """Starts the call's way in frame."""
        evaluations.enter(frame, self.name)


@dataclass(frozen=True)
class Pass:
    """A pass of the for loop named loop starting, given one more item."""

    loop: str

    def apply(self, evaluations, frame):
        """Starts the pass on the way under way in frame."""
        evaluations.passed(frame, self.loop)


@dataclass(frozen=True)
class Exhausted:
    """The for loop named loop ending, its items all given."""

    loop: str

    def apply(self, evaluations, frame):
        """Ends the loop on the way under way in frame."""
        evaluations.exhausted(frame, self.loop)
