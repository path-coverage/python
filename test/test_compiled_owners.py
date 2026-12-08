import ast

import pytest

import compiled_owners
from sources import source_of


def test_7b42c901():
    """Example: FEE set by a conditional on VIP, asked the owner of a
    conditional on line 3, past FEE's last line.
    No compiled code runs that decision, so owners raises, naming its
    count of owners, 0, rather than guessing one."""
    text = source_of("FEE = 5 if VIP else 10")
    elsewhere = source_of("", "", "RATE = 2 if FAST else 1")
    [node] = [
        node
        for node in ast.walk(ast.parse(elsewhere))
        if isinstance(node, ast.IfExp)
    ]
    with pytest.raises(AssertionError, match="^0 owners of"):
        compiled_owners.owners(text, {"k.py:3:9": node})
