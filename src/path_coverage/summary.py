"""Whether a file is in a group."""

from pathlib import PurePosixPath


def matches(path, globs):
    """True when path, relative to root, matches any of globs, as cover
    globs match."""
    return any(map(PurePosixPath(path).full_match, globs))
