"""Name each docstring problem of the defs and classes in the Python files
under src, test and bin: a def or class with no docstring, or a docstring
that is hard to read, as bin/docstring_verdicts.py judges it.

Usage: .venv/bin/python bin/check_docstrings.py [-h]

Prints each as <path>:<line> <name>: <problem>, and exits 1. With none, it
prints how many docstrings it read, and exits 0. Run it from the repo root,
with a Python that has spaCy (pip install '.[docstrings]').

Options:
  -h    Show this help

Example:
  .venv/bin/python bin/check_docstrings.py
"""

import ast
import sys
from pathlib import Path

import docstring_verdicts

ROOT = Path(__file__).resolve().parent.parent
TREES = ("src", "test", "bin")
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def problems(path, text):
    """(line, name, problem) of each docstring problem of the defs and
    classes in text, the source of path, in the order ast.walk finds them."""
    return [
        (node.lineno, node.name, problem)
        for node in ast.walk(ast.parse(text, str(path)))
        if isinstance(node, DEFS)
        for problem in _docstring_problems(node)
    ]


def _docstring_problems(node):
    """The problems of node's docstring: having none is one, else each that
    docstring_verdicts finds in it."""
    docstring = ast.get_docstring(node)
    if docstring is None:
        return ["has no docstring"]
    else:
        return docstring_verdicts.docstring_problems(docstring)


def main(argv):
    """Print each docstring problem under TREES and return 1; with none,
    say how many defs and classes were read, and return 0."""
    if argv == ["-h"]:
        print(__doc__)
        return 0
    paths = [
        path for tree in TREES for path in sorted((ROOT / tree).rglob("*.py"))
    ]
    texts = {path: path.read_text() for path in paths}
    lines = [
        f"{path.relative_to(ROOT)}:{line} {name}: {problem}"
        for path, text in texts.items()
        for line, name, problem in problems(path, text)
    ]
    for line in lines:
        print(line)
    if lines:
        return 1
    else:
        count = sum(
            isinstance(node, DEFS)
            for text in texts.values()
            for node in ast.walk(ast.parse(text))
        )
        print(
            f"Docstrings: {count} defs and classes in {len(paths)} files,"
            " no problem."
        )
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
