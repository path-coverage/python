"""The kernel: an import hook that measures each covered module as it is
imported, in the run's events mode, and the report at exit."""

import atexit
import importlib.machinery
import importlib.util
import json
import sys
from dataclasses import dataclass
from pathlib import Path

from . import (
    paths_gaps,
    console_summary,
    gaps,
    inserted_records,
    kinds,
    within_methods,
    measured_by,
    method_statements,
    monitor,
    naming,
    paths_report,
    post,
    result,
    rewrite,
    scopes,
    summary,
    tally,
    ways_report,
)
from .evaluations import Evaluations
from .source_file import File
from .tally import Tally
from .merge import merge, merge_paths, merge_ways

# The modes a run's events can come from, each by what instruments a
# covered module: sys.monitoring's events, plus a call around each leaf no
# branch tells; or records inserted for every event.
INSTRUMENTS = {"monitoring": monitor.instrument, "rewrite": rewrite.instrument}
EVENTS = tuple(INSTRUMENTS)

# The URL of the schema the JSON report follows.
SCHEMA_URL = (
    "https://path-coverage.github.io/schemas/v4/path_coverage.schema.json"
)


class _Covered:
    """Which files are covered: those under root that a cover glob matches
    and no skip glob does."""

    def __init__(self, root, cover, skip=()):
        """Resolves root. cover is a list of globs relative to root, and
        skip of globs of files not covered though a cover glob matches
        them."""
        self.root = Path(root).resolve()
        self.cover = list(cover)
        self.skip = list(skip)

    def relative(self, path):
        """path relative to root, as decisions name it."""
        return Path(path).resolve().relative_to(self.root).as_posix()

    def covers(self, path):
        """True when path is under root and matches a cover glob and no
        skip glob."""
        try:
            relative = self.relative(path)
        except ValueError:
            return False
        return summary.matches(
            relative, map(scopes.glob, self.cover)
        ) and not self.skips(relative)

    def skips(self, relative):
        """True when relative, a path relative to root, matches a skip
        glob."""
        return summary.matches(relative, self.skip)


@dataclass(frozen=True, kw_only=True)
class Settings:
    """The settings that start and report share, each with its one default.
    root, cover and skip say which files are covered, as _Covered has them,
    and coverage_dir where the reports go. report names the reporters to
    run, groups, {name: [glob, ...]}, names groups of covered files, and
    events names the mode the events come from, one of EVENTS. A function
    with more paths than max_paths lists none of its ways, and a max_paths
    above within_methods.PATHS_CAP is refused."""

    root: str | Path
    cover: list
    coverage_dir: str | Path
    skip: tuple | list = ()
    report: tuple | list = ("gaps",)
    groups: dict | None = None
    events: str = "monitoring"
    max_paths: int = within_methods.MAX_PATHS


class _Config:
    """Where covered files are, what is reported, and where reports go."""

    def __init__(self, settings, collector):
        """The files that settings cover, as _Covered has its root, cover and
        skip, with its coverage_dir resolved, its reporters, and its groups,
        each group's globs relative to root. collector is the url that the
        post reporter sends to."""
        self.covered = _Covered(settings.root, settings.cover, settings.skip)
        self.coverage_dir = Path(settings.coverage_dir)
        self.report = list(settings.report)
        self.collector = collector
        self.groups = {
            name: list(globs) for name, globs in (settings.groups or {}).items()
        }


class _Loader(importlib.machinery.SourceFileLoader):
    """Loads a covered module from its source, with each leaf that no branch
    tells wrapped and its code measured. It never loads from (or into) the
    bytecode cache, which holds the unwrapped code."""

    def __init__(self, fullname, path, config, evaluations):
        """A loader for the covered file at path, logging on evaluations."""
        super().__init__(fullname, path)
        self.config = config
        self.evaluations = evaluations

    def compiled(self, tree, path):
        """tree, the covered file's wrapped parse, compiled as the module of
        the file path."""
        return monitor.compiled(tree, path)

    def exec_module(self, module):
        """Runs module's measured code, with the call that its wrapped operands
        make bound in it."""
        path = self.path
        text = importlib.util.decode_source(self.get_data(path))
        name = self.config.covered.relative(path)
        instrument = INSTRUMENTS[self.config.events]
        code, record = instrument(
            text,
            name,
            path,
            self.evaluations,
            self.compiled,
            self.config.lines[name],
        )
        module.__dict__[inserted_records.NAME] = record
        exec(code, module.__dict__)  # noqa: S102 - running the module is the point


