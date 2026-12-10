.PHONY: venv test test_core check check_tests check_path_coverage check_max_paths check_duplicate_code check_docstrings check_lint plan_mutants check_mutants mutants_baseline badges publish_badges

space := $(subst ,, )

# The repo's .venv, holding every tool the checks need, as pyproject.toml's
# extras list them; it is installed again whenever pyproject.toml changes.
VENV := ${PWD}/.venv
INSTALLED := ${VENV}/installed
# The python bin/test.sh uses: the repo's .venv, unless PYTHON says else.
PYTHON ?= ${VENV}/bin/python
export PYTHON

# Makes .venv with python3 when there is none, then installs the package,
# editable so src/ is the only path_coverage, with the checks' extras.
venv: ${INSTALLED}

${INSTALLED}: pyproject.toml
	test -x ${VENV}/bin/python || python3 -m venv ${VENV}
	${VENV}/bin/python -m pip install --editable '.[test,docstrings,duplication,lint,mutation]'
	touch $@

# Runs the tests with path_coverage measuring its own src/ and test/,
# each a group, code and test, its report in reports/paths. tids runs
# only the tests whose id contains one of its values.
#   eg make test tids='5be7c0 e2b45f01'
test: ${INSTALLED}
	bash ${PWD}/bin/test.sh $(if $(tids),-k "$(subst $(space), or ,$(strip $(tids)))")

# Runs every test but the generated ones in test/property, and checks the
# result: whether the hand-written tests alone reach full coverage.
test_core: ${INSTALLED}
	bash ${PWD}/bin/test.sh --suite core

# Every check the Checks workflow makes, in the order it makes them, each
# its own step there; a test holds that workflow's steps to this list.
CHECKS := check_tests check_path_coverage check_max_paths check_duplicate_code check_docstrings check_lint

# Makes every check, each even when an earlier one fails, as CI does, so a
# push that passes it passes CI's checks on the same Python.
check:
	${MAKE} --keep-going ${CHECKS}

# The checks CI makes, each its own step. check_tests runs every
# test, measured, failing only when a test fails or coverage.py's line and
# branch coverage falls short; it writes the path_coverage report the next
# two read, so run it first.
check_tests: ${INSTALLED}
	bash ${PWD}/bin/test.sh --no-totals-check

# Fails when the last check_tests left any path, combined, never taken.
check_path_coverage: ${INSTALLED}
	PYTHONPATH=${PWD}/src ${PYTHON} ${PWD}/bin/print_path_totals.py --check coverage

# Fails when the last check_tests found a function with more paths than
# max_paths, 16, allows.
check_max_paths: ${INSTALLED}
	PYTHONPATH=${PWD}/src ${PYTHON} ${PWD}/bin/print_path_totals.py --check max-paths

# Checks src/ and test/, each on its own, for duplicate code with arid,
# failing when either holds any; every group goes in reports/arid.
check_duplicate_code: ${INSTALLED}
	PATH="${VENV}/bin:$${PATH}" bash ${PWD}/bin/check_duplicate_code.sh

# Fails when a def or class in src/, test/ or bin/ has no docstring, or one
# that is hard to read.
check_docstrings: ${INSTALLED}
	${PYTHON} ${PWD}/bin/check_docstrings.py

# Generates the mutants of src/ into mutants/, and plans each one's tests
# into mutants/plan.json from the report the last check_tests wrote.
# Planning imports path_coverage, so it runs in a process of its own.
plan_mutants: ${INSTALLED}
	${PYTHON} ${PWD}/bin/run_mutants.py generate
	PYTHONPATH=${PWD}/src ${PYTHON} ${PWD}/bin/plan_mutants.py ${PWD}/reports/paths/path_coverage.json ${PWD}/mutants/plan.json

# Fails when a mutant of src/ survives the tests that reached the lines it
# changes, times out, or no test reached them, unless mutants_baseline.json
# lists it, and when a mutant it lists is killed now, so the baseline names
# exactly what fails: mutmut generates the mutants into mutants/,
# bin/plan_mutants.py picks each one's tests from the report the last
# check_tests wrote, so run it first, and bin/run_mutants.py runs them.
check_mutants: plan_mutants
	${PYTHON} ${PWD}/bin/run_mutants.py run ${PWD}/mutants/plan.json --baseline ${PWD}/mutants_baseline.json

# Runs the mutants as check_mutants does, then writes every failing mutant to
# mutants_baseline.json instead of checking against it.
mutants_baseline: plan_mutants
	${PYTHON} ${PWD}/bin/run_mutants.py run ${PWD}/mutants/plan.json --baseline ${PWD}/mutants_baseline.json --write-baseline

# Fails when ruff finds a likely bug, or a line over 80 columns, in src/,
# test/ or bin/, by the rules pyproject.toml's [tool.ruff.lint] selects. It
# writes every finding to reports/ruff/findings.json, which the ruff badge
# counts; when there are any, or ruff fails, a second run prints them, and
# its error, and fails. It then fails when ruff format would change a file,
# printing the change.
check_lint: ${INSTALLED}
	mkdir -p ${PWD}/reports/ruff
	${VENV}/bin/ruff check --output-format json --output-file ${PWD}/reports/ruff/findings.json ${PWD}/src ${PWD}/test ${PWD}/bin \
	  && echo "ruff: no finding" \
	  || ${VENV}/bin/ruff check ${PWD}/src ${PWD}/test ${PWD}/bin
	${VENV}/bin/ruff format --check --diff ${PWD}/src ${PWD}/test ${PWD}/bin

# Writes the README's badges, path-coverage, max-paths, duplication and
# ruff, into reports/badges, from the reports the last check_tests,
# check_duplicate_code and check_lint wrote, so run them first.
badges: ${INSTALLED}
	PYTHONPATH=${PWD}/src ${PYTHON} ${PWD}/bin/write_badges.py

# Writes the badges, then force-pushes them as origin's badges branch,
# which the README's badges read. CI runs it on each push to main.
publish_badges: badges
	bash ${PWD}/bin/publish_badges.sh
