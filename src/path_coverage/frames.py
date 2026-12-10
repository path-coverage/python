"""Finding the frame an event happened in by the code it runs: a callback
or an inserted call is reached through however many frames the caller
puts between, eg a decorator's, so its depth names no frame."""

import sys


def tree(code):
    """code and every code object nested in it, at any depth: the code a
    covered module's frames can run."""
    nested = [
        const for const in code.co_consts if isinstance(const, type(code))
    ]
    return [code, *(each for inner in nested for each in tree(inner))]


def key(frame):
    """The key an event in frame is logged by: the ids of frame and of the
    code it runs. The pair keeps code with no flow, eg a generator
    expression, from logging into the way of a finished call whose frame
    id CPython has reused."""
    return (id(frame), id(frame.f_code))


def running(code_ids):
    """The frame running code whose id is in code_ids: the nearest such
    frame up the stack from the caller's own. LookupError when none is, as
    an event logged under any other frame's key would be counted in the
    wrong call."""
    frame = sys._getframe(1)
    while frame is not None:
        if id(frame.f_code) in code_ids:
            return frame
        frame = frame.f_back
    raise LookupError(f"no frame runs any of {len(code_ids)} code objects")


def running_code(code):
    """Gives the frame that runs code, the nearest up the stack from the
    caller's own. It is found by code's identity, as a callback looks one
    up on every event. Raises LookupError when no frame runs code, as
    running does."""
    frame = sys._getframe(1)
    while frame is not None:
        if frame.f_code is code:
            return frame
        frame = frame.f_back
    raise LookupError(f"no frame runs {code.co_name}")
