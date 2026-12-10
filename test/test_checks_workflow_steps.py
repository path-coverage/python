"""The Checks workflow's steps, held to the Makefile's CHECKS, the one
list of the checks, so a check that make check runs locally is never
missing from CI, nor one CI runs missing from make check."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _makefile_checks():
    """The targets the Makefile's CHECKS lists, in its order."""
    text = (ROOT / "Makefile").read_text()
    return re.search(r"^CHECKS := (.*)$", text, re.MULTILINE).group(1).split()


def _workflow_checks():
    """The check targets the Checks workflow's steps make, in step order."""
    text = (ROOT / ".github" / "workflows" / "checks.yml").read_text()
    return re.findall(r"^ +run: make (check_\S+)$", text, re.MULTILINE)


def test_7b4d2e01():
    """The Checks workflow's steps make exactly the checks CHECKS lists,
    in the same order."""
    assert _workflow_checks() == _makefile_checks()
