import pytest

from path_coverage import naming

PATHS = ["src/fee.py", "src/a:b/fee.py", "C:/repo/src/fee.py"]


@pytest.mark.parametrize("path", PATHS)
def test_a71c3e01(path):
    """Example: the if at line 12, column 8 of fee.py, at a path with no
    colon, a colon in a dir's name, and a Windows drive.
    A name is built from its path, line and column, and taken apart into
    the same three, the line and column as ints, whatever colons the path
    holds."""
    name = naming.name(path, 12, 8)
    assert name == f"{path}:12:8"
    assert naming.parts(name) == (path, 12, 8)
    assert (
        naming.path_of(name),
        naming.line_of(name),
        naming.place_of(name),
    ) == (path, 12, "12:8")


@pytest.mark.parametrize("path", PATHS)
def test_a71c3e02(path):
    """Example: the if at place 12:8, within fee.py, at a path with no
    colon, a colon in a dir's name, and a Windows drive.
    A place is built from its line and column and taken apart into them;
    a place in a file at path is that file's name for it."""
    place = naming.place(12, 8)
    assert place == "12:8"
    assert naming.place_parts(place) == (12, 8)
    assert naming.at(path, place) == naming.name(path, 12, 8)
