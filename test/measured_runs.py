"""Runs of instrumented source, so the tests comparing monitor mode with
rewrite mode measure each mode's run the same way."""

import itertools

from path_coverage import inserted_records, monitor, scopes
from path_coverage.evaluations import Evaluations


def counted_on_truths(instrument, source):
    """(reached, ways, decision paths) of source measured by instrument,
    monitor's or rewrite's, its run(a, b, c) called with every three
    truths."""
    found = measured_run(instrument, source, _on_truths)
    return found.reached, found.ways, found.decision_paths


def _on_truths(namespace):
    """Calls the run namespace defines with every three truths."""
    for truths in itertools.product((False, True), repeat=3):
        namespace["run"](*truths)


def measured_run(instrument, source, calls, path="k.py"):
    """The Evaluations measuring source, the file path, instrumented by
    instrument, monitor's or rewrite's, and run as a module, once calls
    has been handed the module's namespace to call what it defines, every
    event rebuilt and every open run closed."""
    evaluations = Evaluations()
    code, record = instrument(
        source, path, path, evaluations, monitor.compiled, scopes.whole(source)
    )
    namespace = {inserted_records.NAME: record}
    exec(code, namespace)  # noqa: S102 - running the measured code is the point
    calls(namespace)
    evaluations.flush()
    evaluations.close()
    return evaluations
