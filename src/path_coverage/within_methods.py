"""The JSON report's flows: each function's flow and each top flow, as its
file's page draws it, so a reader, a tool or an AI, finds a flow's gap
without the page."""

import ast

from . import paths_tree, method_machine, method_statements, ways_report
from .source_lines import lines_of
from .tally import Tally

# The most paths a function may have and still be checked, by default.
MAX_PATHS = 4096
# The most max paths may be. Sequential choices multiply a function's paths
# into the billions; analysing each path costs about 2.2 microseconds and
# 110 bytes of JSON per step, so this cap keeps analysing each function's
# paths to about 2 seconds and 120 MB of JSON.
PATHS_CAP = 65536


def of(files, operands, paths, counted, loops=False, max_paths=MAX_PATHS):
    """{flow decision: flow} of every flow in files, {path relative to root:
    (source, decisions)}. It gives each function's, by its def's decision,
    then each top flow's, by its first line, as flow gives them. operands
    and paths are as result gives them, loops and max_paths as
    function_flows has them. counted is (reached, ways), as
    Evaluations.ways has them: reached gives each statement's Tally of
    runs, None when not known; ways gives each function's ways taken.
    Example: {"k.py:1:0": {"name": "ship", "first": 1, "last": 3,
    "ways": 2, "calls": Tally({"(no test)": 1}),
    "rows": [...], "taken": [...]}}."""
    listed = {}
    for path, (source, decisions) in files.items():
        listed.update(function_flows(source, (path, decisions), paths, counted, (loops, max_paths)))
        lines = lines_of(source, decisions, operands)
        listed.update(top_flows(source, (path, decisions), lines, paths))
    return listed


def tree(files, operands):
    """{path: {flow "line:col": {row "line:col": place}}} of every flow in
    files, as of lists them, each row placed as paths_tree places it: how
    the rows of each flow nest. operands as result gives them."""
    nested = {}
    for path, (source, decisions) in files.items():
        flows = {decision: rows for decision, rows in paths_tree.of(source, path, decisions).items()}
        lines = lines_of(source, decisions, operands)
        for (first, _), rows in spans(source, path, lines).items():
            flows[f"{path}:{first}:0"] = paths_tree.nested(source, decisions, rows)
        nested[path] = {":".join(decision.split(":")[-2:]): rows for decision, rows in flows.items()}
    return nested


def function_flows(source, at, paths, counted, limits=(False, MAX_PATHS)):
    """The flows of each function in source, at being its (path, decisions), as
    of gives them. Each counts its calls, its entry's Tally of runs, empty
    when never called, None when not known, and lists the ways its calls
    took, as ways_report.taken gives them, none when never called. limits is
    (loop_forks, max_paths): its loops forks in its ways only when
    loop_forks is True, as method_machine.ways has it; a function with
    more ways than max_paths lists none of them, covered or gaps."""
    loop_forks, max_paths = limits
    path, _ = at
    counts = method_machine.counts(source, path, loops=loop_forks)
    over = {decision for decision, count in counts.items() if count > max_paths}
    listed = method_machine.ways(source, path, skipping=over, loops=loop_forks)
    titled = _Titled(source, path, paths, counted)
    flows = {}
    for decision, rows in method_statements.of(source, path).items():
        if decision in over:
            flows[decision] = titled.titled_flow(decision, rows, counts[decision])
        else:
            flows[decision] = titled.titled_flow(decision, rows, len(listed[decision]["possible"]))
            flows[decision].update(_listed_ways(listed[decision], titled.ways.get(decision, {}), loop_forks))
    return flows


class _Titled:
    """What titles each function flow of one source file: its rows' names
    and last lines, its loops, and the statements and ways its run
    reached."""

    def __init__(self, source, path, paths, counted):
        """The names, last lines and loops of source's functions, at path;
        paths as result gives them; counted (reached, ways), as
        function_flows has it."""
        self.names = method_statements.names(source, path)
        self.lasts = method_statements.lasts(source, path)
        self.loops = method_statements.loops(source, path)
        self.paths = paths
        self.reached, self.ways = counted

    def titled_flow(self, decision, rows, count):
        """The flow of the function that decision names, its rows rows and its
        ways count, as flow gives it. It holds the ways its calls took and the
        passes each of its loops took; its calls are None when not known."""
        calls = None if self.reached is None else self.reached.get(decision, Tally())
        title = (self.names[decision], self.lasts[decision], count, calls)
        found = flow(decision, title, rows, method_statements.taken(rows, self.paths, self.reached))
        found["taken"] = ways_report.taken(self.ways.get(decision, {}))
        found["passes"] = {ways_report.at(loop): ways_report.taken(self.ways.get(loop, {})) for loop in self.loops[decision]}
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
    return [{"way": ways_report.way(way), "tests": seen[way]} for way in possible if way in seen]


def _unseen(ways, seen):
    """Each of ways that seen, {way: Tally}, does not hold, as
    ways_report.way writes it."""
    return [ways_report.way(way) for way in ways if way not in seen]


def _seen(ways, seen):
    """Each of ways that seen, {way: Tally}, holds, as ways_report.way
    writes it."""
    return [ways_report.way(way) for way in ways if way in seen]


def top_flows(source, at, lines, paths):
    """The top flows of source, at being its (path, decisions), its lines as
    source_lines.lines_of gives them. There is one for each span of lines
    holding decisions outside every function, named for its first line's
    start, titled by its scope, its calls None, as no call runs it."""
    path, decisions = at
    scope = scopes(source)
    ways = method_machine.top_counter(source, path)
    found = {}
    for (first, last), rows in spans(source, path, lines).items():
        decision = f"{path}:{first}:0"
        title = (scope(first), last, ways(rows), None)
        found[decision] = flow(decision, title, rows, method_statements.taken(rows, paths))
    return found


def spans(source, path, lines):
    """{span: its top rows} of source, at path. It puts each top row, as
    method_statements.top_rows gives it, under the span that its line is in,
    as lines, from source_lines.lines_of, give it, since a span's lines
    share one button on the page. Example: {(1, 1): [the ternary's row]}."""
    grouped = {}
    for row in method_statements.top_rows(source, path):
        grouped.setdefault(lines[row.line - 1]["span"], []).append(row)
    return grouped


def scopes(source):
    """A function giving the scope of a line of source: the name of the
    innermost class whose lines hold it; file for a line in none. A scope
    titles a top flow as a def titles a function flow. Example: line 2, in
    class Shop on lines 1 to 9, gives Shop."""
    classes = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.ClassDef)]

    def scope(line):
        """The scope of line, as scopes says."""
        holding = [node for node in classes if node.lineno <= line <= node.end_lineno]
        return max(holding, key=lambda node: node.lineno).name if holding else "file"

    return scope


def flow(decision, title, rows, taken):
    """The flow at decision, its title (name, last, ways, calls), and a row
    for each of rows, Statements, with its taken, as method_statements.taken
    gives them. The flow is titled name, its first line from decision,
    ending on line last. ways is the ways that one call can go through it,
    as method_machine counts them; calls is the Tally of its calls, None for
    a top flow or when not known."""
    name, last, ways, calls = title
    first = int(decision.split(":")[-2])
    listed = [_row(statement, count) for statement, count in zip(rows, taken)]
    return {"name": name, "first": first, "last": last, "ways": ways, "calls": calls, "rows": listed}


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
