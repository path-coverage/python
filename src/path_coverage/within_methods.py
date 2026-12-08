"""The JSON report's flows: each function's flow and each top flow, as its
file's page draws it, so a reader, a tool or an AI, finds a flow's gap
without the page."""

import ast

from . import naming, paths_tree, method_machine, method_statements, ways_report
from .parents import parents
from .scopes import MODULE_NAME
from .tally import Tally

# The most paths a function may have and still be checked, by default.
MAX_PATHS = 4096
# The most max paths may be. Sequential choices multiply a function's paths
# into the billions; analysing each path costs about 2.2 microseconds and
# 110 bytes of JSON per step, so this cap keeps analysing each function's
# paths to about 2 seconds and 120 MB of JSON.
PATHS_CAP = 65536


def of(files, paths, counted, loops=False, max_paths=MAX_PATHS):
    """{flow decision: flow} of every flow in files, {path relative to root:
    source_file.File}. It gives each function's, by its def's decision,
    then each top flow's, by its first decision, as flow gives them. paths
    is as result gives them, loops and max_paths as
    function_flows has them. counted is (reached, ways), as
    Evaluations.ways has them: reached gives each statement's Tally of
    runs, None when not known; ways gives each function's ways taken.
    Example: {"k.py:1:0": {"name": "ship", "first": 1, "last": 3,
    "ways": 2, "calls": Tally({"(no test)": 1}),
    "rows": [...], "taken": [...]}}."""
    listed = {}
    for file in files.values():
        listed.update(function_flows(file, paths, counted, (loops, max_paths)))
        listed.update(top_flows(file, paths))
    return listed


def tree(files):
    """{path: {flow "line:col": {row "line:col": place}}} of every flow in
    files, as of lists them, each row placed as paths_tree places it: how
    the rows of each flow nest."""
    nested = {}
    for path, file in files.items():
        flows = paths_tree.of(file)
        for rows in statements(file).values():
            flows[_top_name(rows)] = paths_tree.nested(file, rows)
        nested[path] = {
            naming.place_of(decision): rows for decision, rows in flows.items()
        }
    return nested


def function_flows(file, paths, counted, limits=(False, MAX_PATHS)):
    """The flows of each function in file, a source_file.File, as of gives
    them. Each counts its calls, its entry's Tally of runs, empty
    when never called, None when not known, and lists the ways its calls
    took, as ways_report.taken gives them, none when never called. limits is
    (loop_forks, max_paths): its loops forks in its ways only when
    loop_forks is True, as method_machine.ways has it; a function with
    more ways than max_paths lists none of them, covered or gaps."""
    loop_forks, max_paths = limits
    counts = method_machine.counts(file, loops=loop_forks)
    over = {decision for decision, count in counts.items() if count > max_paths}
    listed = method_machine.ways(file, skipping=over, loops=loop_forks)
    titled = _Titled(file, paths, counted)
    flows = {}
    for decision, rows in method_statements.of(file).items():
        if decision in over:
            flows[decision] = titled.titled_flow(
                decision, rows, counts[decision]
            )
        else:
            flows[decision] = titled.titled_flow(
                decision, rows, len(listed[decision]["possible"])
            )
            flows[decision].update(
                _listed_ways(
                    listed[decision], titled.ways.get(decision, {}), loop_forks
                )
            )
    return flows


class _Titled:
    """What titles each function flow of one source file: its rows' names
    and last lines, its loops, and the statements and ways its run
    reached."""

    def __init__(self, file, paths, counted):
        """The names, last lines and loops of file's functions; paths as
        result gives them; counted (reached, ways), as function_flows has
        it."""
        self.names = method_statements.names(file)
        self.lasts = method_statements.lasts(file)
        self.loops = method_statements.loops(file)
        self.paths = paths
        self.reached, self.ways = counted

    def titled_flow(self, decision, rows, count):
        """The flow of the function that decision names, its rows rows and its
        ways count, as flow gives it. It holds the ways its calls took and the
        passes each of its loops took; its calls are None when not known."""
        calls = (
            None
            if self.reached is None
            else self.reached.get(decision, Tally())
        )
        title = (
            self.names[decision],
            naming.line_of(decision),
            self.lasts[decision],
            count,
            calls,
        )
        found = flow(
            decision,
            title,
            rows,
            method_statements.taken(rows, self.paths, self.reached),
        )
        found["taken"] = ways_report.taken(self.ways.get(decision, {}))
        found["passes"] = {
            ways_report.at(loop): ways_report.taken(self.ways.get(loop, {}))
            for loop in self.loops[decision]
        }
        return found