class _Finder:
    """A meta path finder that hands each covered module to _Loader and
    leaves every other import to the finders after it."""

    def __init__(self, config, evaluations):
        """A finder for the files config covers, logging on evaluations."""
        self.config = config
        self.evaluations = evaluations

    def find_spec(self, fullname, path, target=None):
        """The spec of a covered module, with _Loader as its loader; None
        for any other module."""
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if spec is None or not isinstance(
            spec.loader, importlib.machinery.SourceFileLoader
        ):
            return None
        if not self.config.covered.covers(spec.origin):
            return None
        spec.loader = _Loader(
            fullname, spec.origin, self.config, self.evaluations
        )
        return spec


_finder = None


def _check(setting, names, known):
    """Refuses any of names not in known, naming it and listing known."""
    for name in names:
        if name not in known:
            raise ValueError(
                f"unknown {setting} {name!r};"
                f" the {setting}s are: {', '.join(known)}"
            )


def _config(settings, collector, loops):
    """The _Config of settings, each checked: unknown reporters and events
    modes are refused by name, as is the post reporter with no collector,
    and a max_paths above within_methods.PATHS_CAP. loops is whether a loop
    is a fork in a function flow's ways."""
    _check("reporter", settings.report, REPORTERS)
    _check("events mode", [settings.events], EVENTS)
    if "post" in settings.report and not collector:
        raise ValueError("the post reporter needs a collector url")
    config = _Config(settings, collector)
    config.events = settings.events
    config.loops, config.max_paths = loops, settings.max_paths
    if config.max_paths > within_methods.PATHS_CAP:
        raise ValueError(
            f"max paths {config.max_paths} is more than"
            f" {within_methods.PATHS_CAP}, the cap that keeps analysing"
            " each function's paths to about 2 seconds and 120 MB of JSON"
        )
    _check_lists(config)
    config.lines = _lines(config)
    _check_filters(config)
    return config


def start(*, collector=None, part=None, on_exit=atexit.register, **given):
    """Measures every covered module imported from now on and reports at
    exit, counting afresh: the paths within each decision, and within each
    method. given holds the Settings by name, and an unknown name is a
    TypeError. skip lists globs of files not covered though a cover glob
    matches them. report names the reporters: "gaps" (the default) prints
    the paths never taken, and "ways" prints each function's untested
    paths through it, as the choices a test must make. "summary" prints
    the totals, and "post" sends the JSON report to collector, a url. Each
    of the groups gets its own summary lines, its own JSON totals, and its
    list of files in the source report. A run given a part name (eg an
    xdist worker's) writes only its part file; the main run clears stale
    parts now and adds every part to its own report at exit. The report
    names the events mode. on_exit is atexit.register except in tests,
    which must not print a report as their own process exits."""
    global _finder
    config = _config(Settings(**given), collector, loops=False)
    evaluations = Evaluations()
    if part is None:
        for stale in _parts(config):
            stale.unlink()
    _finder = _Finder(config, evaluations)
    sys.meta_path.insert(0, _finder)
    on_exit(lambda: _report(config, evaluations, part))


def start_from_env(env, part=None, on_exit=atexit.register):
    """Starts from settings in env alone, for a run whose code cannot be
    changed: covers the comma-separated PATH_COVERAGE_COVER globs under
    PATH_COVERAGE_ROOT, skipping any matching the comma-separated
    PATH_COVERAGE_SKIP globs. It reports into PATH_COVERAGE_DIR with the
    comma-separated PATH_COVERAGE_REPORT reporters and the comma-separated
    name:glob PATH_COVERAGE_GROUPS, as part when given one, in the events
    mode PATH_COVERAGE_EVENTS, monitoring when it is not set. With
    PATH_COVERAGE_COLLECTOR, a url, the reporters default to post, sending
    there; otherwise to gaps. Returns whether it started; without
    PATH_COVERAGE_COVER it starts nothing."""
    if "PATH_COVERAGE_COVER" not in env:
        return False
    collector = env.get("PATH_COVERAGE_COLLECTOR")
    start(
        root=env["PATH_COVERAGE_ROOT"],
        cover=_env_entries(env, "PATH_COVERAGE_COVER"),
        skip=_env_list(env, "PATH_COVERAGE_SKIP", []),
        coverage_dir=env["PATH_COVERAGE_DIR"],
        report=_env_list(
            env, "PATH_COVERAGE_REPORT", ["post" if collector else "gaps"]
        ),
        collector=collector,
        groups=named_groups(_env_list(env, "PATH_COVERAGE_GROUPS", [])),
        part=part,
        events=env.get("PATH_COVERAGE_EVENTS", Settings.events),
        on_exit=on_exit,
    )
    return True


