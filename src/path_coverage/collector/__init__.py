"""Receives the JSON reports the post reporter sends, so the runs that sent
them, eg failing docker build steps, can be merged and reported on once
they are all done. Run as path_coverage_collector PORT DIR."""

import http.client
import os
import signal
import socket
import sys
import tempfile
import threading
from pathlib import Path

HELP = """\
Usage: path_coverage_collector PORT DIR

Listens on PORT and saves each JSON report the post reporter
sends as DIR/run-0001.json, DIR/run-0002.json, and so on,
creating DIR if need be. A 200 means the report is saved.

GET /alive answers 200 while it runs.
GET /ready answers 200 when DIR is writable, 503 when not.

Runs until sent TERM. It then stops accepting connections,
finishes the report in hand, and exits 0.

Options:
  -h    Show this help

Example:
  path_coverage_collector 4570 /tmp/paths/runs
"""

# How often, in seconds, serve looks up from accepting to see if it is to
# stop.
POLL = 0.2

# How long, in seconds, serve waits on a client that has stopped sending.
CLIENT_TIMEOUT = 5

# The check each probe, a request line's method and target, makes of the
# collector's dir: GET /alive passes whenever the collector answers; GET
# /ready only when dir is a writable directory, so a report sent now could
# be saved.
PROBES = {
    (b"GET", b"/alive"): lambda directory: True,
    (b"GET", b"/ready"): lambda directory: (
        directory.is_dir() and os.access(directory, os.W_OK)
    ),
}

# The header giving the length of a request's or a reply's body.
CONTENT_LENGTH = "Content-Length"


def serve(server, directory, stop):
    """Answers every request on server, a listening socket, until stop (a
    threading.Event) is set, then returns, any request in hand finished
    first. Each report is saved in directory as run-0001.json,
    run-0002.json, and so on, in the order they arrive. A connection
    sending no request, eg a check that the collector is up, is skipped,
    as is one that stops sending for CLIENT_TIMEOUT seconds."""
    directory = Path(directory)
    server.settimeout(POLL)
    n = 0
    while not stop.is_set():
        try:
            client, _ = server.accept()
        except TimeoutError:
            continue
        client.settimeout(CLIENT_TIMEOUT)
        with client:
            try:
                saved = _receive(client, directory, f"run-{n + 1:04d}.json")
            except TimeoutError:
                continue
            if saved:
                n += 1


def _receive(client, directory, name):
    """Answers the one HTTP request on client, and returns whether a report
    was saved in directory as name. A client that closes without sending a
    request is closed unanswered. A request whose method and target are a
    probe's is answered by that probe; any other is a report. Headers
    http.client refuses to read, eg more than 100 of them, are answered
    400, so the collector goes on serving."""
    reader = client.makefile("rb")
    request = reader.readline().split()
    if not request:
        return False
    try:
        headers = http.client.parse_headers(reader)
    except http.client.HTTPException:
        _reply(client, "400 Bad Request")
        return False
    probe = PROBES.get(tuple(request[:2]))
    if probe:
        _reply(
            client, "200 OK" if probe(directory) else "503 Service Unavailable"
        )
        return False
    else:
        return _answer(client, reader, headers, directory / name)


def _answer(client, reader, headers, path):
    """Reads the body of a request with headers, an http.client message,
    and saves it at path. The
    200 is sent only once it is saved, so a 200 always means the report is
    on disk. A body shorter than its Content-Length, eg from a sender that
    died mid-send, is answered 400 and not saved. A save that fails is
    answered 500. Returns whether it was saved."""
    length = int(headers.get(CONTENT_LENGTH, 0))
    body = reader.read(length)
    if len(body) < length:
        _reply(client, "400 Bad Request")
        return False
    try:
        _save(path, body)
    except OSError:
        _reply(client, "500 Internal Server Error")
        return False
    _reply(client, "200 OK")
    return True


def _save(path, body):
    """Saves body at path whole or not at all: it is written to a fresh
    temporary file beside path, shared with no other save, then renamed,
    so a collector stopped mid-write leaves no partial report under a
    run's name. Beside path, the rename stays on one filesystem, and the
    system temp dir, read-only in some containers, is never written."""
    handle, temporary = tempfile.mkstemp(dir=path.parent)
    with os.fdopen(handle, "wb") as file:
        file.write(body)
    os.replace(temporary, path)


def _reply(client, status):
    """Writes an HTTP response of status, with no body, to client."""
    client.sendall(f"HTTP/1.1 {status}\r\n{CONTENT_LENGTH}: 0\r\n\r\n".encode())


def main(argv):
    """The path_coverage_collector command: serves on PORT into DIR until
    sent TERM, then exits 0; -h prints its help."""
    if argv[:1] == ["-h"]:
        print(HELP, end="")
        return 0
    port, directory = argv
    Path(directory).mkdir(parents=True, exist_ok=True)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    # It listens on every interface, as runs in docker containers reach it
    # through host.docker.internal.
    with socket.create_server(("0.0.0.0", int(port))) as server:  # noqa: S104
        serve(server, directory, stop)
    return 0


def command():
    """The installed path_coverage_collector script's entry point, and
    python -m path_coverage.collector's."""
    sys.exit(main(sys.argv[1:]))
