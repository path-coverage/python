"""Generates mutmut's mutants of src/ into mutants/, and runs each mutant
against only the tests bin/plan_mutants.py chose for it: those
path_coverage's report says reached the lines the mutant changes. Prints
each mutant those tests do not kill that the baseline does not list, and
each baseline entry they kill now, and exits 1 when there is any.

Each run writes into a directory of its own under mutants/runs: each job's
log, and its exit code the moment it ends. A run that dies loses only the
jobs in flight, and --resume with its directory runs only the others.

It imports mutmut but never path_coverage: the tests must import the
mutated path_coverage under mutants/src, and a copy already imported
would be the one they got."""

import argparse
import json
import math
import os
import resource
import shutil
import signal
import sys
import tempfile
import traceback
from collections import Counter
from datetime import datetime
from pathlib import Path
from time import process_time

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "mutants" / "runs"

EXAMPLE = """\
example:
  bin/run_mutants.py generate
  bin/plan_mutants.py reports/paths/path_coverage.json mutants/plan.json
  bin/run_mutants.py run mutants/plan.json --baseline mutants_baseline.json
  bin/run_mutants.py run mutants/plan.json --baseline mutants_baseline.json \\
      --resume mutants/runs/20261207T101500.123456
  bin/run_mutants.py run mutants/plan.json --baseline mutants_baseline.json \\
      --write-baseline
"""

# The exit code of a job whose harness raised, which no pytest exit gives.
HARNESS_FAILED = 99
# The exit code mutmut's statuses take as a timeout.
TIMED_OUT = 36
# What a job sets as the mutant under test: none, or mutmut's forced
# failure, which fails every mutated function.
CLEAN = ""
FORCED_FAIL = "fail"
# A job's time limit: SLOWDOWN times the seconds its tests took unmutated,
# and OVERHEAD seconds more. Jobs that ran all their tests under a full
# parallel load took at most 2.8 times their tests' seconds, and the
# smallest less than half a second more, so each has a margin.
SLOWDOWN = 5
OVERHEAD = 2
# How many ended jobs between each progress line.
PROGRESS_EVERY = 500


def main(argv):
    """Runs the command argv names, from the repo root."""
    parser = argparse.ArgumentParser(
        prog="bin/run_mutants.py",
        description=__doc__,
        epilog=EXAMPLE,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "generate", help="write every mutant of src/ into mutants/"
    )
    running = commands.add_parser(
        "run", help="run each mutant of a plan against its tests"
    )
    running.add_argument("plan", help="the plan bin/plan_mutants.py wrote")
    running.add_argument(
        "--resume",
        metavar="RUN_DIR",
        help="the directory of an earlier run of the plan:"
        " run only its jobs with no exit recorded",
    )
    running.add_argument(
        "--baseline",
        metavar="FILE",
        required=True,
        help="the identities of the mutants recorded as failing:"
        " the run fails on any other, and on any killed now",
    )
    running.add_argument(
        "--write-baseline",
        action="store_true",
        help="write the identities of this run's failing mutants"
        " to the baseline instead of checking against it",
    )
    args = parser.parse_args(argv)
    if args.command == "generate":
        generate()
    else:
        run_dir = (
            RunDirectory(args.resume)
            if args.resume
            else RunDirectory.fresh(RUNS)
        )
        run(
            json.loads(Path(args.plan).read_text()),
            run_dir,
            Path(args.baseline),
            args.write_baseline,
        )


def generate():
    """Writes mutmut's mutants of src/ into mutants/, beside a copy of test/
    and pyproject.toml, as mutmut run would before running them."""
    from mutmut.__main__ import (
        copy_also_copy_files,
        copy_src_dir,
        create_mutants,
        set_mutant_under_test,
        setup_source_paths,
    )

    set_mutant_under_test("mutant_generation")
    copy_src_dir()
    copy_also_copy_files()
    setup_source_paths()
    create_mutants(os.cpu_count())


