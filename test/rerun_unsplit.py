"""Run each test a second time, with the original of every function being
split live, while any split is unproven, so the same tests prove the
splits behave as their originals did. test/conftest.py registers the hook.

Every test runs again, rather than only those reaching a split: finding
which tests reach one would need a sys.monitoring tool of its own, and a
tool claimed and freed around each test changes which events the
self-coverage run's own tool is given, losing the ways it records."""

from contextlib import contextmanager

import pytest
from _pytest.runner import runtestprotocol

from unproven_splits import UNPROVEN_SPLITS


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_protocol(item, nextitem):
    """Runs the test as pytest would, then again with every original live
    while any split is registered, logging every run's reports; True, as
    the test is run."""
    hook = item.ihook
    hook.pytest_runtest_logstart(nodeid=item.nodeid, location=item.location)
    reports = runs_with_each_version(
        lambda: runtestprotocol(item, nextitem=nextitem, log=False),
        UNPROVEN_SPLITS,
    )
    for report in reports:
        hook.pytest_runtest_logreport(report=report)
    hook.pytest_runtest_logfinish(nodeid=item.nodeid, location=item.location)
    return True


def runs_with_each_version(run, pairs):
    """The list that run returns, then, when pairs, (split, original) pairs,
    holds any, the list that it returns run again with every original live."""
    results = run()
    if pairs:
        with _originals_live(pairs):
            results = results + run()
    return results


@contextmanager
def _originals_live(pairs):
    """Makes every call of each split of pairs, (split, original) pairs,
    run its original's code for the duration of the with block, including
    calls through names imported before it began."""
    codes = [(split, split.__code__) for split, _ in pairs]
    for split, original in pairs:
        split.__code__ = original.__code__
    try:
        yield
    finally:
        for split, code in codes:
            split.__code__ = code
