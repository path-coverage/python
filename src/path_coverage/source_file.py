"""File, a covered source file parsed once, carried to everything that
reads it rather than re-parsed by each."""

import ast
import hashlib
from typing import NamedTuple

from path_coverage import manifest, scopes
from path_coverage.columns import Columns


class File(NamedTuple):
    """A covered file, parsed once. It holds its path and text, the one
    tree parsed from it, its decisions with the node of that tree each
    is, its Columns, its disabled lines, and the sha256 of its text."""

    path: str
    text: str
    tree: object
    decisions: dict
    nodes: dict
    columns: Columns
    disabled: set
    sha256: str
    evaluating: dict
    flowing: dict
    measured: frozenset

    @classmethod
    def of(cls, path, text, measured):
        """The File of text, the source at path, holding only what its
        cover measures. measured is the keys of that code, as scopes.parse's
        kept gives them. It holds only the decisions that code evaluates,
        named in path, with their nodes in the one tree its parse gives. It
        holds the Columns of its text and the line numbers it disables, as
        manifest.found gives them, and the hex sha256 of its text's UTF-8
        bytes. Its evaluating gives each node of its tree the key of the
        code that evaluates it, as scopes.code_scopes has it; its flowing
        the key of the code whose flow runs it, as scopes.flow_scopes has
        it."""
        columns = Columns(text)
        tree, decisions, nodes, disabled = manifest.found(text, path, columns)
        sha256 = hashlib.sha256(text.encode()).hexdigest()
        found = cls(
            path,
            text,
            tree,
            decisions,
            nodes,
            columns,
            disabled,
            sha256,
            scopes.code_scopes(tree),
            scopes.flow_scopes(tree),
            frozenset(measured),
        )
        return found.kept(
            {name for name, node in nodes.items() if found.evaluated(node)}
        )

    @classmethod
    def whole(cls, path, text):
        """The File of text, the source at path, as a cover of the whole
        file measures it: every decision of its module's code and of each
        of its scopes', as scopes.whole keys them."""
        return cls.of(path, text, scopes.whole(text))

    @staticmethod
    def same_files(run, files, listed):
        """Raises ValueError naming run, a saved run's path, and each
        file that differs, unless files, {path: File}, are the files
        listed, {path: sha256}, as run's JSON report lists them: the same
        paths, each with the same text. A run of other text may have other
        decisions."""
        now = {path: file.sha256 for path, file in files.items()}
        differing = sorted({path for path, _ in now.items() ^ listed.items()})
        if differing:
            raise ValueError(
                f"{run} measured other files: {', '.join(differing)}"
            )

    def measures(self, key):
        """True when this File's cover measures the code object of key,
        (co_name, co_firstlineno) as scopes.code_key gives it."""
        return key in self.measured

    def functions(self):
        """Each def of this File's tree whose own code its cover measures,
        outer before inner: the one place that says which functions a
        File has paths for."""
        return [
            node
            for node in ast.walk(self.tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            if self.measures(scopes.code_key(node))
        ]

    def evaluated(self, node):
        """True when node, of this File's tree, is evaluated by code its
        cover measures: a def's default by the code around the def, as
        evaluating has it, not by the def's own."""
        return self.measures(self.evaluating[node])

    def kept(self, keeping):
        """This File with only its decisions that keeping names, and only
        their nodes, so the two always name the same decisions."""
        names = [name for name in self.decisions if name in keeping]
        return self._replace(
            decisions={name: self.decisions[name] for name in names},
            nodes={name: self.nodes[name] for name in names},
        )
