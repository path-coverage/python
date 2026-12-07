import importlib.util
import tempfile
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "run_mutants", Path(__file__).parent.parent / "bin" / "run_mutants.py"
)
run_mutants = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(run_mutants)

# Two mutants' keys, as mutmut names them and bin/plan_mutants.py plans them.
ADD_MUTANT = "path_coverage.tally.x_add__mutmut_3"
TOTAL_MUTANT = "path_coverage.tally.x{0}Tally{0}total__mutmut_1".format(
    chr(0x01C1)
)


def test_5d29a701(tmp_path):
    """Each fresh run gets a directory of its own beneath the runs root,
    never one an earlier run wrote to."""
    first = run_mutants.RunDirectory.fresh(tmp_path)
    second = run_mutants.RunDirectory.fresh(tmp_path)
    assert first.path != second.path
    assert sorted(tmp_path.iterdir()) == sorted([first.path, second.path])


def test_5d29a702(tmp_path):
    """Each job's exit code is on disk as soon as it is recorded: a run
    resumed in a new process reads back every one recorded before."""
    run = run_mutants.RunDirectory.fresh(tmp_path)
    run.record(ADD_MUTANT, 1)
    run.record(TOTAL_MUTANT, 0)
    assert run_mutants.RunDirectory(run.path).recorded() == {
        ADD_MUTANT: 1,
        TOTAL_MUTANT: 0,
    }


def test_5d29a703(tmp_path):
    """A run resumed skips the jobs it recorded, and runs the rest."""
    run = run_mutants.RunDirectory.fresh(tmp_path)
    run.record(ADD_MUTANT, 1)
    assert run.pending([ADD_MUTANT, TOTAL_MUTANT]) == [TOTAL_MUTANT]


def test_5d29a706(tmp_path):
    """A run resumed runs again a job whose harness raised, as its exit
    says nothing of its mutant."""
    run = run_mutants.RunDirectory.fresh(tmp_path)
    run.record(ADD_MUTANT, run_mutants.HARNESS_FAILED)
    run.record(TOTAL_MUTANT, 0)
    assert run.pending([ADD_MUTANT, TOTAL_MUTANT]) == [ADD_MUTANT]


def test_5d29a704(tmp_path):
    """Each job has a log of its own, inside its run's directory, so no
    two jobs running at once share one."""
    run = run_mutants.RunDirectory.fresh(tmp_path)
    logs = [run.log(ADD_MUTANT), run.log(TOTAL_MUTANT)]
    assert logs[0] != logs[1]
    assert all(
        log.parent.is_dir() and log.is_relative_to(run.path) for log in logs
    )


def test_5d29a707(tmp_path, monkeypatch):
    """A run resumed from a path relative to the cwd holds it absolute, as
    each job runs its tests from mutants/, not the cwd it was given in."""
    run = run_mutants.RunDirectory.fresh(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert run_mutants.RunDirectory(run.path.name).path == run.path


def test_5d29a708():
    """Each job has a temp dir of its own, outside the repo, so its tests'
    temp files, pytest's among them, lie where they do in a plain run, and
    no two jobs running at once share any."""
    scratch = run_mutants.Scratch.fresh()
    try:
        temps = [scratch.of(ADD_MUTANT), scratch.of(TOTAL_MUTANT)]
        assert temps[0] != temps[1]
        assert not any(temp.is_relative_to(run_mutants.ROOT) for temp in temps)
    finally:
        scratch.root.rmdir()


def test_5d29a70a(monkeypatch):
    """A job entering its temp dir makes it the one tempfile gives, as
    pytest's temp root is, though the fork cached its parent's."""
    monkeypatch.setattr(tempfile, "tempdir", tempfile.gettempdir())
    monkeypatch.setenv("TMPDIR", tempfile.gettempdir())
    scratch = run_mutants.Scratch.fresh()
    try:
        scratch.enter(ADD_MUTANT)
        assert tempfile.gettempdir() == str(scratch.of(ADD_MUTANT))
    finally:
        scratch.discard(ADD_MUTANT)
        scratch.root.rmdir()


def test_5d29a709(tmp_path):
    """A job forgotten is pending again, as the guard's jobs are on each
    run: they check the tests as they are now, not when a run began."""
    run = run_mutants.RunDirectory.fresh(tmp_path)
    run.record("clean", 1)
    run.forget("clean")
    assert run.pending(["clean"]) == ["clean"]


def _tally_mutant(name, removed, added):
    """The finding text of a mutant of tally.py's function name, as the
    run prints it: its file and function, then its removed line and the
    line added in its place."""
    return f"src/path_coverage/tally.py: {name}\n-{removed}\n+{added}"


ADD_NONE = _tally_mutant(
    "add", "    if counted is None:", "    if counted is not None:"
)
TOTAL_NONE = _tally_mutant(
    "Tally.total",
    "        return sum(self.by_test.values())",
    "        return sum(None)",
)
ADD_ZERO = _tally_mutant(
    "add", "    counted.add(test, 1)", "    counted.add(test, 0)"
)


def test_5d29a70b():
    """Example: add's negated if surviving twice and Tally.total's sum(None)
    once, against a baseline of add's negated if once and add's
    counted.add(test, 0).
    Survivors are counted by identity, as two mutants can make the same
    change in one function. A survivor beyond the baseline is new; a
    baseline entry beyond the survivors is stale, killed now, and must
    leave the baseline, so the baseline names exactly what survives."""
    new, stale = run_mutants.against_baseline(
        [ADD_NONE, TOTAL_NONE, ADD_NONE], [ADD_NONE, ADD_ZERO]
    )
    assert (new, stale) == ([ADD_NONE, TOTAL_NONE], [ADD_ZERO])


def test_5d29a70c():
    """Only a mutant its tests killed passes. One that timed out fails, as
    a timeout cannot tell a mutant that loops from tests that are slow.
    Each other status that a job can end with fails too."""
    from mutmut.stats import status_by_exit_code

    statuses = {*status_by_exit_code.values(), "no tests", "harness failed"}
    assert {each for each in statuses if not run_mutants.fails(each)} == {
        "killed"
    }
    assert run_mutants.fails("timeout")


@pytest.mark.parametrize(
    ("seconds", "limit"),
    [(0.0, 2), (0.05, 3), (1.46, 10), (23.12, 118), (40.03, 203)],
)
def test_5d29a70d(seconds, limit):
    """Example: the unmutated seconds of the tests of five mutants, from
    none to _decides' 164 tests.
    A job may take five times its tests' seconds, and two seconds more,
    in whole seconds, before it times out. Jobs that ran all their tests
    under a full parallel load took at most 2.8 times their tests'
    seconds, with less than half a second more for the smallest."""
    assert run_mutants.wall_limit(seconds) == limit


def test_5d29a705():
    """A job whose harness raised has a status of its own, not one of
    mutmut's, as it says nothing of the mutant."""
    assert run_mutants.status(run_mutants.HARNESS_FAILED) == "harness failed"
    assert run_mutants.status(1) == "killed"
    assert run_mutants.status(0) == "survived"
