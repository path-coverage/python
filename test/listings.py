"""Decisions' paths as path_coverage lists them, shared by the tests of the
modules that make a listing and those that read one, so both test the same
listing."""

from tallies import untested

# The paths of can_attest's user.active and (user.admin or flow.public), in
# possible-path order: active and not admin but public taken twice, not
# active once, the other two never.
CAN_ATTEST_PATHS = [
    {"path": [True, True, None], "tests": untested(0)},
    {"path": [True, False, True], "tests": untested(2)},
    {"path": [True, False, False], "tests": untested(0)},
    {"path": [False, None, None], "tests": untested(1)},
]


def then_taken(count):
    """A ternary's paths, its then taken count times, its else never."""
    return [
        {"path": [True], "tests": untested(count)},
        {"path": [False], "tests": untested(0)},
    ]


# sources.SHOP's paths: RATE's then taken once, ship's and true both ways
# once, SIZE's never.
SHOP_PATHS = {
    "k.py:1:9": then_taken(1),
    "k.py:3:21": [
        {"path": [True, True], "tests": untested(1)},
        {"path": [True, False], "tests": untested(0)},
        {"path": [False, None], "tests": untested(0)},
    ],
    "k.py:5:13": then_taken(0),
}
