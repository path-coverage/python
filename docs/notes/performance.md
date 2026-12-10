# path_coverage's overhead in the server's etuk, and how it was halved

## What is measured

kosli-dev/server's `./bin/etuk` runs about 11,900 unit tests under pytest,
4 xdist workers, coverage.py (branch) on, path_coverage covering only the
functions the change touched (`PATH_COVERAGE_COVER`, from
test/scripts/functions_in_diff.py). A run takes about 30s of wall time and
105-110s of CPU.

path_coverage's overhead is O = T(path_coverage on) - T(off): the same
tests, seed, workers and cover, path_coverage told to measure nothing for
off. `bin/bench_overhead.py` measures it on a scratch clone of the server,
for each of six past commits, in three configurations interleaved within
each rep (off, base = this repo's main, new = the working tree), each run
its own directory, resumable. CPU is the run's children's user + system
time (getrusage), so it counts all 5 processes.

The commits: cf7576302 (a hot datastore seam, 17 covers, many calls per
test), eea4a8e56, 6df7d58fa, 83b5e1bbc, 47390c343, a12fa14fa (one to a few
functions each: the typical PR).

## The formula

    O(cpu) = S + I + X + E + D + W + R          summed over the 5 processes

| term | what | how measured |
|---|---|---|
| S | start: config, cover parsed, files found | probe timer on start_from_env |
| I | imports: path_coverage's finder, on every import | probe timer on _Finder.find_spec |
| X | instrumenting and compiling each covered module (its own run left out: it runs as much with path_coverage off) | probe timer on the instrument function |
| E | the event callbacks' own time | probe timer on each sys.monitoring callback, less 33 ns a call the timer itself adds (microbenched) |
| D | CPython sending each event to a Python callback | 42 ns an event (microbenched) x the event count |
| W | test switches: the event log rebuilt into counts, twice per test | probe timer on testing() |
| R | each process's report, and the controller's merge | probe timer on _report |

Wall overhead is about O(cpu) / 4 plus the controller's serial report.

Terms, in CPU seconds over all processes (one probe run per commit):

    base        S     I     X     E     D     W     R   formula  measured
    47390c3   0.09  1.22  0.41  0.00  0.00  0.03  0.25    2.00     1.61
    6df7d58   0.07  1.34  0.58  0.14  0.01  0.15  0.39    2.68     2.67
    83b5e1b   0.02  1.38  0.23  0.00  0.00  0.03  0.12    1.78     1.08
    a12fa14   0.11  1.25  0.25  0.00  0.00  0.03  0.15    1.80     1.78
    cf75763   0.12  1.76  0.79  2.05  0.16  1.81  0.89    7.57     7.17
    eea4a8e   0.09  1.25  0.53  0.02  0.00  0.05  0.29    2.24     1.51

    new         S     I     X     E     D     W     R   formula  measured
    47390c3   0.08  0.37  0.33  0.00  0.00  0.06  0.05    0.91     0.72
    6df7d58   0.06  0.54  0.42  0.11  0.01  0.15  0.09    1.39     1.43
    83b5e1b   0.03  0.37  0.19  0.00  0.00  0.06  0.01    0.67     0.49
    a12fa14   0.11  0.37  0.20  0.00  0.00  0.06  0.02    0.77     0.42
    cf75763   0.12  0.39  0.61  1.35  0.17  1.05  0.34    4.03     4.89
    eea4a8e   0.09  0.38  0.44  0.02  0.00  0.07  0.04    1.05     0.23

"measured" is the median over 10 reps of the rep's
CPU minus the same rep's off CPU. Summed over the six commits the formula
gives 18.1s for base against 15.8s measured (+14%), and 9.0s for new
against 8.2s measured (+10%). Single commits agree less well because the
measurement is noisy, not the formula: one rep's CPU difference ranges over
several seconds (eg eea4a8e base: -7.0s to +14.3s across its reps), while
the probe's terms repeat within about 0.2s. The formula overstates I a
little: its search warms the import caches the next finder then uses.

## The result

Paired medians over 10 reps, run-5, final code but for the last fix below:

| commit | base wall | new wall | base cpu | new cpu |
|---|---|---|---|---|
| cf75763 | 2.34 | 1.54 | 7.17 | 4.89 |
| eea4a8e | 0.67 | 0.31 | 1.51 | 0.23 |
| 6df7d58 | 0.99 | 0.53 | 2.67 | 1.43 |
| 83b5e1b | 0.43 | 0.17 | 1.08 | 0.49 |
| 47390c3 | 0.59 | 0.27 | 1.61 | 0.72 |
| a12fa14 | 0.61 | 0.24 | 1.78 | 0.42 |
| median | 0.64 | 0.29 | 1.56 | 0.61 |

Typical overhead fell from 0.64s to 0.29s of wall (2.2x) and from 1.56s to
0.61s of CPU (2.6x), on runs of about 30s: from about 2% of etuk to about
1%. By the formula, whose terms are steadier, the median commit's overhead
fell 2.2x (per commit 1.9x to 2.7x). Every rep of every commit exited 0
and wrote a path_coverage.json identical, as parsed JSON, to base's.

## What each change bought

Measured by probe terms on the commits above, and by a microbenchmark of
one measured function (bench: 23.3 us of overhead per call at the start,
8.7 us at the end).

- Import hook (I: 1.2-1.8s to 0.37s). The finder decided coverage with a
  second PathFinder search, Path.resolve and a glob match per import. It
  now looks up the found file's identity (device, inode) in the covered
  files' identities, made once at start: one source of truth for which
  files are measured, and a link to a covered file is still measured.
- Callback frame (E: about a third off each event). Each event walked the
  stack, building a set, to find its frame. sys.monitoring calls a
  callback from the frame its event happened in, so the frame two up is
  tried first, checked by its code's identity, with the walk kept for
  anything that puts frames between (a decorator, mutmut's trampoline).
- Line events (E, LINE: 0.39s to 0.17s on cf). The line event kept beside
  each marked instruction now decides by its line alone, with no frame
  looked up: kept on every line a mark is on, disabled on every other.
- Rebuilding counts at each test switch (W: 1.8s to 1.0s on cf; bench
  flush 11.4 us to 2.2 us a call). A call's entry now drops everything a
  finished call left open in its frame, so calls are independent by
  construction; at a test switch every call is finished as far as the
  counts go. So each distinct sequence of a call's events is applied once
  per switch and counted times over, as often as the test made it, and
  what one sequence adds (which tallies, how often) is remembered across
  tests, so a repeat costs one add per tally. A frame whose last call goes
  on after the switch, as a generator's can, gets back what that call
  left open. A property test checks all of it against applying every
  event in order, across interleaved frames, flushes cut anywhere, calls
  spanning switches, and the memory filling up.
- Instrumenting (X). A File is made once for each path, text and cover
  and shared by the instrumenting and the report (it was parsed twice);
  what is found from a File (its functions' rows, its machines) is kept
  with it; tokenize runs once per text; a test's report key is hashed
  once; code_map's reaching sets are built once per code object; the
  marked lines are found by bisecting, not by trying every mark on every
  line (6df7d58: 0.77s to 0.42s).

## What is left, by size

For a typical commit: I (0.37s; an import of a module whose name cannot be
a covered file's could skip the search), X (0.2-0.4s), S (0.1s). For a hot
cover like cf7576302: E (1.35s) and W (1.05s), mostly the callbacks
themselves and grouping each event by frame.

## Notes

- Python 3.14's dropping of an instruction event at a line start once
  another tool disables its line event there (docs/internals.md) did not
  reproduce on 3.14.8 with coverage.py's sys.monitoring core measuring the
  same file: counts were the same with path_coverage's line events always
  disabled. The keep stays, as it costs little now.
- The probe plugin, formula and paired analysis scripts used are not in
  the repo; bin/bench_overhead.py is, with its --probe mode.
