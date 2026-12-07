# Configuration

- [start()](#start)
- [Covering one def or class](#covering-one-def-or-class)
- [With pytest](#with-pytest)
- [Tallies by test](#tallies-by-test)

## start()

An unknown reporter is refused by name, with the list of the ones there
are. A file matching any `skip` glob is neither instrumented nor reported.
A group's globs are relative to `root`, as cover globs are; a file can be
in several groups, or in none.

## Covering one def or class

A cover glob can end in `::` and a qualname, the names of a def or class
from the module down joined by dots, eg `src/orders.py::Order.ship`. Only
that scope is measured: code outside it runs as plain Python, with no
events and nothing wrapped, and the totals, gaps and summary count
only its decisions and flows. A def nested in the scope is part of it,
as are both defs of a property's getter and setter, which share a name.
A def's decorators and defaults are not: they run once, as the code
around the def runs it, not when the def is called. Every file the glob matches must hold the qualname, or `start` refuses
the cover, naming the file and the first name missing:

    cover 'src/orders.py::Order.post': class Order in src/orders.py has no post

`PATH_COVERAGE_COVER` takes the same form, eg
`PATH_COVERAGE_COVER=src/orders.py::Order.ship`.

`start` refuses any setting that would quietly measure less than asked,
including a stray comma in a `PATH_COVERAGE_*` list:

    cover 'src/orders.py:Order.ship' matches no file

## With pytest

With pytest, from the environment alone:

```sh
export PATH_COVERAGE_ROOT=/app
export PATH_COVERAGE_COVER=src/**/*.py,lib/*.py   # comma-separated
export PATH_COVERAGE_SKIP=src/migrations/**/*.py  # optional, comma-separated
export PATH_COVERAGE_DIR=/tmp/coverage
export PATH_COVERAGE_REPORT=gaps,summary          # optional, default gaps
export PATH_COVERAGE_GROUPS=models:src/models/**/*.py,routes:src/routes/**/*.py
export PATH_COVERAGE_EVENTS=rewrite               # optional, default monitoring
python -m pytest -p path_coverage.pytest_plugin test/
```

`PATH_COVERAGE_GROUPS` is optional: comma-separated `name:glob` pairs, a
name given twice getting both globs.

The plugin starts before any conftest is imported, and does nothing when
`PATH_COVERAGE_COVER` is not set. Under pytest-xdist each worker writes a
part, `path_coverage.gw0.json` and so on, and the controller adds every
part's counts to its own report, so the gaps are those that every worker
left.

## Tallies by test

The plugin counts each test's setup, call and teardown under the test's
node id. In `path_coverage.json` every count of what the run did is a
tally by test, eg a path's:

```json
{ "path": [true, false], "tests": { "ebded4bbf7ae": 2, "9a8e6a205ed4": 1 } }
```

Each key is the first 12 hex digits of the sha256 of a test's node id,
and the report's `tests` names each key's test, `(no test)` being what
ran between tests, eg a module's import. So a reader can tell which
tests take which paths, eg to find the fewest tests that keep each of a
function's paths taken. Another test runner marks its tests itself:
`path_coverage.testing(test_id)` as each test starts, and
`path_coverage.testing(path_coverage.tally.NO_TEST)` as it ends.
