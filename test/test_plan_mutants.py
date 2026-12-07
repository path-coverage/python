import importlib.util
from pathlib import Path

from mutmut.mutation.file_mutation import mutate_file_contents

from saved_report import MANIFEST, PATH, REPORT, SOURCE

SPEC = importlib.util.spec_from_file_location(
    "plan_mutants", Path(__file__).parent.parent / "bin" / "plan_mutants.py"
)
plan_mutants = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(plan_mutants)

# The name mutmut gives the mutant of Tally.total, its class and method
# each led by the character mutmut puts between them.
TOTAL_MUTANT = "x{0}Tally{0}total__mutmut_1".format(chr(0x01C1))

# The module mutmut writes for SOURCE: the original of each function, and
# a copy of it for each mutant, eg x_add__mutmut_3, whose if is negated.
MODULE = mutate_file_contents(PATH, SOURCE).code

IF_LINE = "    if counted is None: counted = tallies[at] = Tally()"


def test_c84f1d01():
    """A function's mutant key gives its name in the module mutmut wrote."""
    assert (
        plan_mutants.mutant_name("path_coverage.tally.x_add__mutmut_3")
        == "x_add__mutmut_3"
    )


def test_c84f1d02():
    """A method's mutant key, in a package's __init__, gives its
    class-mangled name, the package's own name being no part of it."""
    assert (
        plan_mutants.mutant_name(f"path_coverage.collector.{TOTAL_MUTANT}")
        == TOTAL_MUTANT
    )


def test_c84f1d03():
    """A function's mutant changes the src lines it rewrites: negating the
    if rewrites line 4."""
    assert plan_mutants.changed_lines(SOURCE, MODULE, "x_add__mutmut_3") == [4]


def test_c84f1d04():
    """A method's mutant changes the src line it rewrites, counted from the
    method's own def, not the class's."""
    assert plan_mutants.changed_lines(SOURCE, MODULE, TOTAL_MUTANT) == [21]


def test_c84f1d05():
    """A mutant is described by where in src it changed which function,
    then the lines it took out and those it put in."""
    assert plan_mutants.description(
        PATH, SOURCE, MODULE, "x_add__mutmut_3"
    ) == "\n".join(
        [
            "src/path_coverage/tally.py:4: add",
            f"-{IF_LINE}",
            "+    if counted is not None: counted = tallies[at] = Tally()",
        ]
    )


def test_c84f1d06():
    """Each mutant is planned, by its src file and key, with its sorted
    tests, its description, and its identity. The identity is the
    description without its line, as an edit elsewhere in the file moves
    the line, and a baseline of survivors must keep naming the mutant.
    A mutant of an if's one-line arm gets the if's tests; a mutant of
    lines that no test reached gets none."""
    mutants = [
        (PATH, "path_coverage.tally.x_add__mutmut_4"),
        (PATH, f"path_coverage.tally.{TOTAL_MUTANT}"),
    ]
    planned = plan_mutants.plan(
        mutants, {PATH: SOURCE}.get, {PATH: MODULE}.get, REPORT
    )
    assert planned == [
        {
            "key": "path_coverage.tally.x_add__mutmut_4",
            "tests": [MANIFEST],
            "description": "\n".join(
                [
                    "src/path_coverage/tally.py:4: add",
                    f"-{IF_LINE}",
                    "+    if counted is None: counted = tallies[at] = None",
                ]
            ),
            "identity": "\n".join(
                [
                    "src/path_coverage/tally.py: add",
                    f"-{IF_LINE}",
                    "+    if counted is None: counted = tallies[at] = None",
                ]
            ),
        },
        {
            "key": f"path_coverage.tally.{TOTAL_MUTANT}",
            "tests": [],
            "description": "\n".join(
                [
                    "src/path_coverage/tally.py:21: Tally.total",
                    "-        return sum(self.by_test.values())",
                    "+        return sum(None)",
                ]
            ),
            "identity": "\n".join(
                [
                    "src/path_coverage/tally.py: Tally.total",
                    "-        return sum(self.by_test.values())",
                    "+        return sum(None)",
                ]
            ),
        },
    ]
