from path_coverage import code_tokens
from sources import source_of


def test_c0d7e301():
    """Example: a string over lines 1 to 3.
    A token over many lines is coloured on each line it reaches."""
    assert code_tokens.of(source_of('x = """a', "b", 'c"""')) == {
        1: [[4, 8, "s"]],
        2: [[0, 1, "s"]],
        3: [[0, 4, "s"]],
    }


def test_c0d7e303():
    """Example: a string over lines 1 to 3, its line 2 empty.
    An empty line holds none of the string's characters, so has no range."""
    assert code_tokens.of(source_of('x = """a', "", 'c"""')) == {
        1: [[4, 8, "s"]],
        3: [[0, 4, "s"]],
    }


def test_c0d7e304():
    """Example: f"hi {n}!".
    An f-string's start and its text before {n} are tokens of their own,
    but touch and are both strings, so are coloured as one range; so are
    its text after {n} and its end."""
    assert code_tokens.of(source_of('x = f"hi {n}!"')) == {
        1: [[4, 9, "s"], [12, 14, "s"]]
    }


def test_c0d7e305():
    """Example: x = 1#one, a comment written right after code.
    The number and the comment touch but are of different classes, so each
    keeps a range of its own."""
    assert code_tokens.of(source_of("x = 1#one")) == {
        1: [[4, 5, "n"], [5, 9, "c"]]
    }


def test_c0d7e302():
    """Example: the labels if/else and elif, and a ternary's arm, ? n > 1.
    A label is coloured word by word, each keyword a keyword, as it is no
    code of the file. A ternary's arm's ? is an operator, the code after
    it coloured as its file colours it."""
    assert [
        code_tokens.label_code("if/else"),
        code_tokens.label_code("elif"),
    ] == [
        {"text": "if/else", "tokens": [[0, 2, "k"], [3, 7, "k"]]},
        {"text": "elif", "tokens": [[0, 4, "k"]]},
    ]
    arm = code_tokens.colours(source_of("x = 0 if a else n > 1")).span(
        [1, 16, 1, 21], "n > 1"
    )
    assert code_tokens.marked_code("?", arm) == {
        "text": "? n > 1",
        "tokens": [[0, 1, "o"], [6, 7, "n"]],
    }


def test_c0d7e307():
    """Example: rate = 2, then total = rate * count. Each line of the file
    is its text and its coloured tokens; a line with none has an empty
    list of them."""
    assert code_tokens.colours(
        source_of(
            "rate = 2",
            "total = rate * count",
        )
    ).each_line() == [
        {"text": "rate = 2", "tokens": [[7, 8, "n"]]},
        {"text": "total = rate * count", "tokens": []},
    ]


def test_c0d7e308():
    """Example: total = (rate, then + 2) on the next line. The fragment
    rate + 2, over both lines, is read as one line: its first line has no
    coloured token, and the 2 on its second is moved to where that one line
    puts it."""
    colours = code_tokens.colours(
        source_of(
            "total = (rate",
            "         + 2)",
        )
    )
    assert colours.span([1, 9, 2, 12], "rate\n         + 2") == {
        "text": "rate + 2",
        "tokens": [[7, 8, "n"]],
    }


def test_c0d7e309():
    """Example: ok = ready#checked. The fragment ready ends where the
    comment starts, so it has none of the comment's colour, not even an
    empty range of it."""
    colours = code_tokens.colours(source_of("ok = ready#checked"))
    assert colours.span([1, 5, 1, 10], "ready") == {
        "text": "ready",
        "tokens": [],
    }


def test_c0d7e30a():
    """Example: note = \"\"\"to do, then done\"\"\" on the next line. The
    string's second line starts at its line's first column, so its range
    starts right after the one space the line break is read as."""
    colours = code_tokens.colours(
        source_of(
            'note = """to do',
            'done"""',
        )
    )
    assert colours.span([1, 7, 2, 7], '"""to do\ndone"""') == {
        "text": '"""to do done"""',
        "tokens": [[0, 8, "s"], [9, 16, "s"]],
    }


def test_c0d7e306():
    """Example: RATE = Fee(2).
    A name starting with a capital, as a constant's or a class's does, is
    coloured t; a name starting with a small letter is not coloured."""
    assert code_tokens.of(
        source_of(
            "RATE = Fee(2)",
            "rate = fee(2)",
        )
    ) == {
        1: [[0, 4, "t"], [7, 10, "t"], [11, 12, "n"]],
        2: [[11, 12, "n"]],
    }
