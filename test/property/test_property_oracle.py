import json
import sys
from collections import Counter

import pytest

import oracle
from function_grammar import FunctionGrammar

import path_coverage

SEEDS = range(1, 121)


def _generated(root, seeds, held=False):
    """{seed: (FunctionGrammar, source)} for each of seeds, each function
    held or not, each source written into root as generated_{seed}.py."""
    found = {}
    for seed in seeds:
        grammar = FunctionGrammar(seed, held=held)
        found[seed] = (grammar, grammar.source())
        (root / f"generated_{seed}.py").write_text(found[seed][1])
    return found


def _calls(run, grammar):
    """[value, trace] of run, the function grammar generated, on every
    combination of its leaf parameters' values, each with spies."""
    return [
        oracle.traced(run, grammar.spies, values)
        for values in oracle.combinations(grammar.leaves)
    ]


def _plainly(source):
    """The run function source defines, compiled with no path coverage."""
    namespace = {}
    exec(compile(source, "plain.py", "exec"), namespace)  # noqa: S102 - running generated code is the point
    return namespace["run"]


def _covered(root, seeds):
    """({seed: the run function of generated_{seed}.py in root, imported
    under path coverage}, the function that writes its report into root),
    each module then taken out of sys.modules."""
    exits = []
    names = [f"generated_{seed}" for seed in seeds]
    path_coverage.start(
        root=root,
        cover=["*.py"],
        coverage_dir=root,
        report=[],
        on_exit=exits.append,
    )
    sys.path.insert(0, str(root))
    try:
        runs = {seed: __import__(name).run for seed, name in zip(seeds, names)}
    finally:
        path_coverage.stop()
        sys.path.remove(str(root))
        for name in names:
            sys.modules.pop(name)
    return runs, exits[0]


def test_b61d3f01(tmp_path):
    """Every function FunctionGrammar generates from SEEDS, called with
    spies on every combination of its leaves' values, returns or raises,
    and logs each leaf and statement, in order, exactly as it does compiled
    plainly. Path coverage evaluates no leaf twice, skips none, runs none
    out of order, and skips no statement."""
    _assert_runs_as_plainly(_generated(tmp_path, SEEDS), tmp_path)


@pytest.mark.parametrize("seed", SEEDS)
def test_b61d3f03(tmp_path, seed):
    """As b61d3f01, for the function FunctionGrammar generates held from
    seed, one case per seed of SEEDS: its first statement a while, a for or
    a try whose statements start with an if or a match."""
    _assert_runs_as_plainly(_generated(tmp_path, [seed], held=True), tmp_path)


def _assert_runs_as_plainly(generated, root):
    """Each of generated, imported from root under path coverage, called on
    every combination of its leaves' values, returns or raises and logs
    exactly as it does compiled plainly."""
    plain = {
        seed: _calls(_plainly(source), grammar)
        for seed, (grammar, source) in generated.items()
    }
    runs, _ = _covered(root, list(generated))
    assert {
        seed: _calls(runs[seed], grammar)
        for seed, (grammar, _) in generated.items()
    } == plain


def test_b61d3f02(tmp_path):
    """Every function FunctionGrammar generates from SEEDS is called with
    spies on every combination of its leaves' values. The paths that each
    decision took, as the oracle derives them from each call's trace, are
    counted in path_coverage.json exactly, decision by decision, and the
    runs of each statement that the marks say ran, in reached."""
    _assert_counted_exactly(_generated(tmp_path, SEEDS), tmp_path)


@pytest.mark.parametrize("seed", SEEDS)
def test_b61d3f04(tmp_path, seed):
    """As b61d3f02, for the function FunctionGrammar generates held from
    seed, one case per seed of SEEDS. Statements starting where their first
    decision does are never taken for it, so each decision's paths are
    still counted exactly."""
    _assert_counted_exactly(_generated(tmp_path, [seed], held=True), tmp_path)


def _assert_counted_exactly(generated, tmp_path):
    """The paths of each decision of generated, imported from tmp_path under
    path coverage and called on every combination of its leaves' values,
    and the runs of each statement, are counted exactly as the oracle
    derives them from the calls' traces."""
    runs, write = _covered(tmp_path, list(generated))
    oracles = []
    for seed, (grammar, source) in generated.items():
        oracles.append(oracle.Oracle(source, f"generated_{seed}.py"))
        for values, (_, trace) in zip(
            oracle.combinations(grammar.leaves), _calls(runs[seed], grammar)
        ):
            oracles[-1].add(values, trace)
    write()
    report = json.loads((tmp_path / "path_coverage.json").read_text())
    taken = {
        decision: {
            tuple(path["path"]): sum(path["tests"].values())
            for path in each["taken"]
            if path["tests"]
        }
        for decision, each in report["paths"].items()
    }
    counted = {
        name: sum(tallied.values())
        for name, tallied in report["reached"].items()
    }
    derived = {
        name: dict(counts)
        for each in oracles
        for name, counts in each.counts.items()
    }
    reached = sum((each.reached for each in oracles), Counter())
    assert (
        {decision: paths for decision, paths in taken.items() if paths},
        counted,
    ) == (derived, dict(reached))
