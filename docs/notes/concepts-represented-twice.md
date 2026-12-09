# Concepts represented twice

A review, from 2026-12-09, of places where one concept has more than one
home. Each is a place two copies can drift apart. Not fixed yet.

## 1. Taking a decision name apart

`naming.py` says every name and place "is built and taken apart here,
from the right, so a path holding colons, eg C:/repo, reads one way
everywhere". `naming.path_of` takes a name's path that way.

`summary.path_of` takes the same path apart a second way, with its own
regular expression, `re.sub(r":\d+:\d+\Z", "", decision)`.
`console_summary.py` uses that copy to match a decision's file against a
group's globs, while `ways_report.py` uses `naming.path_of`.

The one concept, the path of a name, has two implementations.

## 2. The key an event is logged under

An event is logged under the key of the frame it happened in: the ids of
the frame and of its code. Each events mode builds that pair itself:

- `monitor._key`: `(id(frames.running({id(code)})), id(code))`
- `inserted_records._key`: `(id(frame), id(frame.f_code))`

`Evaluations` keys every way under way by this pair, so both modes must
build it the same way, yet nothing but care keeps them so.

## 3. The run's configuration

`_Config.__init__` sets `covered`, `coverage_dir`, `report`,
`collector` and `groups` from the settings. `kernel._config` then sets
`events`, `loops`, `max_paths` and `measured` on the object after it is
made. What a `_Config` holds is decided in two places, and a `_Config`
made by its constructor alone lacks fields every reader expects.

## 4. Routes (on branch routed-mutant-tests)

To keep a run that asks for no routes exactly as it was,
`RoutedEvaluations` copies two pieces of code rather than sharing them:

- `RoutedEvaluations.flush` repeats `Evaluations.flush`'s loop, adding
  only the frame each action runs in.
- `frames.on_stack` repeats `frames.running`'s walk up the stack, with
  a different test and answer.

Sharing either means changing the code every event runs through when
routes are off. That is a cost to weigh, not a reason to keep two
copies: the choice between them is still to be made.
