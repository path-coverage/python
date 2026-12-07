"""Which tests reached given lines of a file, read from a saved report: the
tests to run against a change to those lines, eg a mutant, as only they
could tell it apart."""

import ast

from path_coverage import naming, tally
from path_coverage.tally import NO_TEST


def reached_by(report, path, source, lines):
    """The ids of the tests that reached lines of source, as a set. source
    is the text of the file path, and report is a saved path_coverage
    report counting them. Each line stands for the innermost statement
    holding it, as the report keys
    a statement only at its start; of statements on one line, the first,
    which holds the others. What ran outside every test is no test to run,
    so it is left out. ValueError names a line inside no statement."""
    statements = [
        (node.lineno, node.end_lineno, node.col_offset)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.stmt)
    ]
    tests = set()
    for line in lines:
        holding = [each for each in statements if each[0] <= line <= each[1]]
        if not holding:
            raise ValueError(f"{path}:{line} is in no statement")
        first, _, column = min(
            holding, key=lambda each: (each[1] - each[0], each[2])
        )
        listed = report["reached"].get(naming.name(path, first, column), {})
        tests.update(tally.read(listed, report["tests"]).by_test)
    tests.discard(NO_TEST)
    return tests
