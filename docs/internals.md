# Internals

- [How it works](#how-it-works)
- [Constraints](#constraints)

## How it works

A meta path finder, placed first on `sys.meta_path`, hands each covered
module to a loader that parses its source and wraps each leaf no branch
tells (`inserted_records.py`, `manifest.wrapped` deciding which) in a call
that counts its outcome and returns it unchanged:

```python
x = p or q
# compiles as
x = p or __path_coverage__(1, q)
```

Those leaves are: the last operand of every `and`/`or`, which no branch
tests when its value is used, as here, in an f-string or as a call's
argument; a leaf whose form fixes its outcome, eg `0`, which Python
compiles to no test; and a leaf that is a conditional expression, whose
literal arm Python compiles to no test, eg `if a if b else True`. A
`while` test whose form fixes its truth, a constant or a `not` of one,
eg `while True:`, Python compiles to no test too (`manifest.fixed_test`
decides which), so its call counts each pass of the loop, and its end.
Nothing else in the tree changes, each inserted node takes the location
of the node it wraps,
and the loader neither reads nor writes the bytecode cache. Every other
leaf's outcome comes from `sys.monitoring` (`monitor.py`), one source per
leaf: the module's code objects, nested functions, lambdas and generators
included, have their own events turned on, and no other code has any.

Before a covered module runs, `code_map.py` maps each of its code objects
once, from where Python says each instruction came from
(`co_positions`) and the file's own parse:

- each branch, left or right, gives the outcome of the leaf whose value
  its jump tests, and of each leaf holding it whose outcome that decides,
  eg an `if` whose predicate is an `and`; a chained comparison whose
  value an `and`/`or` tests again gives its outcome only there; and a
  branch that decides a `while` test gives a pass of the loop when true,
  its end when false;
- an instruction marks where a `match` starts trying its cases, where a
  case's guard or body starts (its pattern matched), and where the match is
  left with no case taken; and where each return or raise starts; each at
  every copy Python makes of a small block, eg a body that only returns;
- a function's start counts its entry.

`any` and `all` of a generator Python 3.14 runs in the caller: its check
that `any` is the builtin begins the evaluation, its loop gives each item
and its end, and its test of each answer ends it when the answer decides.

Each callback looks up what its event means and logs it, by the id of the
frame it happened in; an event that means nothing is disabled where it
happened. `evaluations.py` rebuilds each evaluation from the log, in
order, keeping each frame's evaluation of a decision apart, so a leaf
that calls the function holding the decision, or a generator resumed in
another thread, does not mix two evaluations. An evaluation is complete
when its outcomes are one of the decision's possible paths, as the
manifest gives them.

That is monitoring mode, the default. In rewrite mode (`events="rewrite"`,
or `PATH_COVERAGE_EVENTS=rewrite`) nothing is monitored: every event comes
from a record `inserted_records.py` inserts into the parse (`rewrite.py`),
so none depends on how Python compiles the code. Both modes count every
decision's paths, every statement's runs and every call's ways the same,
which the property tests check; the report names its mode.

## Constraints

- CPython 3.14 or later (`sys.monitoring`'s `BRANCH_LEFT` and
  `BRANCH_RIGHT` events, and how 3.14 compiles `any` and `all`).
- A module imported before `start` is not measured, and nor is the
  script run as `__main__`; all their decisions show as `never reached`.
- A wrapped leaf whose value is used, not only its truth, has its truth
  taken once more by the call around it, so a leaf whose `__bool__` has
  side effects, is costly, or can change between calls sees it called
  more often. In monitoring mode that is the last operand of an
  `and`/`or`; in rewrite mode, where every leaf is wrapped, it is any
  operand of an `and`/`or` whose value is used, eg `flag` in
  `return flag or 0`, or in `any(flag or 0 for flag in flags)`. A leaf
  whose truth alone is used, eg the test of an `if`, has its truth taken
  as often as plain Python takes it.
- Python 3.14 drops an instruction event at the start of a line once
  another tool, eg coverage.py, disables its own line event there, so
  path_coverage keeps its line event on every line it marks an
  instruction on, deciding by the line alone.
- Counts are kept per process; the at-exit report does not run on
  `os._exit` or an uncaught signal.
