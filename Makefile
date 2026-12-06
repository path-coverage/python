.PHONY: test test_core check_tests check_path_coverage check_max_paths check_duplicate_code

space := $(subst ,, )

# The python bin/test.sh uses: the repo's .venv, unless PYTHON says else.
PYTHON ?= ${PWD}/.venv/bin/python
export PYTHON

# Runs the tests with path_coverage measuring its own src/ and test/,
# each a group, code and test, its report in reports/paths. tids runs
# only the tests whose id contains one of its values.
#   eg make test tids='5be7c0 e2b45f01'
test:
	bash ${PWD}/bin/test.sh $(if $(tids),-k "$(subst $(space), or ,$(strip $(tids)))")

# Runs every test but the generated ones in test/property, and checks the
# result: whether the hand-written tests alone reach full coverage.
test_core:
	bash ${PWD}/bin/test.sh --suite core

# The four checks CI makes, each its own step. check_tests runs every
# test, measured, failing only when a test fails or coverage.py's line and
# branch coverage falls short; it writes the path_coverage report the next
# two read, so run it first.
check_tests:
	bash ${PWD}/bin/test.sh --no-totals-check

# Fails when the last check_tests left any path, combined, never taken.
check_path_coverage:
	PYTHONPATH=${PWD}/src ${PYTHON} ${PWD}/bin/print_path_totals.py --check coverage

# Fails when the last check_tests found a function with more paths than
# max_paths, 16, allows.
check_max_paths:
	PYTHONPATH=${PWD}/src ${PYTHON} ${PWD}/bin/print_path_totals.py --check max-paths

# Checks src/ and test/, each on its own, for duplicate code with arid,
# failing when either holds any; every group goes in reports/arid.
check_duplicate_code:
	bash ${PWD}/bin/check_duplicate_code.sh