def _listed_ways(listed, taken, loop_forks):
    """{"covered", "gaps", "impossible", "impossible_taken"} of a function
    whose ways listed has, as method_machine.ways gives them, taken being
    its ways as its calls took them. They hold each possible way witnessed,
    with the tests that took it, each never witnessed, each impossible one,
    and each impossible one witnessed."""
    possible = listed["possible"]
    seen = {}
    for way, counted in taken.items():
        for each in method_machine.witnessed(way, loop_forks):
            seen[each] = seen.get(each, Tally()) + counted
    impossible = listed["impossible"]
    return {
        "covered": _covered(possible, seen),
        "gaps": _unseen(possible, seen),
        "impossible": [ways_report.way(way) for way in impossible],
        "impossible_taken": _seen(impossible, seen),
    }


def _covered(possible, seen):
    """Each of possible, ways, that seen, {way: Tally}, holds, with the
    tests that took it."""
    return [
        {"way": ways_report.way(way), "tests": seen[way]}
        for way in possible
        if way in seen
    ]


def _unseen(ways, seen):
    """Each of ways that seen, {way: Tally}, does not hold, as
    ways_report.way writes it."""
    return [ways_report.way(way) for way in ways if way not in seen]


def _seen(ways, seen):
    """Each of ways that seen, {way: Tally}, holds, as ways_report.way
    writes it."""
    return [ways_report.way(way) for way in ways if way in seen]


def top_flows(file, paths):
    """The top flows of file: one for each statement outside every
    function holding decisions, as statements gives them. Each is named
    as _top_name names it and titled as _titled says, over its decisions'
    lines. Its calls are None, as no call runs it."""
    ways = method_machine.top_counter(file)
    found = {}
    for statement, rows in statements(file).items():
        decision = _top_name(rows)
        lines = [file.decisions[row.decision].lines for row in rows]
        first = min(first for first, _ in lines)
        last = max(last for _, last in lines)
        title = (_titled(file, statement), first, last, ways(rows), None)
        found[decision] = flow(
            decision, title, rows, method_statements.taken(rows, paths)
        )
    return found


def _top_name(rows):
    """A top flow's name: that of the first decision of rows, a statement's
    top rows in the order written. A def's flow is named by its def, and
    no decision starts there, so the two never share a name, even for a
    default on a def's line, eg k.py:13:19."""
    return rows[0].decision


def statements(file):
    """{statement node: its top rows} of file. It puts each top row, as
    method_statements.top_rows gives it, under the innermost statement of
    file's tree holding its decision: where a decision is, the tree says,
    whatever lines it crosses. Example: {the Assign of RATE = 2 if FAST
    else 1: [the ternary's row]}."""
    holding = parents(file.tree)
    grouped = {}
    for row in method_statements.top_rows(file):
        node = file.nodes[row.decision]
        while not isinstance(node, ast.stmt):
            node = holding[node]
        grouped.setdefault(node, []).append(row)
    return grouped


def _titled(file, statement):
    """The title of the top flow of statement, from the code that runs it,
    as file.evaluating says. A class body gives its class's name; the
    module gives file, as for a class's bases or a def's defaults."""
    name, _ = file.evaluating[statement]
    return "file" if name == MODULE_NAME else name


def flow(decision, title, rows, taken):
    """The flow at decision, its title (name, first, last, ways, calls), and
    a row for each of rows, Statements, with its taken, as
    method_statements.taken gives them. The flow is titled name, from line
    first to line last. ways is the ways that one call can go through it,
    as method_machine counts them; calls is the Tally of its calls, None for
    a top flow or when not known."""
    name, first, last, ways, calls = title
    listed = [_row(statement, count) for statement, count in zip(rows, taken)]
    return {
        "name": name,
        "first": first,
        "last": last,
        "ways": ways,
        "calls": calls,
        "rows": listed,
    }


def _row(statement, count):
    """A flow's row: statement's line:column, as its page labels it, its
    top, its paths, count, how many were taken, and its decision, None for a
    statement that is no decision."""
    return {
        "at": method_statements.label(statement),
        "top": statement.top,
        "paths": statement.paths,
        "taken": count,
        "decision": statement.decision,
    }
