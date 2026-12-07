"""File, a covered source file parsed once, carried to everything that
reads it rather than re-parsed by each."""

from typing import NamedTuple

from path_coverage import manifest, scopes
from path_coverage.columns import Columns


class File(NamedTuple):
    """A covered file, parsed once. It holds its path and text, the one
    tree parsed from it, its decisions with the node of that tree each
    is, its Columns, and its disabled lines."""

    path: str
    text: str
    tree: object
    decisions: dict
    nodes: dict
    columns: Columns
    disabled: set

    @classmethod
    def of(cls, path, text):
        """The File of text, the source at path, its decisions named in
        path, their nodes in the one tree its parse gives, the Columns of
        its text, and the line numbers it disables, as manifest.found gives
        them."""
        columns = Columns(text)
        tree, decisions, nodes, disabled = manifest.found(text, path, columns)
        return cls(path, text, tree, decisions, nodes, columns, disabled)

    def kept(self, lines):
        """This File with only the decisions on lines, line numbers, and
        only their nodes, so the two always name the same decisions."""
        names = [name for name in self.decisions if scopes.line(name) in lines]
        return self._replace(
            decisions={name: self.decisions[name] for name in names},
            nodes={name: self.nodes[name] for name in names},
        )