def _env_list(env, variable, absent):
    """The comma-separated entries of env's variable, as _env_entries
    gives them, absent when it is not set."""
    return _env_entries(env, variable) if variable in env else absent


def _env_entries(env, variable):
    """The comma-separated entries of env's variable, which is set.
    ValueError naming the variable and its value when an entry is empty,
    eg from a stray or trailing comma, or the variable set to '', as
    dropping it would quietly change what is measured."""
    value = env[variable]
    entries = value.split(",")
    _refuse_empty(variable, entries, value)
    return entries


def _refuse_empty(label, entries, shown):
    """ValueError "label has an empty entry: shown" when any of entries is
    '', so an empty entry is never quietly dropped or globbed."""
    if "" in entries:
        raise ValueError(f"{label} has an empty entry: {shown!r}")


def _check_lists(config):
    """Refuses an empty cover, an empty entry in cover, skip or a group's
    globs, a group with no globs and a group with no name, naming it: each
    would quietly measure or total less than asked."""
    cover, skip = config.covered.cover, config.covered.skip
    if not cover:
        raise ValueError("cover is empty, so nothing would be measured")
    _refuse_empty("cover", cover, cover)
    _refuse_empty("skip", skip, skip)
    if "" in config.groups:
        raise ValueError(f"a group has an empty name: {config.groups!r}")
    for name, globs in config.groups.items():
        if not globs:
            raise ValueError(f"group {name!r} has no globs")
        _refuse_empty(f"group {name!r}", globs, globs)


def named_groups(entries):
    """{name: [glob, ...]} of entries, PATH_COVERAGE_GROUPS's name:glob
    pairs, eg ["code:src/**/*.py", "test:test/**/*.py"]; a name given
    twice gets both globs. An entry without both a name and a glob is
    refused, naming it."""
    groups = {}
    for entry in entries:
        name, colon, glob = entry.partition(":")
        if not (name and colon and glob):
            raise ValueError(
                f"PATH_COVERAGE_GROUPS entry {entry!r} is not name:glob"
            )
        groups.setdefault(name, []).append(glob)
    return groups


def testing(test):
    """Counts everything the run start began measures from now on under
    test, a test's id, or tally.NO_TEST as a test ends; only once start
    has begun a run."""
    _finder.evaluations.switch(test)


def stop():
    """Stops measuring modules imported from now on; those already
    imported are still measured."""
    sys.meta_path.remove(_finder)


def report(*, runs, loops=False, **given):
    """Runs the reporters from the JSON reports at runs (eg those a collector
    saved), their counts added together, parsing each covered file afresh,
    so the report shows only the gaps that every run left, and each
    statement's reaches added up. given holds the Settings by name, and an
    unknown name is a TypeError. It writes the merged JSON report into
    coverage_dir too. A run that measured other kinds, was measured by
    other tools or versions of them, or in another events mode than
    events, is refused, as it can list a decision's paths differently.
    With loops True each loop is a fork in a function flow's ways, 0
    items or 1+ items, as method_machine.ways has it; by default it is
    none. A function with more ways than max_paths lists none of them,
    and the ways reporter names it as failing."""
    config = _config(Settings(**given), None, loops)
    files = _covered_files(config.covered)
    reports = [
        _same_files(path, _same_measuring(path, config.events), files)
        for path in runs
    ]
    decisions = _decisions(files)
    none = (result.operands(decisions, {}), result.paths(decisions, {}), None)
    operands, paths, reached = _added(
        none, [_tallied(each) for each in reports]
    )
    ways = merge_ways([ways_report.ways(each) for each in reports])
    _finish(config, files, operands, paths, (reached, ways))


