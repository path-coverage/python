"""The path_coverage_counts command: counts each function's paths from its
source alone, as a run's flows count them, without running anything."""

import argparse
import json
import math
import sys
from pathlib import Path

from . import method_machine, method_statements, naming, summary
from .source_file import File


BAR_WIDTH = 60


def main(argv):
    """Prints the path counts of the functions in the files argv names, as
    _parser reads it: as a table, or with --json each function as counted
    lists it. Returns the exit status, 0."""
    options = _parser().parse_args(argv)
    found = counted(Path(options.source_root), options.paths, options.omit)
    if options.json:
        print(json.dumps(found))
        return 0
    counts = [entry["paths"] for entry in found]
    lines = table(counts, _chosen_bounds(options.buckets, counts))
    if options.max_paths is not None:
        lines.append(over(counts, options.max_paths))
    print("\n".join(lines))
    return 0


def command():
    """The installed path_coverage_counts script's entry point."""
    sys.exit(main(sys.argv[1:]))


def _parser():
    """The parser of path_coverage_counts' arguments."""
    parser = argparse.ArgumentParser(
        prog="path_coverage_counts",
        description="Counts each function's paths from its source alone,"
        " as a run's flows count them, without running anything.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Example:\n"
        "  path_coverage_counts --max-paths 16 --omit 'src/scripts/**' . src",
    )
    parser.add_argument(
        "--json", action="store_true", help="list each function's count in JSON"
    )
    parser.add_argument(
        "--max-paths",
        type=int,
        help="end the table with how many functions have more paths than this",
    )
    parser.add_argument(
        "--buckets",
        type=_edges,
        help="comma-separated ascending upper edges, eg 1,2,4,8,16,100;"
        " counts above the last go in a last bucket (default: powers of 2)",
    )
    parser.add_argument(
        "--omit",
        action="append",
        default=[],
        metavar="GLOB",
        help="skip files this glob matches, relative to source_root, as a"
        " run's skip globs do, eg src/scripts/**; repeatable",
    )
    parser.add_argument("source_root", help="the directory the paths are under")
    parser.add_argument(
        "paths", nargs="+", help="files or directories to count"
    )
    return parser


def over(counts, max_paths):
    """The line saying how many of counts are over max_paths, and their
    share."""
    above = sum(1 for count in counts if count > max_paths)
    share = 100 * above / len(counts)
    return (
        f"functions: {len(counts):,}  over {max_paths}: {above:,}"
        f" ({share:.1f}%)"
    )


def _edges(text):
    """The bucket edges --buckets gives, eg [1, 2, 4] of "1,2,4"."""
    return [int(edge) for edge in text.split(",")]


def table(counts, bounds):
    """The lines of a table of counts in buckets, bounds [(low, high),
    ...], each bucket its tally, its share and a bar."""
    rows = [
        (_label(low, high), sum(1 for count in counts if low <= count <= high))
        for low, high in bounds
    ]
    width = max(len(label) for label, _ in [("paths", 0), *rows])
    widest = max(tally for _, tally in rows)
    lines = [f"{'paths':>{width}}  {'functions':>9}  {'%':>5}"]
    for label, tally in rows:
        share = 100 * tally / len(counts)
        bar = "#" * max(round(BAR_WIDTH * tally / widest), min(tally, 1))
        row = f"{label:>{width}}  {tally:>9,}  {share:>5.1f}  {bar}"
        lines.append(row.rstrip())
    return lines


def _chosen_bounds(edges, counts):
    """The table's bounds: a bucket per edge and one above them all when
    --buckets gave edges, else powers of 2 up to the largest of counts."""
    if edges:
        return [*_bounds(edges), (edges[-1] + 1, math.inf)]
    return _bounds(_powers_of_2(max(counts)))


def _powers_of_2(largest):
    """The powers of 2 from 1 up to the first at least largest."""
    edges = [1]
    while edges[-1] < largest:
        edges.append(edges[-1] * 2)
    return edges


def _bounds(edges):
    """[(low, high), ...] of each bucket edges gives, from just above the
    edge before it, or 1, up to its edge, eg (3, 4)."""
    lows = [1] + [edge + 1 for edge in edges[:-1]]
    return list(zip(lows, edges))


def _label(low, high):
    """The counts a bucket holds, eg 3-4, 1 alone, or >16 with no top."""
    if high == math.inf:
        return f">{low - 1:,}"
    return f"{low:,}" if low == high else f"{low:,}-{high:,}"


def counted(root, paths, omit):
    """[{"file", "line", "function", "paths"}, ...] of each function in
    the .py files under each of paths, relative to root, but those an omit
    glob matches, in file then line order."""
    return [
        entry
        for relative in _sources(root, paths)
        if not summary.matches(relative, omit)
        for entry in _file_counts(relative, (root / relative).read_text())
    ]


def _sources(root, paths):
    """Lists, sorted and relative to root, each file paths names and each
    .py file under each directory it names."""
    return sorted(
        str(found.relative_to(root))
        for each in paths
        for found in _files(root / each)
    )


def _files(path):
    """[path] when path is a file, else each .py file under it."""
    return [path] if path.is_file() else path.rglob("*.py")


def _file_counts(relative, text):
    """The entry of each function in text, the source at relative, in line
    order."""
    file = File.whole(relative, text)
    names = method_statements.names(file)
    return sorted(
        (
            {
                "file": relative,
                "line": naming.line_of(decision),
                "function": names[decision],
                "paths": count,
            }
            for decision, count in method_machine.counts(file).items()
        ),
        key=lambda entry: entry["line"],
    )