def run(planned, run_dir, baseline, write_baseline):
    """Runs each mutant of planned, as bin/plan_mutants.py lists them,
    against its tests, its log and exit in run_dir. Then, with
    write_baseline, it writes the identities of the mutants not killed to
    baseline, a path. Otherwise it prints each one not killed that baseline
    does not list, and each baseline entry killed now, and exits 1 when
    there is any, or when the tests cannot tell any mutant apart."""
    imported = sorted(
        name for name in sys.modules if name.split(".")[0] == "path_coverage"
    )
    if imported:
        sys.exit(
            "path_coverage is imported before its mutants run:"
            f" {', '.join(imported)}"
        )
    from mutmut.__main__ import setup_source_paths

    setup_source_paths()
    print(f"Run directory: {run_dir.path}", file=sys.stderr, flush=True)
    scratch = Scratch.fresh()
    jobs = Jobs(run_dir, scratch)
    tests = sorted({test for each in planned for test in each["tests"]})
    durations = jobs.guard(tests)
    exits = jobs.run(
        "Running each mutant against the tests that reached its lines",
        [
            (
                each["key"],
                each["key"],
                each["tests"],
                sum(durations[test] for test in each["tests"]),
            )
            for each in planned
            if each["tests"]
        ],
    )
    scratch.root.rmdir()
    statuses = {
        each["key"]: status(exits[each["key"]]) if each["tests"] else "no tests"
        for each in planned
    }
    for name, count in sorted(Counter(statuses.values()).items()):
        print(f"{name}: {count}")
    failing = [each for each in planned if fails(statuses[each["key"]])]
    identities = [each["identity"] for each in failing]
    if write_baseline:
        baseline.write_text(json.dumps(sorted(identities), indent=2) + "\n")
        print(f"{len(identities)} failing mutants written to {baseline}")
        return
    new, stale = against_baseline(identities, json.loads(baseline.read_text()))
    described = {
        each["identity"]: f"{each['description']}\n  {statuses[each['key']]}"
        for each in failing
    }
    for identity in new:
        print(f"{described[identity]}\n")
    for identity in stale:
        print(f"{identity}\n  killed now: take it out of {baseline}\n")
    print(
        f"new failing mutants: {len(new)},"
        f" baseline entries killed now: {len(stale)}"
    )
    if new or stale:
        sys.exit(1)


def against_baseline(failing, baseline):
    """(new, stale) of failing, the identities of the mutants not killed,
    against baseline, those recorded as failing, each counted, as two
    mutants can make one change: new, those beyond the baseline; stale,
    the baseline's beyond the failing, killed now."""
    return list((Counter(failing) - Counter(baseline)).elements()), list(
        (Counter(baseline) - Counter(failing)).elements()
    )


def wall_limit(seconds):
    """How many whole seconds a job runs before it times out, when its
    tests took seconds unmutated. It is SLOWDOWN times those, and OVERHEAD
    more, for the tests' collection and a full parallel load."""
    return math.ceil(SLOWDOWN * seconds + OVERHEAD)


def fails(status):
    """Whether a mutant whose job ended with status is reported: every
    status but killed is, a timeout too, as it cannot tell a mutant that
    loops from tests that are slow."""
    return status != "killed"


def status(exit_code):
    """mutmut's status for a job's exit code, or "harness failed" for a job
    whose harness raised, which says nothing of its mutant."""
    if exit_code == HARNESS_FAILED:
        return "harness failed"
    from mutmut.stats import status_by_exit_code

    return status_by_exit_code[exit_code]


