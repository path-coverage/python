"""Adds several runs' results together, so a report shows only the gaps
that every run left. Counts are Tallies, summed test by test: a union that
de-duplicates, as coverage.py's combine does for lines, would lose them."""

from .tally import Tally


def merge(runs):
    """The operands of runs, each as result.operands gives them. It adds each
    operand's truthy and falsy Tallies across them, so a gap shows only when
    every run left it. An operand's "only", the one outcome its form allows,
    is kept as the first run to list it has it."""
    merged = {}
    for run in runs:
        for decision, operands in run.items():
            if decision not in merged:
                merged[decision] = [dict(counts) for counts in operands]
                continue
            for total, counts in zip(merged[decision], operands):
                total["truthy"] += counts["truthy"]
                total["falsy"] += counts["falsy"]
    return merged


def merge_paths(runs):
    """The paths of runs, each as result.paths gives them. It adds each path's
    Tally across them, in the order that the paths first appear."""
    merged = {}
    for run in runs:
        for decision, paths in run.items():
            totals = merged.setdefault(decision, {})
            for each in paths:
                key = tuple(each["path"])
                totals[key] = totals.get(key, Tally()) + each["tests"]
    return {
        decision: [
            {"path": list(path), "tests": counted}
            for path, counted in totals.items()
        ]
        for decision, totals in merged.items()
    }


def merge_ways(runs):
    """The ways of runs (each as Evaluations.ways has them) with each way's
    Tally of calls added across them, in the order the ways first
    appear."""
    merged = {}
    for run in runs:
        for entry, walked in run.items():
            totals = merged.setdefault(entry, {})
            for way, counted in walked.items():
                totals[way] = totals.get(way, Tally()) + counted
    return merged
