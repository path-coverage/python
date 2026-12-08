"""Maps a covered file's source, parsed once, to what measuring it needs,
whichever mode gives its events: its decisions' Shapes, by name; by where
each is written, the leaves whose outcomes count, the block calls, the
matches, the counted statements, the for loops and the whiles' tests; the
loops holding each row; the decisions each while's test repeats; and each
function's entry. Nothing here knows about bytecode: code_map maps code
objects onto these facts, and a rewrite wraps the nodes they name."""

import ast

from . import decision_paths, leaving, manifest, method_statements
from .evaluations import Count, Reach, Shape
from .parents import parents
from .scopes import SCOPES, code_key
from .spans import span


class Source:
    """A covered file, parsed once, with what measuring its code needs. It
    holds its decisions' Shapes, by name. By where each is written, it
    holds the leaves whose outcomes count, the block calls, the matches and
    the statements whose runs are counted. loops is {row name: the names of
    the loops holding it, outermost first}, a for's, a while's or an
    inlined comprehension generator's. whiles is {span of a while's test:
    its loop's name}; fixed_whiles, those of whiles whose test Python
    compiles to no branch, as manifest.static_truth says. repeats is
    {decision name: the name of the while whose test holds it}, as it runs
    again with each test."""

    def __init__(self, file):
        """file, a source_file.File, holding only the decisions its cover
        measures: a decision that it does not measure has no shape and no
        leaf, so none is wrapped. Code and nodes are kept as file's measures and
        evaluated say."""
        self.file = file
        tree, nodes, conditions = file.tree, file.nodes, file.decisions
        self.tree = tree
        self.parents = parents(tree)
        self.spans = {
            span(node): node
            for node in ast.walk(tree)
            if isinstance(node, (ast.expr, ast.stmt, ast.pattern))
        }
        self.shapes = {
            name: Shape(name, decision_paths.possible(condition))
            for name, condition in conditions.items()
        }
        self.leaves = {}
        self.blocks = {}
        self.matches = []
        for name, condition in conditions.items():
            self._note(self.shapes[name], condition, nodes[name])
        self._name_rows(file)
        self._name_loops(file, {name: nodes[name] for name in conditions})

    def _name_rows(self, file):
        """Notes, of file, a source_file.File: each code object's node, as
        _scopes gives them; each measured function's entry's name, as
        _entries does; each return or raise whose runs are counted, with
        its name. It notes marks too:
        each statement whose runs are counted, with the action counting
        them. That is a Reach for such a return or raise, a step of its way,
        and a Count for each other statement of a function, so the tests
        that run any of its lines are known."""
        tree, path, columns = self.tree, file.path, file.columns
        reaches = set(method_statements.reaches(file))
        counted = set(method_statements.counted(file))
        self.scopes = _scopes(tree)
        self.entries = _entries(file)
        self.statements = [
            (node, name)
            for node in ast.walk(tree)
            if leaving.word(node)
            if (name := columns.name(path, node.lineno, node.col_offset))
            in reaches
        ]
        self.marks = [
            *((node, Reach(name)) for node, name in self.statements),
            *(
                (node, Count(name))
                for node in ast.walk(tree)
                if isinstance(node, ast.stmt)
                if (name := columns.name(path, node.lineno, node.col_offset))
                in counted
            ),
        ]

    def _name_loops(self, file, decisions):
        """Notes, of file, a source_file.File, and decisions, {name: node}
        of its kept ones.
        It notes each for's iterable and each while's test, by where it is
        written, with its loop's name; the loops holding each decision,
        counted statement and loop; and the while whose test holds each
        decision."""
        path, columns = file.path, file.columns
        self._loop_names = {
            node: columns.name(path, *place)
            for node, place in manifest.loop_places(
                file.text, self.tree
            ).items()
            if file.evaluated(node)
        }
        whiles = self._kept_whiles(path, columns)
        self.fors = {
            span(node.iter): name for node, name in self._loop_names.items()
        }
        self.whiles = {span(node.test): name for node, name in whiles.items()}
        self.fixed_whiles = {
            span(node.test): name
            for node, name in whiles.items()
            if manifest.static_truth(node.test) is not None
        }
        self._loop_names.update(whiles)
        held = [
            *((node, name) for name, node in decisions.items()),
            *self.statements,
            *self._loop_names.items(),
        ]
        self.loops = {name: self._holding(node) for node, name in held}
        tested = {
            name: self._tested_by(node) for name, node in decisions.items()
        }
        self.repeats = {
            name: whiles[loop]
            for name, loop in tested.items()
            if loop is not None
        }

    def _kept_whiles(self, path, columns):
        """{node: name} of each while kept code runs, in the file path,
        named by where it is written, its columns counted by columns."""
        whiles = {
            node: columns.name(path, node.lineno, node.col_offset)
            for node in ast.walk(self.tree)
            if isinstance(node, ast.While)
        }
        return {
            node: name
            for node, name in whiles.items()
            if self.file.evaluated(node)
        }

    def _note(self, shape, condition, node):
        """Notes the decision of shape, its Condition condition and its node
        node: a block call by its builtin's name; else each of its leaves
        but a match's patterns, which no branch's outcome tells, by where
        it is written."""
        if condition.operator in manifest.BLOCK_CALLS:
            self.blocks[span(node.func)] = shape
            return
        patterns = ()
        if isinstance(node, ast.Match):
            patterns = case_patterns(node)
            self.matches.append((node, shape, patterns))
        for index, leaf in enumerate(condition.leaves()):
            if index not in patterns:
                self.leaves.setdefault(
                    (leaf.line, leaf.col, leaf.end_line, leaf.end_col), []
                ).append((shape, index))

    def _holding(self, node):
        """The names of the loops each pass of which runs node again, in
        its own scope, outermost first. They include a for whose body holds
        it, not its iterable or its else, which run once. They include a
        comprehension's generators up to the one whose filter or target
        holds it, or before the one whose iterable holds it, or all of them
        for its element."""
        holding = []
        # A generator runs again as its iterable does.
        child, parent = (
            (node.iter, node)
            if isinstance(node, ast.comprehension)
            else (node, self.parents.get(node))
        )
        while parent is not None and not isinstance(parent, SCOPES):
            holding += reversed(self._repeating(child, parent))
            child, parent = parent, self.parents.get(parent)
        return tuple(reversed(holding))

    def _tested_by(self, node):
        """The while, in node's own scope, whose test holds node, so node
        runs again with each test; None when no while's test holds it."""
        child, parent = node, self.parents.get(node)
        while parent is not None and not isinstance(parent, SCOPES):
            if isinstance(parent, ast.While) and child is parent.test:
                return parent
            child, parent = parent, self.parents.get(parent)
        return None

    def _looping(self, comprehension, generators):
        """The names of the loops among generators, comprehension's: all
        but those that assign their one item, as manifest.assigns tells."""
        return [
            self._loop_names[each]
            for each in generators
            if not manifest.assigns(comprehension, each)
        ]

    def _repeating(self, child, parent):
        """The names, outermost first, of the loops of parent each pass of
        which runs child, a node right inside it, again."""
        if isinstance(parent, (ast.For, ast.While)):
            return [self._loop_names[parent]] if child in parent.body else []
        elif isinstance(parent, ast.comprehension) and isinstance(
            self.parents[parent], manifest.INLINED
        ):
            comprehension = self.parents[parent]
            generators = comprehension.generators
            upto = generators.index(parent) + (child is not parent.iter)
            return self._looping(comprehension, generators[:upto])
        elif isinstance(parent, manifest.INLINED) and not isinstance(
            child, ast.comprehension
        ):
            return self._looping(parent, parent.generators)
        else:
            return []

    def scope(self, node):
        """The node whose code object runs node's code: its innermost
        function, class, lambda or generator, else the module's tree."""
        while not isinstance(node, (*SCOPES, ast.Module)):
            node = self.parents[node]
        return node


def _scopes(tree):
    """{key: node} of each node of tree that Python compiles to a code
    object of its own, a def, class, lambda or generator expression, by
    its key as scopes.code_key gives it."""
    return {
        code_key(node): node
        for node in ast.walk(tree)
        if isinstance(node, SCOPES)
    }


def _entries(file):
    """{key: name} of each function of file, a source_file.File, whose own
    code file measures, by its key as scopes.code_key gives it, named where
    its def starts, eg {("pay", 1): "k.py:1:0"}."""
    return {
        code_key(node): file.columns.name(
            file.path, node.lineno, node.col_offset
        )
        for node in ast.walk(file.tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        if file.measures(code_key(node))
    }


def case_patterns(match):
    """The leaf index of each of match's cases' patterns, in order, as the
    manifest orders its leaves: each case's pattern, then its guard, when
    it has one. Example: case 1 if a, case 2 gives (0, 2)."""
    found = []
    at = 0
    for case in match.cases:
        found.append(at)
        at += 1 + (case.guard is not None)
    return tuple(found)
