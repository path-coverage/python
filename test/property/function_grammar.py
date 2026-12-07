"""Generates small Python functions from a grammar of the statements that
decide a function's paths or leave it, each written in a form path_coverage
measures: and, or, not, conditional expressions, walrus, lambda, f-strings,
starred items, chained comparisons, comprehension filters, any and all, if,
elif and else, and match with guards, wildcards, or-patterns and captures;
and, held, each of those first inside a while, a for, a try, or a try
with a finally, the finally holding one too.

Each leaf is a spy, a call of a fresh parameter, eg p0(), which the oracle
passes a callable logging its call and giving its value; or a fresh
parameter read as a name, eg p1; or a literal, eg 0, as path_coverage
treats a name and a literal apart from a call. A spy may be written over
two lines, a comment ending its first, as code is, so a leaf's text alone
is not always valid code. Every statement of run is
preceded by a call of its mark parameter, mark(n, t), which logs that
statement n is about to run with t's value, so the trace of a call is the
path it took. Calling a function on every combination of its parameters'
values takes every path it has. Seeded, so a seed always gives the same
function: the kind of each leaf is drawn from random numbers of its own, so
a seed's statements are those it gave before leaves had kinds."""

import ast
import random
import re
import textwrap

# The statements that leave the function.
LEAVES = ["return t", "raise Stop"]

# The predicates of an if or an elif.
CONDITIONS = {
    "leaf": "<leaf>",
    "and": "<leaf> and <leaf>",
    "or": "<leaf> or <leaf>",
    "not": "not (<leaf> and <leaf>)",
    "walrus": "(w := <leaf>) or <leaf>",
    "ternary": "<leaf> if <leaf> else <leaf>",
}

# The statements that hold no body, for any level.
FLAT = {
    "plain": "t += 1",
    "guarded": "if <leaf>: <leave>",
    "ternary": "t += 1 if <leaf> else 2",
    "values": "t += (<leaf> and 2) or 3",
    "walrus": "t += (w := <leaf>) or <leaf>",
    "lambda": "t += (lambda: <leaf> or <leaf>)()",
    "fstring": 't += len(f"{<leaf> or <leaf>}")',
    "starred": (
        "t += len([*([1] if <leaf> else []), *((<leaf> or ()) and [2])])"
    ),
    "chained": "t += (0 < t < 3) or <leaf>",
    "filter": "t += len([u for u in (<leaf>, <leaf>) if u and <leaf>])",
    "any": "t += any(u for u in (<leaf>, <leaf>))",
    "all": "t += all(u or <leaf> for u in (<leaf>,))",
}


def _two_cases(first, second):
    """The template of a match on a leaf with two cases, whose patterns are
    first and second, each case's body one statement."""
    return (
        "match <leaf>:\n"
        f"    case {first}:\n"
        "        <body>\n"
        f"    case {second}:\n"
        "        <body>"
    )


# The statements that hold bodies of their own, for the top level only, so a
# function nests at most one deep.
NESTING = {
    "if": "if <cond>:\n    <body>\nelse:\n    <body>",
    "elif": "if <cond>:\n    <body>\nelif <cond>:\n    <body>",
    "guard": _two_cases("True if <leaf>", "False"),
    "wildcard": _two_cases("True", "_"),
    "either": _two_cases("True", "2 | _"),
    "guarded wildcard": _two_cases("False", "_ if <leaf>"),
    "capture": _two_cases("False", "(s as w)"),
}

# A body's one statement: flat, or one that leaves, which ends the body, so
# no code follows it.
BODY = {**FLAT, "leave": "<leave>"}

# The statements a held function starts with: each holds statements whose
# first, one of NESTING, starts where they do, and runs them once. A raise of
# Stop in the try's is caught by its handler. A finally runs on each way out
# of its try, going on, returning or raising, and Python compiles a copy of
# it for each, so each of its NESTING statements runs in one of the copies.
HOLDERS = {
    "while": "while True:\n<held>\n    break",
    "for": "for h in (0,):\n<held>",
    "try": "try:\n<held>\nexcept Stop:\n    t -= 1",
    "finally": "try:\n<held>\nfinally:\n<closing>",
    "except finally": (
        "try:\n<held>\nexcept Stop:\n<closing>\nfinally:\n<closing>"
    ),
    "nested finally": (
        "try:\n"
        "    try:\n"
        "<deep>\n"
        "    finally:\n"
        "<deep_closing>\n"
        "except Stop:\n"
        "<closing>"
    ),
}

# The statements a finally, or a handler beside one, holds: each one leaf
# deciding it, as a finally runs on every way out of its try, so its leaves
# multiply the calls that take every path. One leaves only by a raise, as
# Python warns of a return in a finally, which swallows the raise it ends.
CLOSING = {
    "if": "if <leaf>:\n    t += 1",
    "else": "if <leaf>:\n    t += 1\nelse:\n    t -= 1",
    "ternary": "t += 1 if <leaf> else 2",
    "or": "t += <leaf> or 2",
    "chained": "t += (0 < t < 3) or <leaf>",
    "match": "match <leaf>:\n    case True:\n        t += 1",
    "raise": "if <leaf>:\n    raise Stop",
}

# The kinds of leaf, a spy twice as often as each other kind: a spy,
# written on one line or over two, a comment ending its first, a name or a
# literal.
KINDS = ("spy", "spy", "spy_over_lines", "name", "literal")

# The most parameters run has. Each test calls run on every combination of
# them, 2 ** leaves calls, so this bounds every test's work: 16384 calls.
MAX_LEAVES = 14

# The literals a leaf can be, each a number, so t stays one.
LITERALS = ("True", "False", "0", "1")

