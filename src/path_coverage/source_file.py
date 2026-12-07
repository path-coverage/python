"""File, a covered source file parsed once, carried to everything that
reads it rather than re-parsed by each."""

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
    evaluated_in: dict

    @classmethod
    def of(cls, path, text):
        """The File of text, the source at path, its decisions named in
        path, their nodes in the one tree its parse gives, the Columns of
        its text, and the line numbers it disables, as manifest.found gives
        them. Its sha256 is the hex digest of its text's UTF-8 bytes. Its
        evaluated_in gives each decision the first line of the code that
        evaluates it, as scopes.code_lines has it."""
        columns = Columns(text)
        tree, decisions, nodes, disabled = manifest.found(text, path, columns)
        sha256 = hashlib.sha256(text.encode()).hexdigest()
        lines = scopes.code_lines(tree)
        evaluated_in = {name: lines[node] for name, node in nodes.items()}
        return cls(
            path,
            text,
            tree,
            decisions,
            nodes,
            columns,
            disabled,
            sha256,
            evaluated_in,
        )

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

    def measured_by(self, lines):
        """The names of this File's decisions a cover keeping lines, its
        kept line numbers, measures: those whose code starts on one of
        them, as evaluated_in gives it."""
        return {
            name for name, line in self.evaluated_in.items() if line in lines
        }

    def kept(self, keeping):
        """This File with only its decisions that keeping names, and only
        their nodes, so the two always name the same decisions."""
        names = [name for name in self.decisions if name in keeping]
        return self._replace(
            decisions={name: self.decisions[name] for name in names},
            nodes={name: self.nodes[name] for name in names},
        )
