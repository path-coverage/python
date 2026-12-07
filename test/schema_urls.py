"""The schema URLs the JSON reports name in their $schema, pinned once for
the tests of every command that writes one."""

# The schema of path_coverage.json, the run's report.
RUN_SCHEMA = (
    "https://path-coverage.github.io/schemas/v4/path_coverage.schema.json"
)

# The schema of the source report, the data the source view draws.
SOURCE_SCHEMA = "https://path-coverage.github.io/schemas/v4/path_coverage.source.schema.json"
