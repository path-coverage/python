# <img src="https://avatars.githubusercontent.com/u/353243247?v=4" alt="" width="32" height="32"> path-coverage/python

[![Checks](https://github.com/path-coverage/python/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/path-coverage/python/actions/workflows/checks.yml)
[![Release](https://img.shields.io/github/v/release/path-coverage/python)](https://github.com/path-coverage/python/releases/latest)
[![path-coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/path-coverage/python/badges/path-coverage.json)](https://github.com/path-coverage/python/actions/workflows/checks.yml)
[![max-paths](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/path-coverage/python/badges/max-paths.json)](https://github.com/path-coverage/python/actions/workflows/checks.yml)
[![duplication](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/path-coverage/python/badges/duplication.json)](https://github.com/path-coverage/python/actions/workflows/checks.yml)
[![ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/path-coverage/python/badges/ruff.json)](https://github.com/path-coverage/python/actions/workflows/checks.yml)

`path_coverage` runs alongside [coverage.py](https://coverage.readthedocs.io/)'s line and branch coverage.  
It was started by the engineers at
[Kosli](https://www.kosli.com/blog/when_ai_writes_the_code_the_quality_bar_has_to_rise/).

- [What is path coverage](#what-is-path-coverage)
- [Impossible paths](#impossible-paths)
- [Installation](#installation)
- [Getting started](#getting-started)
- [Use when you cannot edit the code!](#use-when-you-cannot-edit-the-code)
- [Reporting saved runs](#reporting-saved-runs)
- [Counting paths without a run](#counting-paths-without-a-run)
- [Not analysing a block](#not-analysing-a-block)
- [How path_coverage is tested](#how-path_coverage-is-tested)
- [Further docs](#further-docs)

## What is path coverage

Take this function:

```python
def banner(member, coupon):
    if member:
        text = "Welcome back"
    if coupon:
        text = "Discount applied"
    return text
```

- *Line coverage* asks: did every line run? One test,
  `banner(True, True)`, runs every line: 100% line coverage.
- *Branch coverage* asks: did every decision go both ways? Two tests,
  `banner(True, False)` and `banner(False, True)`, take each `if` both
  ways: 100% branch coverage.
- *Path coverage* asks: did every route through the function run? The
  two `if`s make four paths, and those two tests take only two of them.

Neither test ever tries `banner(False, False)`, the path where `text` is
never set and the call raises. Line and branch coverage are both 100%,
yet path coverage names that path as untested.

With path coverage, complexity multiplies: each `if` doubles a function's paths.
An AI will happily write a function with thousands/millions of paths. So path_coverage also caps the
paths of each function (`--max-paths`), failing one over the cap however
well it is tested.

## Impossible paths

Path coverage can easily get complicated. There can be paths that no input can take.
path_coverage does not try to find them all: it aims to be useful,
not complete. It rules out only the obvious: in `tags or []`, the `[]`
is always falsy, so it never needs a true test. Every other path is left
open, as reporting a gap that cannot be closed is a lesser error than
hiding one that can.

An impossible path usually means two decisions test the same fact:

```python
def fee(order):
    if order.paid:
        order.receipt()
    if order.paid and order.big:
        return 5
    return 0
```

No input takes the path where the first `if` is false and `order.paid`
is then true. Do not write a contrived test for it: change the code so
the fact is tested once. When that change would read worse than the
code it replaces, [disable](#not-analysing-a-block) the block instead.


## Installation

path_coverage needs CPython 3.14 or 3.15. It reads the bytecode CPython
compiles, which each release may change. Install the wheel of a
[release](https://github.com/path-coverage/python/releases), eg:

```sh
pip install https://github.com/path-coverage/python/releases/download/v0.0.21/path_coverage-0.0.21-py3-none-any.whl
```

[Installation](docs/installation.md) covers pinning the wheel by its
hash, installing from git, and what is installed.

## Getting started

From code, before any covered module is imported:

```python
import path_coverage

path_coverage.start(
    root="/app",                       # cover globs and decision names are relative to it
    cover=["src/**/*.py"],             # each matching module is instrumented as it is imported
    skip=["src/migrations/**/*.py"],   # except these, though a cover glob matches them
    coverage_dir="/tmp/coverage",      # where path_coverage.json is written
    report=["gaps", "summary"],        # the reporters run at exit (default ["gaps"])
    groups={                           # optional: each group's own summary and totals
        "models": ["src/models/**/*.py"],
        "routes": ["src/routes/**/*.py"],
    },
    max_paths=4096,                    # optional: a function with more lists none of its ways
    events="monitoring",               # optional: or "rewrite", see docs/internals.md
)
```

[Configuration](docs/configuration.md) covers each setting, covering one
def or class, running under pytest, and the tallies by test.

As the run exits it writes `path_coverage.json`, for AIs and other
tools, into `coverage_dir`. 

The JSON file conforms to 
[path-coverage/schemas](https://github.com/path-coverage/schemas#path_coveragejson).

## Use when you cannot edit the code!

A run whose own files are thrown away, such as one in a `docker build`
step, can send its report to a collector instead. Start the collector
before the runs; it saves each report it is sent as a numbered file:

```sh
path_coverage_collector 4570 /tmp/paths/runs   # until sent TERM
```

Then point each run at it:

```sh
export PATH_COVERAGE_COLLECTOR=http://host.docker.internal:4570/runs
```

[The collector](docs/collector.md#the-collector) covers how it answers
each report it is sent, and how it stops.

## Reporting saved runs

`path_coverage_report` combines the saved reports of several runs into
one, eg those a collector saved, or the `path_coverage.json` of each of
several CI jobs. It exits 1 when any path is untested, or any function has more
paths than `--max-paths` allows:

```text
$ path_coverage_report --max-paths 8 /app 'src/**/*.py' report /tmp/paths/runs/*.json
src/orders.py:1 total() has 1 untested path.
Add tests that take each of these paths:
  1. line 4 `order['paid']` false
src/orders.py:9 fee() has 16 paths, more than --max-paths allows.
Split it into smaller functions.
Paths: 1 / 2 (50.00%)
Functions over --max-paths=8: 1
```

[path_coverage_report](docs/collector.md#path_coverage_report) covers
each of its arguments and options.

## Counting paths without a run

`path_coverage_counts` counts each function's paths from its source
alone, as a run counts them, without running any test. It prints how the
counts spread, in buckets that are powers of 2 unless `--buckets` gives
other edges, so the tables of two runs line up row by row:

```text
$ path_coverage_counts --max-paths 16 --omit 'src/scripts/**' . src
        paths  functions      %
            1      4,081   56.8  ############################################################
            2      1,564   21.8  #######################
          ...
32,769-65,536          1    0.0  #
functions: 7,190  over 16: 145 (2.0%)
```

`--json` lists each function, its file, line and count instead.

## Not analysing a block

Sometimes a block of code is not worth testing path by path, for example
logging. Put `# path: disable` before the block and `# path: enable` after
it. The lines between them still run, but they are not analysed: any
decision in them is ignored, and they add no paths to the function they
are in.

The line straight after `# path: disable` must start with `# reason:` and
say why the block is not analysed:

```python
def ship(order, log):
    if order['express']:
        order['days'] = 1
    # path: disable
    # reason: logging is not under test
    if log.verbose:
        log.lines.append(order['id'])
    # path: enable
    return order
```

Without the `# path: disable` and `# path: enable` comments, `ship()` has
4 paths: each `if` can be true or false. With them, the second `if` is
ignored, so `ship()` has 2 paths: `order['express']` true, and
`order['express']` false.

Only a real comment that is the whole of its line is a marker. The same
text inside a string, eg a docstring or help text, is just text: it
disables nothing, and is never refused.

```python
HELP = """
# path: disable
"""   # a string, not a comment: fee() below is still analysed
```

Each of these is refused, with the file and line it is on:

- a `# path: disable` without a `# reason:` line straight after it
- a `# path: disable` without a `# path: enable` after it
- a statement that starts between the two comments and ends after the
  `# path: enable`

## How path_coverage is tested

path_coverage holds itself to the bar it sets:

- Example-based tests of every module, each pinning one concrete case.
- Property tests: functions generated from a seeded grammar, called with
  every combination of their leaves' values, the paths each call takes
  checked against an oracle that derives them from a trace of the call.
- path_coverage measures its own code and tests as they run: every path
  of both is taken, and no function has more than 16 paths.
- coverage.py's line and branch coverage of both is 100%.
- Every JSON report a run writes is checked against its schema.
- Mutation testing: each mutant of `src/` that
  [mutmut](https://github.com/boxed/mutmut) makes is run
  against only the tests that path_coverage's own report says reached
  the lines it changes. A mutant that survives them, times out, or that
  no test reaches, is a finding, unless `mutants_baseline.json` lists it
  among today's findings, which are yet to be triaged.
- No duplicate code, as [arid](https://pypi.org/project/arid/) detects it.
- A docstring on every def and class, its readability judged with
  [spaCy](https://spacy.io).
- No likely bug that [ruff](https://github.com/astral-sh/ruff) can find.
- No line longer than 80 characters, as ruff checks it: a line may run
  over only with a URL or a `# noqa` comment.

CI runs every check but mutation testing, which is run locally
(`make check_mutants`). [Development](docs/development.md) has the
details.

## Further docs

- [What a run reports](docs/report.md): the gap lines, how decisions and
  their paths are named, each function's flow, and the reporters.
- [Loops](docs/loops.md): when a loop counts as a decision (`--loops`).
- [Internals](docs/internals.md): how it works, and its constraints.
- [Roadmap](docs/roadmap.md): the decisions covered now, and next.
- [Development](docs/development.md): the make checks CI runs, the test
  suites, and how path_coverage measures itself.
