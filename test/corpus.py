"""This repo's own Python files, as tests read them as a corpus of real
code to analyse. They are found in the git checkout, not beside the
running test, so a copy of the tests run elsewhere, eg from the mutants/
directory a mutation tool writes, reads the same files and never the
copies of src/ that tool rewrites."""

from pathlib import Path


def _checkout(start):
    """The nearest directory up from start holding .git, a directory, or
    a file in a git worktree. Raises LookupError when no directory up from
    start holds one, as reading files beside the running test instead
    could read a rewritten copy."""
    for each in [start, *start.parents]:
        if (each / ".git").exists():
            return each
    raise LookupError(f"no git checkout holds {start}")


CHECKOUT = _checkout(Path(__file__).resolve().parent)


def files(*globs):
    """The checkout's files matching any of globs, relative to the
    checkout, sorted."""
    return sorted({path for glob in globs for path in CHECKOUT.glob(glob)})
