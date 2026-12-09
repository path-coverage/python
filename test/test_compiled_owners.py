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


def test_7b42c902():
    """Example: a while loop on QUEUED, asked the owner of, as if a
    decision.
    No region is known for a while statement as a decision, so owners
    raises, naming it, rather than guessing what is evaluated."""
    text = source_of("while QUEUED:", "    QUEUED = ship()")
    [node] = ast.parse(text).body
    with pytest.raises(AssertionError, match=r"^no region for While\("):
        compiled_owners.owners(text, {"k.py:1:0": node})


def test_7b42c903():
    """Example: a def named __annotate__ with annotations of its own, its
    body a conditional on format.
    Python compiles two codes named __annotate__ loaded at the def's span,
    its body and the one evaluating its annotations, and where they are
    loaded cannot tell them apart, so owners raises rather than guess."""
    text = source_of(
        "def __annotate__(format: int, /) -> dict:",
        "    return {} if format == 1 else None",
    )
    [node] = [
        node
        for node in ast.walk(ast.parse(text))
        if isinstance(node, ast.IfExp)
    ]
    with pytest.raises(AssertionError, match="^2 codes of def __annotate__"):
        compiled_owners.owners(text, {"k.py:2:14": node})


def test_7b42c904():
    """Example: ship, which returns, then defines pack, its size defaulting
    to a conditional on WIDE.
    Nothing after the return is compiled, so no instruction evaluates the
    conditional, and its owner is the one the grammar gives: ship, as a
    default is evaluated outside the def it belongs to, in the body
    holding that def."""
    text = source_of(
        "def ship():",
        "    return 1",
        "    def pack(size=(1 if WIDE else 2)):",
        "        return size",
    )
    source = compiled_owners.Source(text)
    [node] = [
        node for node in ast.walk(source.tree) if isinstance(node, ast.IfExp)
    ]
    assert source.compiled(node) == set()
    assert source.owner(node) == ("def", 1, 0)
