import functools

import pytest

import oracle
from function_grammar import FunctionGrammar
from measured_runs import measured_run

from path_coverage import monitor, rewrite

SEEDS = range(1, 121)


def _run_all(namespace, grammar):
    """Calls the run function namespace defines, which grammar generated,
    with spies on every combination of its leaves' values, a raise of its
    Stop ending that call alone."""
    for values in oracle.combinations(grammar.leaves):
        oracle.traced(namespace["run"], grammar.spies, values)


def _measured(instrument, path, source, grammar):
    """The Evaluations of source, the file path grammar generated, measured
    by instrument, monitor's or rewrite's, and run on every combination,
    every way ended."""
    return measured_run(
        instrument, source, functools.partial(_run_all, grammar=grammar), path
    )


def _generated(seeds, held=False):
    """{path: (source, grammar)} of each function FunctionGrammar generates
    from seeds, each held or not."""
    grammars = {
        f"generated_{seed}.py": FunctionGrammar(seed, held=held)
        for seed in seeds
    }
    return {
        path: (grammar.source(), grammar) for path, grammar in grammars.items()
    }


def test_e3f1a702():
    """For every function FunctionGrammar generates from SEEDS, called on
    every combination of its leaves' values, path_coverage counts the same
    in rewrite mode as in monitoring mode. It counts each path of each
    decision, each run of each statement, and each way of each call."""
    _assert_modes_agree(_generated(SEEDS))


@pytest.mark.parametrize("seed", SEEDS)
def test_e3f1a703(seed):
    """As e3f1a702, for the function FunctionGrammar generates held from
    seed, one case per seed of SEEDS, its first statement a while, a for, a
    try, or a try with a finally. Every copy of it that Python compiles,
    for going on, returning and raising, counts as its source does."""
    _assert_modes_agree(_generated([seed], held=True))


def _assert_modes_agree(generated):
    """Each of generated, {path: (source, grammar)}, called on every
    combination of its leaves' values, is counted the same in rewrite mode
    as in monitoring mode: each decision's paths, each statement's runs,
    and each call's ways."""
    modes = [
        {
            path: _measured(instrument, path, *each)
            for path, each in generated.items()
        }
        for instrument in (monitor.instrument, rewrite.instrument)
    ]
    monitored, rewritten = (
        {
            path: (each.decision_paths, each.reached, each.ways)
            for path, each in mode.items()
        }
        for mode in modes
    )
    differing = sorted(
        path for path in generated if rewritten[path] != monitored[path]
    )
    assert (differing, rewritten) == ([], monitored)