class RunDirectory:
    """One run's directory: each job's log, its pytest base temp, and its
    exit code, written the moment the job ends. Its exits on disk are the
    run's only record of them, so a run resumed in a new process skips
    exactly the jobs an earlier one finished."""

    def __init__(self, path):
        """The run whose directory is path, held absolute, as each job runs
        its tests from mutants/, not the cwd path was given in."""
        self.path = Path(path).resolve()
        self.durations = self.path / "durations.json"
        self._exits = self.path / "exits"
        self._logs = self.path / "logs"

    @classmethod
    def fresh(cls, root):
        """A run whose directory, beneath root, is new: making it fails
        rather than reuse one an earlier run wrote to."""
        path = root / datetime.now().strftime("%Y%m%dT%H%M%S.%f")
        path.mkdir(parents=True)
        run_dir = cls(path)
        run_dir._exits.mkdir()
        run_dir._logs.mkdir()
        return run_dir

    def log(self, label):
        """Where job label's output goes."""
        return self._logs / f"{label}.log"

    def record(self, label, exit_code):
        """Writes job label's exit code, whole or not at all: it goes to a
        hidden file renamed into place, so a run dying mid-write never
        leaves a partial one to be read back."""
        writing = self._exits / f".{label}"
        writing.write_text(str(exit_code))
        writing.replace(self._exits / label)

    def forget(self, label):
        """Deletes job label's exit, if any, so the job is pending again."""
        (self._exits / label).unlink(missing_ok=True)

    def recorded(self):
        """The exit code of each job recorded, by its label."""
        return {
            each.name: int(each.read_text())
            for each in self._exits.iterdir()
            if not each.name.startswith(".")
        }

    def pending(self, labels):
        """Those of labels, in order, to run: those with no exit recorded,
        or a harness failure's, which says nothing of the job's mutant."""
        recorded = self.recorded()
        return [
            label
            for label in labels
            if label not in recorded or recorded[label] == HARNESS_FAILED
        ]


class Scratch:
    """A run's disposable temp dirs, outside the repo, one per job. A job
    differs from a plain pytest run only in the mutant it has on. Its tests
    put their temp files under tempfile's dir, as pytest does. That dir is
    the job's own, so no two jobs share any."""

    def __init__(self, root):
        """The scratch whose job dirs are under root."""
        self.root = root

    @classmethod
    def fresh(cls):
        """A scratch under the system's temp dir, new to this run."""
        return cls(Path(tempfile.mkdtemp(prefix="run_mutants-")).resolve())

    def of(self, label):
        """Job label's temp dir."""
        return self.root / label

    def enter(self, label):
        """Makes job label's temp dir, in the job's own process, the dir
        tempfile gives, for the job and every process it starts. tempfile
        caches its dir, and the job's process, forked, has its parent's."""
        path = self.of(label)
        path.mkdir()
        os.environ["TMPDIR"] = str(path)
        tempfile.tempdir = None

    def discard(self, label):
        """Deletes job label's temp dir, and whatever its job left there.
        A job whose harness raised before entering its dir never made it,
        and its own exit, recorded, is what reports that."""
        if self.of(label).exists():
            shutil.rmtree(self.of(label))


