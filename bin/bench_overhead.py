"""Measures path_coverage's overhead on kosli-dev/server's unit tests, as
./bin/etuk runs them: the same pytest command, environment and 4 workers,
with path_coverage covering the functions a commit changed, against the
same run with path_coverage measuring nothing."""

import json
import math
import re
import resource
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

HELP = """Usage: bin/bench_overhead.py RUN_DIR SERVER VENV_PYTHON BASE_SRC
           NEW_SRC REPS COMMIT...

Runs, for each COMMIT of SERVER (a scratch clone of kosli-dev/server,
checked out at each COMMIT in turn), REPS reps of the server's unit tests
in three configurations, interleaved within each rep so drift hits all
three alike:
  off    path_coverage measuring nothing, as with no function changed
  base   path_coverage from BASE_SRC, covering what COMMIT changed
  new    path_coverage from NEW_SRC, covering the same
The cover is what bin/fast_test.sh computes: test/scripts/functions_in_diff.py
from COMMIT's first parent. The pytest command is fast_test.sh's run_pytest,
with 4 workers and a fixed random-order seed, under VENV_PYTHON.

Each commit first gets one run of off, untimed in the summary, that compiles
its changed modules and fills the file caches, as the first run after a
checkout is seconds slower than the rest.

Each run has its own directory, RUN_DIR/COMMIT/CONFIG/repN, holding its log,
its reports and result.json, written as it ends; a run whose result.json is
there is not run again. Every run's files go under RUN_DIR: none into SERVER's
venv or into the checkout the clone was made from.

Prints, per commit, each configuration's wall times (median, min, max, exit
statuses), the overhead of base and of new (median minus off's median), and
whether base's and new's path_coverage.json are identical, rep by rep.

Options:
  -h    Show this help
  --probe PROBE_DIR RUN_DIR SERVER VENV_PYTHON NEW_SRC COMMIT...
        Instead, one run of new per COMMIT with the pcp_probe plugin in
        PROBE_DIR loaded ahead of path_coverage's, which times each of
        path_coverage's entry points into RUN_DIR/COMMIT/probe/probe/

Example:
  bin/bench_overhead.py /tmp/bench/run-1 /tmp/bench/server \\
      ~/repos/kosli-dev/server/.venv_fast_test/bin/python \\
      /tmp/bench/pcp-base/src src 5 cf7576302 eea4a8e56"""

CONFIGS = ("off", "base", "new")

# The commands run by their full paths, as found on PATH.
GIT = shutil.which("git")
BASH = shutil.which("bash")

# The seed of every run's test order, so each configuration runs the tests
# in the same order.
SEED = "352276"


def main(args):
    """Runs the bench args, the command line without the program, asks for:
    its exit status."""
    if not args or args[0] in ("-h", "--help"):
        print(HELP)
        return 0 if args else 2
    if args[0] == "--probe":
        return _probed(*args[1:6], args[6:])
    run_dir, server, venv, base_src, new_src, reps, *commits = args
    run_dir, server = Path(run_dir).resolve(), Path(server).resolve()
    sources = {
        "off": Path(new_src).resolve(),
        "base": Path(base_src).resolve(),
        "new": Path(new_src).resolve(),
    }
    for commit in commits:
        _checkout(server, commit)
        cover = _cover(server, venv, commit)
        warmup = run_dir / commit / "warmup"
        if not (warmup / "result.json").exists():
            _run(warmup, server, venv, sources["off"], "off", cover)
        for rep in range(int(reps)):
            # Each rep starts with the next configuration, so none always
            # runs first, or last, in a rep.
            turn = rep % len(CONFIGS)
            for config in CONFIGS[turn:] + CONFIGS[:turn]:
                out = run_dir / commit / config / f"rep{rep}"
                if not (out / "result.json").exists():
                    _run(out, server, venv, sources[config], config, cover)
    return _summary(run_dir, commits)