def _added(counted, tallied):
    """(operands, paths, reached) of counted, as _tallied gives them, with
    each of tallied's added, test by test."""
    operands, paths, reached = counted
    return (
        merge([operands, *(each[0] for each in tallied)]),
        merge_paths([paths, *(each[1] for each in tallied)]),
        _reached([reached, *(each[2] for each in tallied)]),
    )


def _tallied(report):
    """(operands, paths, reached) of a JSON report, or a part's, as
    result.operands, result.paths and Evaluations.reached give them, each
    count read back as a Tally by the report's tests; reached None when
    the report counted none."""
    tests = report["tests"]
    operands = {
        decision: [
            {
                **counts,
                "truthy": tally.read(counts["truthy"], tests),
                "falsy": tally.read(counts["falsy"], tests),
            }
            for counts in each
        ]
        for decision, each in report["decisions"].items()
    }
    paths = {
        decision: [
            {"path": taken["path"], "tests": tally.read(taken["tests"], tests)}
            for taken in each["taken"]
        ]
        for decision, each in report["paths"].items()
    }
    reached = report.get("reached")
    if reached is not None:
        reached = {
            name: tally.read(counts, tests) for name, counts in reached.items()
        }
    return operands, paths, reached


def _reached(runs):
    """runs' reaches, each {name: Tally} or None for a run that counted
    none, with each statement's added up; None when no run counted any, so
    a report cannot say what was reached. Example: {"k.py:2:4": t} and
    {"k.py:2:4": u} give {"k.py:2:4": t + u}."""
    counted = [run for run in runs if run is not None]
    if not counted:
        return None
    total = {}
    for run in counted:
        for name, runs_of in run.items():
            total[name] = total.get(name, Tally()) + runs_of
    return total


def _same_measuring(path, events):
    """The JSON report at path, when it measured the kinds this version
    measures, was measured by the same tools at the same versions, and in
    the events mode events. ValueError naming path and which differs when
    not, as each can list a decision's paths differently."""
    report = json.loads(Path(path).read_text())
    if report.get("kinds") != kinds.names():
        raise ValueError(f"{path} measured other kinds")
    if report.get("measured_by") != measured_by.versions():
        raise ValueError(f"{path} was measured by other tools")
    if report.get("events") != events:
        raise ValueError(
            f"{path} was measured in {report.get('events')} mode, not {events}"
        )
    return report


def _same_files(path, report, files):
    """report, the JSON report at path, when it lists files, {path:
    source_file.File}, as File.same_files has it; else ValueError."""
    File.same_files(path, files, report["files"])
    return report


def _report(config, evaluations, part):
    """For a part, writes evaluations' counts, every logged event rebuilt,
    as that part's JSON file. For the main run, adds every part's counts to
    evaluations', writes the JSON report into coverage_dir, then runs the
    chosen reporters."""
    evaluations.flush()
    evaluations.close()
    files = _covered_files(config.covered)
    decisions = _decisions(files)
    operands = result.operands(decisions, evaluations.counts)
    paths = result.paths(decisions, evaluations.decision_paths)
    reached = evaluations.reached
    ways = evaluations.ways
    if part is not None:
        config.coverage_dir.mkdir(parents=True, exist_ok=True)
        part_report = _report_json(
            operands, paths, files, reached, config.events
        )
        part_report["ways"] = ways_report.listed(ways)
        part_file = config.coverage_dir / f"path_coverage.{part}.json"
        part_file.write_text(_report_text(part_report))
        return
    parts = [
        _same_files(path, json.loads(path.read_text()), files)
        for path in _parts(config)
    ]
    operands, paths, reached = _added(
        (operands, paths, reached), [_tallied(each) for each in parts]
    )
    ways = merge_ways(
        [
            ways,
            *(
                ways_report.unlisted(each["ways"], each["tests"])
                for each in parts
            ),
        ]
    )
    _finish(config, files, operands, paths, (reached, ways))


