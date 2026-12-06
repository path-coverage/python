"""Registers the rerun_unsplit hook, which runs each test reaching a
function being split again with its original live. A conftest loads after
the self_coverage plugin starts, so the hook's code is measured."""

from rerun_unsplit import pytest_runtest_protocol  # noqa: F401 - registers the hook