def _probed(probe, run_dir, server, venv, src, commits):
    """One run of new per commit, with the pcp_probe plugin in probe, a
    directory, loaded ahead of path_coverage's: its timings of each of
    path_coverage's entry points go to RUN_DIR/COMMIT/probe/probe/. Exit
    status 1 when any run failed."""
    run_dir, server = Path(run_dir).resolve(), Path(server).resolve()
    new = Path(src).resolve()
    failed = False
    for commit in commits:
        _checkout(server, commit)
        cover = _cover(server, venv, commit)
        out = run_dir / commit / "probe"
        if not (out / "result.json").exists():
            _run(out, server, venv, new, "new", cover, probe)
        failed = (
            failed or json.loads((out / "result.json").read_text())["status"]
        )
    return 1 if failed else 0


def _checkout(server, commit):
    """Checks out commit, detached, in server, the scratch clone."""
    subprocess.run(
        [GIT, "-C", str(server), "checkout", "--detach", commit],
        check=True,
        capture_output=True,
    )


def _cover(server, venv, commit):
    """The cover bin/fast_test.sh gives path_coverage for commit, against
    its first parent: the files and functions commit changed."""
    done = subprocess.run(
        [
            venv,
            str(server / "test/scripts/functions_in_diff.py"),
            "touched",
            f"{commit}^1",
            "--working-tree",
            "--root",
            str(server),
            "--cover",
            "src/**/*.py,packages/*/src/**/*.py",
            "--omit-config",
            str(server / "test/unit/.coveragerc-fast"),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.partition("\n")[2].strip()


def _environment(server, out, src, config, cover):
    """The environment of a run: test_unit.env as fast_test.sh exports it,
    with its fixed overrides. Every file that a run writes goes under out.
    When config is not off and cover is given, path_coverage is told to
    cover what cover names."""
    sourced = subprocess.run(
        [
            BASH,
            "-c",
            "set -a; source env_vars/test_unit.env; set +a; env -0",
        ],
        cwd=server,
        capture_output=True,
        check=True,
    ).stdout.decode()
    env = dict(
        each.split("=", 1) for each in sourced.split("\0") if "=" in each
    )
    packages = sorted(str(each) for each in server.glob("packages/*/src"))
    env.update(
        {
            "GIT_COMMIT_SHA": _head(server),
            "SLACK_APP_JWT_PUBLIC_KEY_PATH": str(
                server / "src/conf/slack_app_staging_jwt_RSA256.pub"
            ),
            "PYTHONPATH": ":".join(
                [str(src), str(server / "src"), str(server / "test"), *packages]
            ),
            "fast": "on",
            "dbg": "off",
            "TZ": "UTC",
            "OPENAPI_SCHEMA_PATH": str(out / "openapi.json"),
            "COVERAGE_FILE": str(out / "coverage" / ".coverage"),
            "PROFILES_DIR": str(out / "profiles"),
            "RESULTS_JSON": str(out / "pytest.json"),
        }
    )
    env.pop("POSTGRES_HOST", None)
    if config != "off" and cover:
        env.update(
            {
                "PATH_COVERAGE_ROOT": str(server),
                "PATH_COVERAGE_COVER": cover,
                "PATH_COVERAGE_DIR": str(out / "paths"),
                "PATH_COVERAGE_REPORT": "summary",
            }
        )
    return env


def _head(server):
    """The commit server has checked out."""
    return subprocess.run(
        [GIT, "-C", str(server), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def _run(out, server, venv, src, config, cover, *probe):
    """One run of the unit tests in out, timed, its result written to
    out/result.json as it ends: wall seconds, pytest's own seconds and the
    exit status. probe, none or one directory, holds the pcp_probe plugin
    to load ahead of path_coverage's, writing its timings to out/probe."""
    out.mkdir(parents=True, exist_ok=True)
    (out / "coverage").mkdir(exist_ok=True)
    packages = sorted(
        str(each.relative_to(server))
        for each in server.glob("packages/*/tests")
    )
    command = [
        venv, "-m", "pytest",
        "-c", str(server / "test/pytest.ini"), "--rootdir", str(server),
        "-p", "no:cacheprovider", "-p", "no:pastebin", "-p", "no:nose",
        "-p", "no:doctest", "-p", "no:legacypath", "-p", "pass_dot_every_20",
        f"--cov={server / 'src'}",
        *[f"--cov={server / each}" for each in server.glob("packages/*/src")],
        "--cov-report=",
        f"--cov-config={server / 'test/unit/.coveragerc-fast'}",
        *[arg for _ in probe for arg in ("-p", "pcp_probe")],
        "-p", "path_coverage.pytest_plugin",
        "--numprocesses", "4", "--dist", "load",
        "--random-order-bucket=global", f"--random-order-seed={SEED}",
        "--quiet", "--instafail", "--tb=short", "--timeout=5",
        "--durations=5", "--durations-min=0.001",
        f"--junit-xml={out / 'junit' / 'report.xml'}",
        "-m", "not needs_real_database",
        "test/unit", *packages,
    ]  # fmt: skip
    env = _environment(server, out, src, config, cover)
    env["PYTHONPATH"] = ":".join([*map(str, probe), env["PYTHONPATH"]])
    env["PCP_PROBE_DIR"] = str(out / "probe")
    before = _children_cpu()
    started = time.perf_counter()
    with (out / "pytest.log").open("w") as log:
        done = subprocess.run(
            command, cwd=server, env=env, stdout=log, stderr=subprocess.STDOUT
        )
    wall = time.perf_counter() - started
    cpu = _children_cpu() - before
    text = (out / "pytest.log").read_text()
    reported = re.findall(r" in ([0-9.]+)s", text)
    result = {
        "config": config,
        "wall": wall,
        "cpu": cpu,
        "pytest": float(reported[-1]) if reported else None,
        "status": done.returncode,
        "cover": cover if config != "off" else "",
    }
    (out / "result.json").write_text(json.dumps(result, indent=1))
    print(f"{out}: {config} {wall:.1f}s exit {done.returncode}", flush=True)


def _children_cpu():
    """The user and system CPU seconds of every child this process has
    waited for: a run's own, its workers' among them, is the difference
    across it."""
    used = resource.getrusage(resource.RUSAGE_CHILDREN)
    return used.ru_utime + used.ru_stime


def _summary(run_dir, commits):
    """Prints each commit's times per configuration and the overhead of base
    and new, and whether their reports agree: 1 when any run failed or any
    pair of reports differs, else 0."""
    failed = False
    for commit in commits:
        print(f"== {commit}")
        medians, cpus = {}, {}
        for config in CONFIGS:
            results = [
                json.loads(path.read_text())
                for path in sorted(
                    (run_dir / commit / config).glob("*/result.json")
                )
            ]
            walls = [each["wall"] for each in results]
            statuses = [each["status"] for each in results]
            medians[config] = statistics.median(walls)
            cpus[config] = statistics.median(
                each.get("cpu", math.nan) for each in results
            )
            print(
                f"  {config:4} median {medians[config]:6.1f}s"
                f" min {min(walls):6.1f} max {max(walls):6.1f}"
                f" cpu {cpus[config]:6.1f}s exits {statuses}"
            )
            failed = failed or any(statuses)
        for config in ("base", "new"):
            print(
                f"  overhead {config}: {medians[config] - medians['off']:+.1f}s"
                f" wall, {cpus[config] - cpus['off']:+.1f}s cpu"
            )
        same = _same_reports(run_dir / commit)
        print(f"  base and new reports identical, rep by rep: {same}")
        failed = failed or not all(same)
    return 1 if failed else 0


def _same_reports(commit_dir):
    """For each rep, whether base's and new's path_coverage.json hold the
    same report. Their keys' order follows the order xdist's workers ran the
    tests in, which differs run to run, so the parsed reports are compared,
    not the bytes."""
    same = []
    for base in sorted(
        (commit_dir / "base").glob("rep*/paths/path_coverage.json")
    ):
        new = commit_dir / "new" / base.relative_to(commit_dir / "base")
        same.append(
            new.exists()
            and json.loads(new.read_text()) == json.loads(base.read_text())
        )
    return same


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
