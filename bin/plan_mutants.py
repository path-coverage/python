"""Plans the run of the mutants bin/run_mutants.py generated into mutants/:
for each, the tests that path_coverage's report says reached the lines of
src/ it changes, as only they could kill it, and a description of it, for
a reader to write the test a surviving mutant needs.

It imports path_coverage, from src/, so it runs in a process of its own:
bin/run_mutants.py, which runs the tests on the mutated copy, must never
have the original imported."""

import argparse
import ast
import difflib
import functools
import io
import json
import re
import sys
from pathlib import Path

from path_coverage.reaching import reached_by

ROOT = Path(__file__).resolve().parent.parent

# What mutmut puts between a method's class and its name, eg x|Tally|total
# with this character as each |.
CLASS_SEPARATOR = chr(0x01C1)

FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)

EXAMPLE = """\
example:
  bin/plan_mutants.py reports/paths/path_coverage.json mutants/plan.json
"""


def main(argv):
    """Writes the plan of every mutant in mutants/ to the file argv names,
    from the report it names."""
    parser = argparse.ArgumentParser(
        prog="bin/plan_mutants.py",
        description=__doc__,
        epilog=EXAMPLE,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "report", help="the path_coverage.json of a run of the core suite"
    )
    parser.add_argument("plan", help="the JSON file to write the plan to")
    args = parser.parse_args(argv)
    report = json.loads(Path(args.report).read_text())
    planned = plan(
        _mutants(ROOT / "mutants"),
        lambda path: (ROOT / path).read_text(),
        lambda path: (ROOT / "mutants" / path).read_text(),
        report,
    )
    Path(args.plan).write_text(json.dumps(planned, indent=2))


def _mutants(mutants):
    """(src file, key) of every mutant, in file order, as the .meta file
    mutmut writes beside each module under mutants lists them. The file is
    where the .meta sits, never guessed from the key's module name, which
    a package's __init__ shares with the package."""
    return [
        (meta.relative_to(mutants).with_suffix("").as_posix(), key)
        for meta in sorted((mutants / "src").rglob("*.py.meta"))
        for key in json.loads(meta.read_text())["exit_code_by_key"]
    ]


def plan(mutants, src_of, module_of, report):
    """[{key, tests, description, identity}] for each (src file, key) in
    mutants: the sorted ids of the tests that report, a saved path_coverage
    report, says reached the lines the mutant changes, its description, and
    its identity, its description without its line. src_of(path)
    gives a src file's text, module_of(path) the module mutmut wrote for it."""
    planned = []
    for path, key in mutants:
        mutant = mutant_name(key)
        source = src_of(path)
        change = _changes(source, module_of(path), mutant)
        planned.append(
            {
                "key": key,
                "tests": sorted(
                    reached_by(report, path, source, _lines(change))
                ),
                "description": _described(path, mutant, change),
                "identity": _identity(path, mutant, change),
            }
        )
    return planned


def mutant_name(key):
    """The name, in the module mutmut wrote, of the mutant whose key in
    mutmut's results is key: the key after its module's dotted name."""
    return re.search(rf"\.(x[_{CLASS_SEPARATOR}][^.]+)$", key).group(1)


def changed_lines(src_source, module_source, mutant):
    """The lines of src_source that mutant, in the module mutmut wrote as
    module_source, rewrites."""
    return _lines(_changes(src_source, module_source, mutant))


def description(src_path, src_source, module_source, mutant):
    """Where in src_path mutant changed which function, then the lines it
    took out, each led by -, and those it put in, each led by +."""
    return _described(
        src_path, mutant, _changes(src_source, module_source, mutant)
    )


def _lines(change):
    """The src lines change, as _changes gives it, rewrites."""
    def_line, _, _, opcodes = change
    return [
        def_line + at
        for _, start, end, _, _ in opcodes
        for at in range(start, end)
    ]


