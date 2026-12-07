"""The terminal totals of a JSON report, read from its JSON alone, so a
person reads what an AI reading the same JSON finds: the ways covered,
and the functions with more paths than max paths allows."""

from .console_summary import figure


def failed(report):
    """Whether report, a JSON report as a dict, fails: a function in it has
    a path no test took, a path taken that was declared impossible, or
    more paths than its max_paths."""
    listed, over = _functions(report)
    return bool(over) or any(
        flow["gaps"] or flow["impossible_taken"] for flow in listed
    )


def lines(report):
    """The totals lines of report, a JSON report as a dict: its listed
    functions' ways covered out of their ways, then how many functions
    have more paths than its max_paths, each such one failing."""
    listed, over = _functions(report)
    covered = sum(len(flow["covered"]) for flow in listed)
    ways = sum(flow["ways"] for flow in listed)
    return [
        f"Paths: {figure([covered, ways])}",
        f"Functions over --max-paths={report['max_paths']}: {len(over)}",
    ]


def over(report):
    """{where: flow} of report's functions with more paths than its
    max_paths, which list none of their ways. A top flow, run by no call,
    has no taken ways, so is no function."""
    return {
        where: flow
        for where, flow in report["flows"].items()
        if "taken" in flow and "covered" not in flow
    }


def _functions(report):
    """(listed, over) of report's function flows: those listing their ways,
    and those with more paths than its max_paths, as over gives them."""
    listed = [flow for flow in report["flows"].values() if "covered" in flow]
    return listed, list(over(report).values())
