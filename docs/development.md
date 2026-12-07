# Development

`bin/test.sh` runs the tests with the python in the repo's `.venv`
(override with `PYTHON=...`), writing nothing into this repo but its
self-coverage report. The collector's tests bind local ports. Every make
target first makes the `.venv`, when there is none, and installs into it
what the checks need, as `pyproject.toml`'s extras list them, again
whenever `pyproject.toml` changes. To make it alone:

```
make venv
```

CI runs each check as a step of its own, each a make target, so a check
runs locally exactly as it does in CI:

- `make check_tests`: every test passes, with full line and branch
  coverage. It writes the report the next two read, so run it first.
- `make check_path_coverage`: every path is taken.
- `make check_max_paths`: no function has more than 16 paths.
- `make check_duplicate_code`: arid finds no duplicate code in `src/` or
  `test/`.
- `make check_docstrings`: every def and class has a docstring, and each
  is easy to read, as `bin/docstring_verdicts.py` judges it with spaCy.
- `make check_lint`: ruff finds no likely bug in `src/`, `test/` or
  `bin/`, by the rules `pyproject.toml`'s `[tool.ruff.lint]` selects:
  only those whose hits are almost always real bugs, never style.

Mutation testing is run locally, not in CI:

- `make check_mutants`: mutmut generates the mutants of `src/` into
  `mutants/`; `bin/plan_mutants.py` picks each mutant's tests, those
  that the report the last `make check_tests` wrote says reached the
  lines it changes, so run that first; and `bin/run_mutants.py` runs
  them. A mutant fails when it survives its tests, times out, as a
  timeout cannot tell a mutant that loops from tests that are slow, or
  no test reached it. The check fails on a failing mutant that `mutants_baseline.json`
  does not list, and on one it lists that is killed now, so the
  baseline names exactly the mutants that fail today. A mutant is
  named there by its file, its function and the lines it changes, not
  by its line number, so an edit elsewhere in the file leaves it named.
  Each mutant's result is written to disk as it ends, in a directory of
  the run's own under `mutants/runs`, so a run that dies loses only the
  mutants in flight, and `bin/run_mutants.py run mutants/plan.json
  --baseline mutants_baseline.json --resume <that directory>` runs only
  the others.

`make mutants_baseline` runs the mutants as `make check_mutants` does,
then writes every failing mutant to `mutants_baseline.json` instead of
checking against it. Run it after killing a baselined mutant, so the
baseline shrinks.

On each push to `main`, CI then runs `make publish_badges`, which writes
the README's path-coverage, max-paths, duplication and ruff badges from that
run's reports and force-pushes them as the `badges` branch.

Every run measures path_coverage's own `src/` and `test/` with
path_coverage. The code measured and the tool measuring are the same
package in one process, so `test/self_coverage.py`, a pytest plugin that
`bin/test.sh` loads with `-p` before any test module is imported, copies
`src/path_coverage` into a temporary dir as `path_coverage_self`, renaming
the name its wrapped operands call (`__path_coverage_self__`), and starts
the copy, with groups `code` (`src/**`) and `test` (`test/**`), skipping
`test/projects/**` and the files the suite leaves out. Each claims a
`sys.monitoring` tool id of its own, so the tests start and stop
`path_coverage` as they always do, its finder in front of the copy's while
they run. The copy's finder sits in front of pytest's assertion rewriting,
so the copy's loader rewrites a test module's asserts as pytest would,
after its own wrapping. Code that runs inside a monitoring callback is
never itself monitored, by the copy or by coverage.py, so the tests call
`monitor`'s callbacks directly.

The report is written to `reports/paths/` (gitignored). A full run, with
no arguments, ends by printing each group's totals:

```text
code:
  Paths alone: 1223 / 1223 (100.00%)
  Paths combined: 1765 / 1765 (100.00%)
test:
  Paths alone: 49 / 49 (100.00%)
  Paths combined: 116 / 116 (100.00%)
```

`test/suites.py` is the one place that says which test files a suite
runs and measures, and whether its coverage is checked:

- `core`, every test but the generated ones in `test/property`, neither
  run nor measured (`make test_core`): whether the hand-written tests
  alone reach full coverage.
- `property`, the generated tests alone (`bin/test.sh --suite property`),
  whose coverage, of only part of the code, is not checked.
- `all`, every test, measured (`bin/test.sh --suite all`), and what any
  run given pytest arguments runs, eg `make test tids=5be7c0`.

A full run (`make test`, or `bin/test.sh` with no arguments) runs `core`,
then `property`.

`test/property` generates small functions from a seeded grammar, each
leaf a spy (a call of a parameter, `p0()`), a parameter read as a name, or
a literal, each statement preceded by `mark(n, t)`. Called with spies on
every combination of its leaves' values, each logs its leaves and
statements as they run: the trace is the path the call took. The tests
check that each function under path coverage returns or raises, and
traces, exactly as compiled plainly; that the paths of each decision, as
the oracle (`test/property/oracle.py`) derives them from the traces, and
the statements' runs, are those path_coverage.json counts; that the
records each events mode inserts compile exactly when the source does,
and taken back out leave the parse as it was; and, as a second opinion,
that each function's paths, statement runs and ways are counted exactly
the same in rewrite mode as in monitoring mode. A function has at most 14
leaves, so no test makes more than 2 ** 14 calls of it, and each seed of
a slow test is a case of its own.
