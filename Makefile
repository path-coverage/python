.PHONY: test test_core check_duplicate_code

space := $(subst ,, )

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

# Checks src/ and test/, each on its own, for duplicate code with arid,
# failing when either holds any; every group goes in reports/arid.
check_duplicate_code:
	bash ${PWD}/bin/check_duplicate_code.sh
