"""Registers the rerun_unsplit hook, which runs each test reaching a
function being split again with its original live. A conftest loads after
the self_coverage plugin starts, so the hook's code is measured. Also
forgets, after each test, every code object it measured, so no test sees
another's."""

import pytest

from path_coverage import monitor
from rerun_unsplit import pytest_runtest_protocol  # noqa: F401 - registers the hook


@pytest.fixture(autouse=True)
def _measured_forgotten():
    """Runs the test, then forgets every code object measured so far, so
    that what one test measured never changes what another sees."""
    yield
    monitor.forget()