class Jobs:
    """Tests run on mutants/, each set in a process forked from this one,
    its log and exit code in a run directory, its temp files in a scratch."""

    def __init__(self, run_dir, scratch):
        """Loads the runner mutmut runs tests with, to run jobs recorded in
        run_dir, a RunDirectory, each with its temp files in scratch, a
        Scratch."""
        from mutmut.runners.harness import PytestRunner

        self.runner = PytestRunner()
        self.workers = os.cpu_count()
        self.run_dir = run_dir
        self.scratch = scratch

    def guard(self, tests):
        """Each of tests' seconds, as a run of them with no mutant on times
        them; exits 1, printing why, unless that run passes and the first of
        tests fails with mutmut's forced failure on. Without the first, every
        mutant would look killed; without the second, survived. It runs on
        every run, a resumed one too, as it checks the tests as they are."""
        for label in ("clean", "forced-fail"):
            self.run_dir.forget(label)
        exits = self.run(
            "Checking the tests with no mutant on, and forced to fail",
            [
                ("clean", CLEAN, tests, None),
                ("forced-fail", FORCED_FAIL, tests[:1], None),
            ],
        )
        if exits["clean"] != 0:
            self._stop("clean", "The tests fail with no mutant on")
        if exits["forced-fail"] == 0:
            self._stop(
                "forced-fail", "A test passes with mutmut's forced failure on"
            )
        return json.loads(self.run_dir.durations.read_text())

    def run(self, title, jobs):
        """The exit code of each of jobs, by its label. It runs the jobs that
        the run directory has pending, at most workers at once, and records
        each one's exit as it ends. A job is (label, mutant on, tests,
        seconds the tests took unmutated, or None for no time limit). Prints
        title, then a line each PROGRESS_EVERY jobs that end."""
        labels = [label for label, *_ in jobs]
        pending = set(self.run_dir.pending(labels))
        waiting = [job for job in jobs if job[0] in pending]
        print(
            f"{title} ({len(jobs)},"
            f" {len(jobs) - len(waiting)} recorded already)",
            file=sys.stderr,
            flush=True,
        )
        running = {}
        ended = len(jobs) - len(waiting)
        while waiting or running:
            while waiting and len(running) < self.workers:
                label, mutant, tests, seconds = waiting.pop(0)
                running[self._fork(label, mutant, tests, seconds)] = label
            pid, wait_status = os.wait()
            label = running.pop(pid)
            self.run_dir.record(label, os.waitstatus_to_exitcode(wait_status))
            self.scratch.discard(label)
            ended += 1
            if ended % PROGRESS_EVERY == 0:
                print(f"  {ended} / {len(jobs)}", file=sys.stderr, flush=True)
        recorded = self.run_dir.recorded()
        return {label: recorded[label] for label in labels}

    def _fork(self, label, mutant, tests, seconds):
        """The pid of a child running tests with mutant on. Its output goes
        in its log, and its temp files in its own scratch dir. When
        seconds is given, it runs under wall_limit's time limit, as an
        endless loop would never end."""
        sys.stdout.flush()
        sys.stderr.flush()
        pid = os.fork()
        if pid:
            return pid
        code = HARNESS_FAILED
        try:
            log = os.open(
                self.run_dir.log(label), os.O_WRONLY | os.O_CREAT | os.O_TRUNC
            )
            os.dup2(log, 1)
            os.dup2(log, 2)
            self.scratch.enter(label)
            if seconds is not None:
                self._limit(seconds)
            from mutmut.__main__ import set_mutant_under_test
            from mutmut.runners.harness import BadTestExecutionCommandsException
            from mutmut.utils.file_utils import change_cwd

            set_mutant_under_test(mutant)
            plugins = (
                [Durations(self.run_dir.durations)] if label == "clean" else []
            )
            with change_cwd("mutants"):
                try:
                    code = self.runner.execute_pytest(
                        self.runner._pytest_args_regular_run(tests),
                        plugins=plugins,
                    )
                except BadTestExecutionCommandsException:
                    # pytest found a test it could not collect. The clean
                    # run collects every test, failing the guard otherwise,
                    # so under a mutant it is the mutant breaking an import,
                    # as one called at import does: a failing test.
                    traceback.print_exc()
                    code = 1
        except BaseException:
            # A child never returns into the parent's code: finally ends it
            # as the error propagates, so this print, in the job's log, is
            # where it is seen, and HARNESS_FAILED, its exit code, is the
            # job's status.
            traceback.print_exc()
            raise
        finally:
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(code)

    def _limit(self, seconds):
        """Limits this process, whose tests took seconds unmutated, to
        wall_limit's wall time, and to as much CPU time: the CPU limit
        ends a loop in C, which never runs the alarm's Python handler."""
        limit = wall_limit(seconds)
        cpu = limit + int(process_time())
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
        signal.signal(signal.SIGALRM, lambda *_: os._exit(TIMED_OUT))
        signal.alarm(limit)

    def _stop(self, label, why):
        """Exits 1, printing why and job label's output."""
        print(f"{why}:", file=sys.stderr)
        print(self.run_dir.log(label).read_text(), file=sys.stderr)
        sys.exit(1)


class Durations:
    """A pytest plugin writing each test's seconds, by node id, to a file as
    the run ends."""

    def __init__(self, path):
        """Writes to path."""
        self.path = path
        self.seconds = {}

    def pytest_runtest_logreport(self, report):
        """Adds the seconds of each phase of a test to its total."""
        self.seconds[report.nodeid] = (
            self.seconds.get(report.nodeid, 0) + report.duration
        )

    def pytest_sessionfinish(self):
        """Writes the totals."""
        self.path.write_text(json.dumps(self.seconds))


if __name__ == "__main__":
    main(sys.argv[1:])
