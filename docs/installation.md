# Installation

- [Requirements](#requirements)
- [From a release wheel](#from-a-release-wheel)
- [Pinned by hash](#pinned-by-hash)
- [From git](#from-git)
- [What it installs](#what-it-installs)

## Requirements

CPython 3.14 or later. path_coverage has no dependencies of its own.

## From a release wheel

Each release on
[GitHub](https://github.com/path-coverage/python/releases) has a wheel,
eg for v0.0.20:

```sh
pip install https://github.com/path-coverage/python/releases/download/v0.0.20/path_coverage-0.0.20-py3-none-any.whl
```

## Pinned by hash

Each release's notes give its wheel's sha256, so a project whose installs
check hashes (eg `pip install --require-hashes`, `uv pip install
--require-hashes`) can pin path_coverage in its requirements file, with
the sha256 copied from the notes of the release it names:

```text
path_coverage @ https://github.com/path-coverage/python/releases/download/v0.0.20/path_coverage-0.0.20-py3-none-any.whl \
    --hash=sha256:<the sha256 in the v0.0.20 release notes>
```

## From git

A git URL installs any tag, branch or commit, but has no hash, so an
install that checks hashes refuses it:

```sh
pip install git+https://github.com/path-coverage/python.git@v0.0.20
```

## What it installs

- the `path_coverage` package, with its pytest plugin,
  `path_coverage.pytest_plugin`
- the `path_coverage_collector` command, which saves the reports runs
  send it
- the `path_coverage_report` command, which reports saved runs as one
- the `path_coverage_counts` command, which counts each function's paths
  without running it

To work on path_coverage itself, see [Development](development.md).
