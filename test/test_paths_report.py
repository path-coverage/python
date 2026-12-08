from path_coverage import paths_report
from path_coverage.source_file import File
from sources import source_of


def test_7c4d9a01():
    """Example: ship, returning an and whose first leaf is a call written
    over three lines; its last operand, returned untested, is no leaf.
    A leaf's text is all of it, its lines joined by their own line
    breaks, the line between its first and last whole."""
    source = source_of(
        "def ship(order, member):",
        "    return (",
        "        order.paid(",
        "            member,",
        "        )",
        "        and member",
        "    )",
    )
    files = {"k.py": File.whole("k.py", source)}
    assert paths_report.texts(files) == {
        "k.py:6:8": ["order.paid(\n            member,\n        )"],
    }


def test_7c4d9a02():
    """Example: label, returning "é" if a else "e", its one path taken once.
    A leaf's span counts its columns in characters, as decision names do,
    so the é before it, two bytes in UTF-8, counts one."""
    source = source_of(
        "def label(a):",
        '    return "é" if a else "e"',
    )
    files = {"k.py": File.whole("k.py", source)}
    taken = [{"path": [True], "tests": 1}]
    assert paths_report.of({"k.py:2:15": taken}, files) == {
        "k.py:2:15": {"leaves": [["2:18", "2:19"]], "taken": taken},
    }
