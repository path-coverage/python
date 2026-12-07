"""What the reports say about each decision's paths beyond their counts, worked
out from each covered file's source: where each leaf is, and what it says."""


def of(paths, files):
    """{decision: {"leaves": [...], "taken": [...]}}: taken is each path and its
    count, as result.paths gives them, and leaves each leaf's
    ["line:col", "line:col"] span, so a tool can recover each leaf exactly.
    files is {path: source_file.File}."""
    spans = _each_decision(files, _spans)
    return {
        decision: {"leaves": spans[decision], "taken": taken}
        for decision, taken in paths.items()
    }


def texts(files):
    """{decision: [each leaf's source text]} for every decision in files."""
    return _each_decision(files, lambda file, leaf: _segment(file.text, leaf))


def _each_decision(files, of_leaf):
    """{decision: [of_leaf(file, leaf) for each leaf]} for every decision in
    files, each file the File holding it."""
    return {
        decision: [of_leaf(file, leaf) for leaf in condition.leaves()]
        for file in files.values()
        for decision, condition in file.decisions.items()
    }


def _spans(file, leaf):
    """leaf's ["line:col", "line:col"] in file, each column counted in
    characters from 0, as decision names count them."""
    return [
        file.columns.place(leaf.line, leaf.col),
        file.columns.place(leaf.end_line, leaf.end_col),
    ]


def _segment(source, leaf):
    """The source text leaf spans, which may run over several lines."""
    return segment(source, leaf.line, leaf.col, leaf.end_line, leaf.end_col)


def segment(source, line, col, end_line, end_col):
    """The source text from line, col to end_line, end_col, lines counted
    from 1 and columns in UTF-8 bytes from 0, as ast counts them."""
    lines = source.encode().splitlines(keepends=True)
    if line == end_line:
        return lines[line - 1][col:end_col].decode()
    parts = [
        lines[line - 1][col:],
        *lines[line : end_line - 1],
        lines[end_line - 1][:end_col],
    ]
    return b"".join(parts).decode()
