# What a run reports

- [Decisions](#decisions)
- [Methods](#methods)
- [Reporters](#reporters)

As the process exits (or, under the pytest plugin, as pytest finishes):

- `path_coverage.json` is written to `coverage_dir`, listing every
  covered file under `files`, with the sha256 of its text. The source report,
  `path_coverage.source.json`, is not: the `path_coverage_source`
  command writes it from the saved run, after the run. Each has a JSON
  Schema, with examples, in
  [path-coverage/schemas](https://github.com/path-coverage/schemas#path_coveragejson).
- `gaps` prints one line per decision path never taken, in manifest order,
  naming the outcome of each leaf on it:

```text
src/kata.py:3:11 path never taken: `ok(id)` true, `new(id)` false
src/kata.py:4:11 never reached
```

## Decisions

A decision is named by the `path:line:column` where it starts: the path relative
to `root`, the line 1-based, the column 0-based, in characters, as an editor
shows it. A decision in a covered file the run never imported is still
reported, as `never reached`.

A path is the outcome of each leaf one evaluation of the decision reached, in
order; a leaf that short-circuiting skipped is not on it. Each leaf is quoted
as a Markdown code span, on one line, its fence one backtick longer than any
run of backticks inside it.

A decision is an outermost condition. Its leaves are numbered across the whole
of it, nested conditions included:

```python
ok(id) and new(id) and len(id) == 6       # one `and` decision, leaves 0 1 2
ok(id) and (new(id) or len(id) == 6)      # an `or` nested in an `and` decision, 0 1 2
ok(id) and new(id) or len(id) == 6        # an `and` nested in an `or` decision, 0 1 2
any(k and k.ok for k in ids) and ok(id)   # three decisions: the and, the any, and k and k.ok
"ok" if ok(id) else "no"                  # a conditional expression decision, its predicate leaf 0
new(id) or big(id) if ok(id) else "no"    # one decision: predicate 0, then arm 1 2
[u for u in us if ok(u) and new(u)]       # a filter decision, named at its if: 0 1
```

A conditional expression is a decision even when its predicate is a single
leaf. Its predicate's leaves come first, as it is evaluated first. An arm
holding an `and`, an `or` or a conditional expression is part of its decision,
its leaves numbered after the predicate's, so the decision's paths run through
whichever arm the predicate picks. Any other arm is not part of it, though a
condition inside it is a decision of its own.

An `if` statement is a decision too, even when its predicate is a single leaf,
named at its keyword: its predicate nests in it, an `and` there being no
decision of its own, and its arms are plain, as they are statements. An `elif`
is a decision of its own, named at its keyword.

A comprehension's filter is a decision too, named at its `if` keyword. Its test
nests in it, as an `if` statement's predicate does. True keeps the item and
false drops it.

A `match` statement is a decision, named at its keyword. Each case's pattern is
a leaf, true when it matches. A guard is reached only when its pattern
matches, and its leaves follow the pattern's. A later case is reached only
when no earlier case was taken. When no case is taken, every pattern
reached is false, and that is a path of its own. A last case with no guard
whose pattern Python finds irrefutable, eg `_`, a bare name, `_ as size` or
`2 | _`, matches anything, so no path ends with nothing matched; a guarded
one, eg `case _ if big:`, does not.

```python
match order.kind:
    case "gold" if order.big:   # leaf 0 the pattern, leaf 1 the guard
        return 1
    case "silver":              # leaf 2
        return 2
```

A call of `any` or `all` with a generator is a decision, named where the call
starts. Its first leaf is how many items the generator gave: 0, 1 or 2+.
Its second is the generator's last answer, where the call stopped. So
`any(o.late for o in orders)` has five paths. With 0 items there is no
answer. With 1 item or with 2+, the last answer is true on one path and
false on the other. Nothing else is evaluated, not even `len(orders)`.

A module can bind `any` or `all` itself, eg with `from flags import any`.
A call of a name the module binds is a leaf only, as it may not be the
builtin. So is `any(flags)`, whose items have no answer to note.

A leaf whose form allows one outcome only needs only to be evaluated: a path
needing its other outcome is impossible, not a gap. `None`, `False`, `0`,
`''` and empty displays (`[]`, `{}`, `()`) can only be falsy; other
literals, displays holding an item that is not an unpacking (`[None]`, but
not `[*xs]`), lambdas, and f-strings holding literal text can only be
truthy. Calls and names are left open, even `Config()` or `DEFAULT`, since a
class can define `__bool__` or `__len__` and a constant can hold an empty
value; reporting a gap that cannot be closed is the lesser error than hiding
one that can.

```python
tags = record.get("tags") or []   # leaf 1: never evaluated, or no gap
```

## Methods

Each function has a flow, named by the `path:line:column` of its `def`,
with a row for each statement that shapes its paths: each decision, and
each `return` or `raise`, which ends a path. Any other statement, eg
`x = 1`, runs exactly when what holds it does, so is no row. A nested
`def` has a flow of its own, as its body runs only when called. A
decision's row counts its paths; a `return` or `raise` row is one path,
taken when it is reached. A function's total adds up its rows. A file's
decisions outside every function get a flow for each span of their
lines.

The JSON report's `flows` hold each flow's rows, its `ways` and its
`calls`, and its `tree` says how those rows nest.

## Reporters

- `gaps` prints the gap lines, as above.
- `ways` prints, for each function with a path through it that no run
  took, the choices a test must make to take each one, every leaf by its
  source text; a loop is named by its line and how many items it ran:

```text
src/fee.py:5 fee() has 2 untested paths.
Add tests that take each of these paths:
  1. line 8 `user.member` true, `order.paid` false, then line 10 `order.big` true
  2. line 8 `user.member` false, then line 10 `order.big` true
```

  Every run writes these lines to `path_coverage.ways.txt` in the
  coverage dir, whichever reporters print, so a later check can show them.

- `summary` prints the totals, as coverage tools print theirs; a total
  with no path possible shows `(-)`:

```text
Paths alone: 41 / 52 (78.85%)
Paths combined: 90 / 116 (77.59%)
```

  With groups configured, each group is a heading with its own totals
  indented under it, and there is no total over every group.

- `post` sends the JSON report to the collector, never through a proxy,
  and gives up in silence on a collector it cannot reach within a second,
  so the run's own output and exit status stay as they are.
