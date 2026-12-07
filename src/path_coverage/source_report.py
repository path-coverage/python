"""What a renderer needs of each covered file beyond the JSON report's
counts, worked out from its source, so it can draw the file's page without
parsing the source itself."""

from . import code_tokens, fold_rows, decision_locations, decision_tree, summary

# The version of the source report's shape.
SCHEMA = 1

# The URL of the schema the source report follows.
SCHEMA_URL = "https://path-coverage.github.io/schemas/v4/path_coverage.source.schema.json"


def of(files, paths, flows, groups):
    """The source report of a run, headed by its schema's URL and version. It
    holds no operators ignored, the covered files of each of groups, {name:
    [glob, ...]} or None, and each top of the rows of flows, {flow decision:
    flow}, coloured. It holds each of files', {path: source_file.File},
    lines and decisions, each decision's paths as paths has them, its fold
    headed by its row's top."""
    rows = [row for flow in flows.values() for row in flow["rows"]]
    tops = {row["decision"]: row["top"] for row in rows}
    shown = {
        path: _file(file.text, file.decisions, paths, tops)
        for path, file in files.items()
    }
    return {
        "$schema": SCHEMA_URL,
        "schema": SCHEMA,
        "ignored": [],
        "groups": {
            name: [path for path in shown if summary.matches(path, globs)]
            for name, globs in (groups or {}).items()
        },
        "labels": {
            top: code_tokens.label_code(top)
            for top in dict.fromkeys(row["top"] for row in rows)
        },
        "files": shown,
    }


def _file(source, decisions, paths, tops):
    """One file's lines and decisions."""
    shown = {
        name: decision(source, decisions, name, paths[name], tops[name])
        for name in decisions
    }
    return {"lines": lines(source), "decisions": shown}


def lines(source):
    """Example: "ok(1)\\n" gives [{"text": "ok(1)", "tokens": [[3, 4, "n"]]}].
    Each line of source: its text and its coloured tokens."""
    return code_tokens.colours(source).each_line()


def decision(source, decisions, name, paths, top):
    """Example: ok(id) and new(id) on line 2 gives span [2, 2].
    The decision named name, of decisions, {name: Condition}, in source: the
    [first, last] lines it spans, from the line its code starts on, and its
    fold's rows. The rows are headed by top, its row's top, with a column for
    each of paths, [{"path", "tests"}], in their order, with no counts."""
    condition = decisions[name]
    span = [condition.extent[0], condition.leaves()[-1].end_line]
    return {"span": span, "fold": _fold(source, condition, paths, top)}


def _fold(source, condition, paths, top):
    """The rows of condition's fold, headed by top, its decision row with no
    counts."""
    tree = decision_tree.node(
        source, condition, [taken["path"] for taken in paths]
    )
    located = decision_locations.located(source, condition, tree)
    else_at = decision_locations.else_at(source, condition)
    own, *rest = fold_rows.rows(
        {**located, "counts": None, "else_at": else_at, "label": top},
        code_tokens.colours(source),
    )
    return [
        {key: value for key, value in own.items() if key != "counts"},
        *rest,
    ]
