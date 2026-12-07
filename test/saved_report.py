"""A covered file, a module like tally.py, and the saved report of a run
that reached it, as path_coverage.reaching and bin/plan_mutants.py read
them: which statements each test reached, by its line and column."""

from path_coverage import tally
from path_coverage.tally import NO_TEST, Tally

PATH = "src/path_coverage/tally.py"

# A one-line if, a statement over two lines, a def nested in another, and
# a method: each way a line can sit in a statement.
SOURCE = '''\
def add(tallies, at, test):
    """Counts one more happening of at, by test, in tallies."""
    counted = tallies.get(at)
    if counted is None: counted = tallies[at] = Tally()
    counted.add(
        test)


def summed(tallies):
    """The total of every tally in tallies."""
    def total(counted):
        return counted.total
    return sum(map(total, tallies.values()))


class Tally:
    """{test id: n}."""

    def total(self):
        """How often it happened."""
        return sum(self.by_test.values())
'''

MANIFEST = "test/test_manifest.py::test_5c1e9a1a"
MONITOR = "test/test_monitor.py::test_d86a1f18"
KERNEL = "test/test_kernel.py::test_0b3c2a41"

# What the run reached: add by MANIFEST and MONITOR, its if's arm by
# MANIFEST alone; summed by KERNEL, its nested total by MONITOR; every def
# at import too, outside every test; Tally.total by none.
REPORT = tally.jsonable(
    {
        "reached": {
            f"{PATH}:1:0": Tally({MANIFEST: 3, MONITOR: 1, NO_TEST: 1}),
            f"{PATH}:3:4": Tally({MANIFEST: 3, MONITOR: 1}),
            f"{PATH}:4:4": Tally({MANIFEST: 3}),
            f"{PATH}:4:24": Tally({MANIFEST: 1}),
            f"{PATH}:5:4": Tally({MANIFEST: 3, MONITOR: 1}),
            f"{PATH}:9:0": Tally({KERNEL: 2, NO_TEST: 1}),
            f"{PATH}:11:4": Tally({KERNEL: 2}),
            f"{PATH}:12:8": Tally({MONITOR: 1}),
            f"{PATH}:13:4": Tally({KERNEL: 2}),
        }
    }
)
