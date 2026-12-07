from path_coverage import manifest, paths_report


def test_7c4d9a01():
    """Example: ship, returning an and whose first leaf is a call written
    over three lines; its last operand, returned untested, is no leaf.
    A leaf's text is all of it, its lines joined by their own line
    breaks, the line between its first and last whole."""
    source = (
        "def ship(order, member):\n"
        "    return (\n"
        "        order.paid(\n"
        "            member,\n"
        "        )\n"
        "        and member\n"
        "    )\n"
    )
    files = {"k.py": (source, manifest.decisions(source, "k.py"))}
    assert paths_report.texts(files) == {
        "k.py:6:8": ["order.paid(\n            member,\n        )"],
    }


def test_7c4d9a02():
    """Example: label, returning "é" if a else "e", its one path taken once.
    A leaf's span counts its columns in characters, as decision names do,
    so the é before it, two bytes in UTF-8, counts one."""
    source = 'def label(a):\n    return "é" if a else "e"\n'
    files = {"k.py": (source, manifest.decisions(source, "k.py"))}
    taken = [{"path": [True], "tests": 1}]
    assert paths_report.of({"k.py:2:15": taken}, files) == {
        "k.py:2:15": {"leaves": [["2:18", "2:19"]], "taken": taken},
    }