def _finish(config, files, operands, paths, counted):
    """Writes the JSON report, with its totals, and the ways lines, each
    function's untested paths, into coverage_dir, then runs the chosen
    reporters. counted is (reached, ways), as Evaluations.ways has them:
    reached gives each statement's runs, None when not known; ways gives
    each function's ways taken. A cover's ::qualname keeps only the
    decisions and flows inside its scope."""
    reached, ways = counted
    flows = method_statements.flows(files, paths, reached)
    listed = within_methods.of(
        files, paths, counted, loops=config.loops, max_paths=config.max_paths
    )
    kept_operands = _kept_decisions(operands, files, config.lines)
    kept_paths = _kept_decisions(paths, files, config.lines)
    kept_flows = _kept(flows, config.lines)
    report = _report_json(
        kept_operands,
        kept_paths,
        files,
        _kept_known(reached, config.lines),
        config.events,
    )
    report["loops"], report["max_paths"] = config.loops, config.max_paths
    report["totals"] = _totals(kept_paths, kept_flows, config.groups)
    report["flows"] = _kept(listed, config.lines)
    report["tree"] = _in_flows(within_methods.tree(files), report["flows"])
    text = _report_text(report)
    config.coverage_dir.mkdir(parents=True, exist_ok=True)
    (config.coverage_dir / "path_coverage.json").write_text(text)
    texts = paths_report.texts(files)
    ways = paths_gaps.lines(report["flows"], texts, _parents(report["tree"]))
    (config.coverage_dir / "path_coverage.ways.txt").write_text(
        "".join(f"{line}\n" for line in ways)
    )
    _run_reporters(
        config, (kept_operands, kept_paths, kept_flows), (texts, ways), text
    )


def _report_text(report):
    """The text of report, a JSON report or a part's, its tallies made
    JSON, indented for a person reading it."""
    return json.dumps(tally.jsonable(report), indent=2)


def _kept_known(reached, lines):
    """reached, each statement's runs, keeping only lines, as _kept keeps
    them; None, when reached is None because the runs are not known."""
    return None if reached is None else _kept(reached, lines)


def _totals(kept_paths, kept_flows, groups):
    """The report's totals of kept_paths and kept_flows, as
    console_summary.totals gives them, with each of groups' own under
    "groups" when there are groups."""
    totals = console_summary.totals(kept_paths, kept_flows)
    if groups:
        totals["groups"] = console_summary.group_totals(
            kept_paths, kept_flows, groups
        )
    return totals


def _run_reporters(config, kept, lines, text):
    """Runs the reporters config chooses: gaps prints the paths never
    taken, ways the untested paths of each function, summary the totals,
    and post sends text, the JSON report, to the collector. kept is the
    (operands, paths, flows) a cover keeps, lines (texts, ways), each
    file's text and the ways lines."""
    for name, run in _REPORTER_RUNS:
        if name in config.report:
            run(config, kept, lines, text)


def _print_gaps(config, kept, lines, text):
    """Prints, within each decision kept, the paths never taken, as
    _run_reporters has its arguments."""
    kept_operands, kept_paths, _ = kept
    texts, _ = lines
    for line in gaps.lines(kept_operands, kept_paths, texts):
        print(line)


def _print_ways(config, kept, lines, text):
    """Prints the ways lines, each function's untested paths, as
    _run_reporters has its arguments."""
    _, ways = lines
    for line in ways:
        print(line)


def _print_summary(config, kept, lines, text):
    """Prints the totals of the paths and flows kept, in config's groups,
    as _run_reporters has its arguments."""
    _, kept_paths, kept_flows = kept
    for line in console_summary.lines(kept_paths, kept_flows, config.groups):
        print(line)


def _post(config, kept, lines, text):
    """Sends text, the JSON report, to config's collector, as
    _run_reporters has its arguments."""
    post.deliver(text, config.collector)


# Each reporter by name, with what it does, in the order a run runs them.
_REPORTER_RUNS = (
    ("gaps", _print_gaps),
    ("ways", _print_ways),
    ("summary", _print_summary),
    ("post", _post),
)

REPORTERS = tuple(sorted(name for name, _ in _REPORTER_RUNS))


def _parents(tree):
    """{decision: its parent decision} of each decision in tree, as
    report["tree"] has it, that has a parent, each named path:line:column."""
    return {
        naming.at(path, at): naming.at(path, node["parent"])
        for path, flows in tree.items()
        for decisions in flows.values()
        for at, node in decisions.items()
        if node["parent"] is not None
    }


def _matched(covered, glob):
    """{path relative to covered's root: path} of each file glob matches,
    in path order, skipped or not."""
    matched = {}
    for path in sorted(covered.root.glob(glob)):
        matched[covered.relative(path)] = path
    return matched