def _described(src_path, mutant, change):
    """description of mutant, in src_path, from change, as _changes gives it."""
    def_line, _, _, opcodes = change
    return "\n".join(
        [
            f"{src_path}:{def_line + opcodes[0][1]}: {_name_in_src(mutant)}",
            *_texts(change),
        ]
    )


def _identity(src_path, mutant, change):
    """mutant's description, in src_path, from change, without its line:
    what names it however an edit elsewhere in the file moves it."""
    return "\n".join([f"{src_path}: {_name_in_src(mutant)}", *_texts(change)])


def _texts(change):
    """The lines change, as _changes gives it, took out, each led by -,
    and those it put in, each led by +."""
    _, before, after, opcodes = change
    return [
        text
        for _, start, end, after_start, after_end in opcodes
        for text in [
            *[f"-{line}" for line in before[start:end]],
            *[f"+{line}" for line in after[after_start:after_end]],
        ]
    ]


def _changes(src_source, module_source, mutant):
    """(the line of the def of mutant's function in src_source, the lines of
    that function, those of mutant, the difflib opcodes where they differ)."""
    original, mutated = _original_and_mutant(module_source, mutant)
    before, after = original.splitlines(), mutated.splitlines()
    matcher = difflib.SequenceMatcher(a=before, b=after, autojunk=False)
    opcodes = [
        opcode for opcode in matcher.get_opcodes() if opcode[0] != "equal"
    ]
    def_line = _defs_by_qualified_name(src_source)[_name_in_src(mutant)].lineno
    return def_line, before, after, opcodes


def _original_and_mutant(module_source, mutant):
    """The source of the original function mutant was made from, and of
    mutant given the original's name, so that only the mutation differs."""
    original = re.sub(r"__mutmut_\d+$", "__mutmut_orig", mutant)
    lines, defs = _module_index(module_source)
    mutated = _segment(lines, defs[mutant])
    return (
        _segment(lines, defs[original]),
        mutated.replace(f"def {mutant}(", f"def {original}(", 1),
    )


@functools.cache
def _module_index(module_source):
    """The lines of module_source, a module mutmut wrote, and each function
    in it by name. A module holds a copy of its functions for every mutant,
    so it is parsed once however many of its mutants are planned."""
    lines = io.StringIO(module_source, newline="").readlines()
    defs = {
        node.name: node
        for node in ast.walk(ast.parse(module_source))
        if isinstance(node, FUNCTION_NODES)
    }
    return lines, defs


def _segment(lines, node):
    """The source of node, from lines, its module's, as
    ast.get_source_segment gives it, without splitting the module again.
    Column offsets count UTF-8 bytes, as the ast gives them."""
    first, last = node.lineno - 1, node.end_lineno - 1
    if first == last:
        return (
            lines[first]
            .encode()[node.col_offset : node.end_col_offset]
            .decode()
        )
    head = lines[first].encode()[node.col_offset :].decode()
    tail = lines[last].encode()[: node.end_col_offset].decode()
    return "".join([head, *lines[first + 1 : last], tail])


def _name_in_src(mutant):
    """The name mutant's function has in src: a function's own, or a
    method's as Class.method, from mutmut's name for it."""
    mangled = re.sub(r"__mutmut_\d+$", "", mutant)
    if mangled.startswith(f"x{CLASS_SEPARATOR}"):
        return ".".join(mangled.split(CLASS_SEPARATOR)[1:])
    return mangled.removeprefix("x_")


@functools.cache
def _defs_by_qualified_name(source):
    """Each top-level function in source by its name, and each method of a
    top-level class as Class.method: every function mutmut mutates. A src
    file is parsed once however many of its mutants are planned."""
    defs = {}
    for node in ast.parse(source).body:
        if isinstance(node, FUNCTION_NODES):
            defs[node.name] = node
        if isinstance(node, ast.ClassDef):
            for method in node.body:
                if isinstance(method, FUNCTION_NODES):
                    defs[f"{node.name}.{method.name}"] = method
    return defs


if __name__ == "__main__":
    main(sys.argv[1:])
