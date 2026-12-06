# The collector and path_coverage_report

- [The collector](#the-collector)
- [path_coverage_report](#path_coverage_report)

## The collector

A run whose own files are thrown away, such as one in a `docker build`
step, can send its report to a collector instead:

```sh
export PATH_COVERAGE_COLLECTOR=http://host.docker.internal:4570/runs
```

With a collector the reporters default to `post`. The package's
`path_coverage_collector` command (or `python -m path_coverage.collector`)
is that collector. It saves each report POSTed to it as a numbered file.

```sh
path_coverage_collector 4570 /tmp/paths/runs   # until sent TERM
```

- A report is saved before it is answered 200, so a 200 means it is on
  disk. A report cut short, eg by a sender dying mid-send, is answered 400
  and not saved. One that cannot be saved is answered 500.
- `GET /alive` answers 200 while the collector runs.
- `GET /ready` answers 200 when its dir is writable, 503 when not. Wait for
  it before starting the runs.
- On TERM it stops accepting connections, finishes the report in hand, and
  exits 0.

## path_coverage_report

`path_coverage_report` combines saved runs into one report:

```text
path_coverage_report [--loops] [--max-paths N] SOURCE_ROOT GLOBS REPORT_DIR RUN_JSON...
```

- SOURCE_ROOT  the directory holding the covered source
- GLOBS        comma-separated globs of the covered files, relative to SOURCE_ROOT
- REPORT_DIR   the directory it writes its report into
- RUN_JSON...  one or more saved runs' JSON files, space-separated, eg runs/*.json
- --loops      count each loop as a decision: 0 items or 1+ items
- --max-paths  fail each function with more than N paths (default 4096, at most 65536)

It exits 0 when every path is taken, and 1 when any is not.

Every path taken:

```text
$ path_coverage_report /app 'src/**/*.py' report runs/*.json
Paths: 2 / 2 (100.00%)
Functions over --max-paths=4096: 0
```

Some paths untested, and a function over --max-paths:

```text
$ path_coverage_report --max-paths 8 /app 'src/**/*.py' report runs/*.json
src/orders.py:1 total() has 1 untested path.
Add tests that take each of these paths:
  1. line 4 `order['paid']` false
src/orders.py:9 fee() has 16 paths, more than --max-paths allows.
Split it into smaller functions.
Paths: 1 / 2 (50.00%)
Functions over --max-paths=8: 1
```

Each run's JSON names the kinds of decision it measured. A version that
measures other kinds lists a decision's paths differently, so a run whose
kinds differ from those of the installed version is refused.
