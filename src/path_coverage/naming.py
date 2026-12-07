"""Names and places. A name, "path:line:column", names what starts at a
place in a covered file: the path relative to the root, the line 1-based,
the column 0-based, in characters. A place, "line:column", is the same
within one file. Every name and place is built and taken apart here, from
the right, so a path holding colons, eg C:/repo, reads one way everywhere."""


def name(path, line, column):
    """The name of what starts at line and column of the file at path."""
    return f"{path}:{line}:{column}"


def place(line, column):
    """The place, within its file, of what starts at line and column."""
    return f"{line}:{column}"


def at(path, place):
    """The name of what starts at place, a "line:column", in the file at
    path."""
    return f"{path}:{place}"


def parts(name):
    """(path, line, column) of name, the line and column as ints."""
    path, line, column = name.rsplit(":", 2)
    return path, int(line), int(column)


def place_parts(place):
    """(line, column) of place, a "line:column", as ints."""
    line, column = place.split(":")
    return int(line), int(column)


def path_of(name):
    """The path of the file name is in."""
    return parts(name)[0]


def line_of(name):
    """The line, an int, name starts on."""
    return parts(name)[1]


def place_of(name):
    """The place, "line:column", name starts at within its file."""
    return place(*parts(name)[1:])