def _found(covered, glob):
    """{path relative to covered's root: source} of each file glob matches
    and no skip glob of covered does, in path order."""
    found = {}
    for relative, path in _matched(covered, glob).items():
        if not covered.skips(relative):
            found[relative] = path.read_text()
    return found


def _check_filters(config):
    """Refuses a skip glob matching no file a cover glob matches, and a
    group glob matching no covered file, naming it: a filter that matches
    nothing can only be a mistake."""
    covered = config.covered
    matched = {}
    for cover in covered.cover:
        matched.update(_matched(covered, scopes.glob(cover)))
    for skip in covered.skip:
        if not _any_matches(matched, skip):
            raise ValueError(f"skip {skip!r} matches no covered file")
    for name, globs in config.groups.items():
        for glob in globs:
            if not _any_matches(config.lines, glob):
                raise ValueError(
                    f"group {name!r}: {glob!r} matches no covered file"
                )


def _any_matches(paths, glob):
    """True when any of paths, relative to root, matches glob, as
    summary.matches decides it."""
    for path in paths:
        if summary.matches(path, [glob]):
            return True
    return False


def _covered_files(covered):
    """{path relative to root: File} of every file covered, a _Covered,
    covers. It holds each file whether or not a run imported it, with all
    its decisions, as _finish keeps only those on config.lines."""
    files = {}
    for cover in covered.cover:
        for relative, source in _found(covered, scopes.glob(cover)).items():
            files[relative] = File.of(relative, source)
    return files


def _lines(config):
    """{path relative to root: line numbers} the lines measured in each
    covered file, as scopes.parse's kept gives them for its cover. Two
    covers of one file keep the lines of both. A cover whose glob
    matches no file is refused, naming it, as it would measure nothing."""
    lines = {}
    for cover in config.covered.cover:
        glob, kept = scopes.parse(cover)
        found = _found(config.covered, glob)
        if not found:
            raise ValueError(f"cover {cover!r} matches no file")
        for relative, source in found.items():
            lines[relative] = lines.get(relative, frozenset()) | kept(
                source, relative
            )
    return lines


def _in_flows(tree, flows):
    """tree, as within_methods.tree gives it, {path: {"line:col": rows}},
    with only the flows in flows, {"path:line:col": flow}, so the tree
    and the flows always list the same flows."""
    return {
        path: {
            at: rows
            for at, rows in nested.items()
            if naming.at(path, at) in flows
        }
        for path, nested in tree.items()
    }


def _kept_decisions(named, files, lines):
    """named, {decision: value}, with only the decisions of files, {path:
    source_file.File}, whose code is on a line kept for its path in lines,
    as File.measured_by has them. A default or decorator of a covered def
    is evaluated by the code around it, so is not kept."""
    kept = {
        name
        for path, file in files.items()
        for name in file.measured_by(lines[path])
    }
    return {name: value for name, value in named.items() if name in kept}


def _kept(named, lines):
    """named, {"path:line:col": value}, with only the entries scopes.keeps
    keeps for lines."""
    return {
        name: value
        for name, value in named.items()
        if scopes.keeps(name, lines)
    }


def _decisions(files):
    """Every decision of files, in one manifest."""
    return {
        decision: c
        for file in files.values()
        for decision, c in file.decisions.items()
    }


def _parts(config):
    """The part files in coverage_dir, in name order."""
    return sorted(config.coverage_dir.glob("path_coverage.*.json"))


def _report_json(operands, paths, files, reached, events):
    """The JSON report: {"$schema": its schema's URL, "files": {path: sha256},
    "decisions": operands, "paths": {decision: {"leaves": [...], "taken":
    [...]}}, "kinds": [name, ...], "measured_by": {tool: version},
    "events": events}. files gives the sha256 of each of files' text, in
    path order, so a later step can tell the files it reads are these. The
    kinds name what was measured, measured_by the tools that measured it
    and events the mode its events came from. It holds "reached": {name:
    runs} when reached is known, even empty, as a run that reached no
    statement says so."""
    report = {
        "$schema": SCHEMA_URL,
        "files": {path: files[path].sha256 for path in sorted(files)},
        "decisions": operands,
        "paths": paths_report.of(paths, files),
        "kinds": kinds.names(),
        "measured_by": measured_by.versions(),
        "events": events,
    }
    if reached is not None:
        report["reached"] = reached
    return report
