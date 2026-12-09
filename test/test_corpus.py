import pytest

import corpus


def test_e81f4c01():
    """Example: the checkout looked for from mutants/test, where a
    mutation tool runs its copy of the tests, beside its rewritten src/.
    It is this repo's checkout, the directory holding .git, not mutants/,
    so tests read the repo's own files, never the tool's rewrites."""
    copied = corpus.CHECKOUT / "mutants" / "test"
    assert corpus._checkout(copied) == corpus.CHECKOUT
    assert (corpus.CHECKOUT / "src" / "path_coverage" / "naming.py").is_file()


def test_e81f4c02(tmp_path):
    """Example: the checkout looked for from a directory with no .git
    above it.
    It is refused, naming where it looked from, rather than reading the
    files beside the running test."""
    with pytest.raises(LookupError, match="no git checkout holds"):
        corpus._checkout(tmp_path)