# A piece of a template, filled by the method of its name.
PIECE = re.compile(r"<(leaf|leave|cond|body|held|deep|closing|deep_closing)>")


class FunctionGrammar:
    """The function of one seed. Example: FunctionGrammar(7).source(), the
    function of seed 7. Once its source is made, leaves is how many
    parameters run has before mark, and spies which of them are called.
    Held, its first statement is one of HOLDERS."""

    def __init__(self, seed, held=False):
        """A grammar drawing from seed's random numbers, with no leaves yet,
        its function held or not."""
        self.random = random.Random(seed)
        self.kinds = random.Random(f"kinds of {seed}")
        self.leaves = 0
        self.spies = set()
        self.held = held

    def source(self):
        """The source of a module holding Stop, the error that its raises raise,
        and run, whose parameters are its leaves' then mark. Its run holds two
        top-level statements between t = 0 and its return of t, after one of
        HOLDERS when held, each statement preceded by its mark."""
        top = {**FLAT, **NESTING}
        holder = [self.statement(HOLDERS)] if self.held else []
        return _marked(
            self.snippet(
                "\n".join([*holder, *(self.statement(top) for _ in range(2))])
            )
        )

    def snippet(self, body):
        """The module whose run's parameters are the leaves so far and mark,
        its body between t = 0 and return t."""
        params = ", ".join(
            [*(f"p{index}" for index in range(self.leaves)), "mark"]
        )
        indented = textwrap.indent(body, "    ")
        return (
            "class Stop(Exception):\n"
            "    pass\n"
            "\n"
            "\n"
            f"def run({params}):\n"
            "    t = 0\n"
            f"{indented}\n"
            "    return t\n"
        )

    def statement(self, kinds):
        """One statement, its kind drawn from kinds, its pieces filled left
        to right, so its leaves are numbered in the order written."""
        template = self.random.choice(list(kinds.values()))
        return PIECE.sub(
            lambda found: getattr(self, f"_{found[1]}")(), template
        )

    def _leaf(self):
        """A fresh leaf, its kind drawn: a call of the next parameter, the
        next parameter, or a literal. Once run has MAX_LEAVES parameters, a
        leaf that would add one is a literal instead."""
        kind = self.kinds.choice(KINDS)
        if self.leaves == MAX_LEAVES and kind != "literal":
            return self._literal()
        else:
            return getattr(self, f"_{kind}")()

    def _spy(self):
        """A call of the next parameter, noted as a spy."""
        self.spies.add(self.leaves)
        return f"{self._name()}()"

    def _spy_over_lines(self):
        """A call of the next parameter, noted as a spy, written over two
        lines, a comment ending its first, eg p0(  # spy then ) on the
        next: a leaf whose text, read as one line, is no valid code."""
        self.spies.add(self.leaves)
        return f"{self._name()}(  # spy\n)"

    def _name(self):
        """The next parameter."""
        self.leaves += 1
        return f"p{self.leaves - 1}"

    def _literal(self):
        """A literal, drawn."""
        return self.kinds.choice(LITERALS)

    def _leave(self):
        """A statement that leaves the function."""
        return self.random.choice(LEAVES)

    def _cond(self):
        """A predicate of an if or an elif."""
        return self.statement(CONDITIONS)

    def _body(self):
        """The one statement of an arm or a case."""
        return self.statement(BODY)

    def _held(self):
        """The first statement a holder holds, one of NESTING, indented as
        its body."""
        return textwrap.indent(self.statement(NESTING), "    ")

    def _deep(self):
        """A statement as _held gives it, indented a level deeper, as the
        body of a try held in a try."""
        return textwrap.indent(self.statement(NESTING), "        ")

    def _closing(self):
        """The statement of a finally, or of a handler beside one, one of
        CLOSING, indented as its body."""
        return textwrap.indent(self.statement(CLOSING), "    ")

    def _deep_closing(self):
        """A statement as _closing gives it, indented a level deeper, as the
        finally of a try held in a try."""
        return textwrap.indent(self.statement(CLOSING), "        ")


def _marked(source):
    """source with each statement of run preceded by its mark, numbered in
    the order written. A mark goes on a line of its own at the statement's
    indent, or, for a statement sharing its line, eg the body of if p0():
    return t,
    before it on that line. The first, t = 0, comes before t is set, so its
    mark gives no t."""
    lines = source.splitlines(keepends=True)
    run = ast.parse(source).body[1]
    found = sorted(
        _statements(run.body, lines),
        key=lambda each: (each.lineno, each.col_offset),
    )
    for number, statement in reversed(list(enumerate(found))):
        line = lines[statement.lineno - 1]
        indent = len(line) - len(line.lstrip())
        mark = f"mark({number}, t)" if number else "mark(0)"
        if statement.col_offset == indent:
            lines.insert(statement.lineno - 1, f"{' ' * indent}{mark}\n")
        else:
            at = statement.col_offset
            lines[statement.lineno - 1] = f"{line[:at]}{mark}; {line[at:]}"
    return "".join(lines)


def _statements(body, lines):
    """Each statement in body, and in the bodies of each, at any depth, a
    case's, a handler's and a finally's included, but an elif, which no
    statement can precede, though its bodies' can."""
    for statement in body:
        if not lines[statement.lineno - 1][statement.col_offset :].startswith(
            "elif"
        ):
            yield statement
        parts = (
            *getattr(statement, "body", []),
            *getattr(statement, "orelse", []),
            *getattr(statement, "finalbody", []),
        )
        for part in parts:
            yield from _statements([part], lines)
        for case in (
            *getattr(statement, "cases", []),
            *getattr(statement, "handlers", []),
        ):
            yield from _statements(case.body, lines)
