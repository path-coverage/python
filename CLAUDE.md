# >>> HEADLINE: NEVER BREAK THE SERVER'S `etuk` <<<

**kosli-dev/server runs path_coverage inside `./bin/etuk`, the unit test command
every developer runs before every push. A release that breaks it breaks every
developer's pull request at once. Never release a change without proving `etuk`
still works, run exactly as developers run it.**

Run `etuk` itself, directly, in a server checkout. Never prove it by reading what
`etuk` does under the hood and running some lower-level piece instead (a script it
calls, a `path_coverage_*` command, its tests). The server's own tests of
`bin/check_new_code.sh` stub path_coverage, so they pass while the real thing is
broken.

The case that taught it: 0.0.19 stopped writing the source report a run had always
written. The server's loop check reads that report, so every pull request that
edited a function failed `etuk` with "No path coverage report", and the server's
CI, stubbed, did not notice.

## How to prove a release

In a server clone, with the release's wheel in
`test/scripts/path-coverage-requirements.in` and `.lock`:

1. Add a throwaway src function holding a `for` loop, and a test that calls it
   with a list of 2 items only. Run `./bin/etuk <its test id prefix>`. It must
   fail, naming the loop: `... never ran with 0 items`.
2. Add a test calling it with an empty list. Run the same `./bin/etuk` again. It
   must pass, with every check passing.
3. Run a bare `./bin/etuk` and see it pass.

Show the user the lines each run printed. A run that fails for any other reason,
or passes in step 1, means the release is not ready.
