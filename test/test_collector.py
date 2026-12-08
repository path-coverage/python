import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

from path_coverage import collector
from path_coverage.collector import serve
from path_coverage.post import deliver

REPORT = {"decisions": {"src/kata.py:3:11": [{"truthy": 1, "falsy": 1}]}}
SRC = str(Path(__file__).parent.parent / "src")


def _free_port():
    """A local port nothing listens on: one the system just gave a server,
    closed again, for a collector to start on or a deliver to find no
    collector at."""
    probe = socket.create_server(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


def _serving(directory):
    """A listening socket, its port, a stop event, and a thread serving it
    into directory."""
    server = socket.create_server(("127.0.0.1", 0))
    stop = threading.Event()
    thread = threading.Thread(target=serve, args=(server, directory, stop))
    thread.start()
    return server, server.getsockname()[1], stop, thread


def _stopped(server, stop, thread):
    """Stops serving, and closes server once serve has returned."""
    stop.set()
    thread.join(5)
    server.close()


def _exchange(port, request):
    """Sends request on a connection of its own, closes its writing side,
    and returns the whole reply."""
    with socket.create_connection(("127.0.0.1", port)) as client:
        client.sendall(request)
        client.shutdown(socket.SHUT_WR)
        chunks = []
        while chunk := client.recv(4096):
            chunks.append(chunk)
    return b"".join(chunks).decode()


def _report_posted(port):
    """The whole reply to REPORT, POSTed to /runs on its own connection
    to port, with its Content-Length."""
    body = json.dumps(REPORT).encode()
    request = b"POST /runs HTTP/1.1\r\nContent-Length: %d\r\n\r\n%s" % (
        len(body),
        body,
    )
    return _exchange(port, request)


def test_6c2b8e01(tmp_path):
    """Example: three reports POSTed one after the other.
    The collector saves each as a file of its own, numbered in the order
    they arrive, ready to be merged once every run is done."""
    server, port, stop, thread = _serving(tmp_path)
    assert deliver(json.dumps(REPORT), f"http://127.0.0.1:{port}/runs") == 200
    assert (
        deliver(json.dumps({"decisions": {}}), f"http://127.0.0.1:{port}/runs")
        == 200
    )
    assert (
        deliver(
            json.dumps({"decisions": {}, "paths": {}}),
            f"http://127.0.0.1:{port}/runs",
        )
        == 200
    )
    _stopped(server, stop, thread)
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "run-0001.json",
        "run-0002.json",
        "run-0003.json",
    ]
    assert json.loads((tmp_path / "run-0001.json").read_text()) == REPORT
    assert json.loads((tmp_path / "run-0003.json").read_text()) == {
        "decisions": {},
        "paths": {},
    }


def test_6c2b8e0e(tmp_path, monkeypatch):
    """Example: a report arriving ten polls after the collector starts, as
    when the test runs it serves start a while after it. The collector
    keeps serving through every poll that finds no connection, so the
    report is saved and answered 200."""
    monkeypatch.setattr(collector, "POLL", 0.01)
    server, port, stop, thread = _serving(tmp_path)
    time.sleep(0.1)
    serving = thread.is_alive()
    saved = deliver(json.dumps(REPORT), f"http://127.0.0.1:{port}/runs")
    _stopped(server, stop, thread)
    assert (serving, saved) == (True, 200)
    assert json.loads((tmp_path / "run-0001.json").read_text()) == REPORT


def test_6c2b8e15(tmp_path, monkeypatch):
    """Example: a client that connects and sends nothing, as a run killed
    mid-connect leaves, then a report from another run. The stalled client
    is closed unanswered once it has kept the collector waiting longer
    than CLIENT_TIMEOUT, and the collector goes on serving, so the report
    is saved and answered 200."""
    monkeypatch.setattr(collector, "POLL", 0.01)
    monkeypatch.setattr(collector, "CLIENT_TIMEOUT", 0.05)
    server, port, stop, thread = _serving(tmp_path)
    with socket.create_connection(("127.0.0.1", port)):
        time.sleep(0.1)
        saved = deliver(json.dumps(REPORT), f"http://127.0.0.1:{port}/runs")
    serving = thread.is_alive()
    _stopped(server, stop, thread)
    assert (serving, saved) == (True, 200)
    assert [p.name for p in tmp_path.iterdir()] == ["run-0001.json"]
    assert json.loads((tmp_path / "run-0001.json").read_text()) == REPORT


def test_6c2b8e02(tmp_path):
    """Example: a collector saving into a dir that does not exist.
    A report it cannot save is not acknowledged: the reply is 500.
    A 200 means the report is already saved."""
    server, port, stop, thread = _serving(tmp_path / "missing")
    reply = _report_posted(port)
    _stopped(server, stop, thread)
    assert (
        reply
        == "HTTP/1.1 500 Internal Server Error\r\nContent-Length: 0\r\n\r\n"
    )


def test_6c2b8e16(tmp_path, monkeypatch):
    """Example: a report sent to a collector whose system temp dir cannot
    be written, as in a container with a read-only /tmp.
    It writes the report beside where it is saved, never in the system
    temp dir, so it is saved and answered 200, and its dir holds only the
    saved report."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "unwritable"))
    runs = tmp_path / "runs"
    runs.mkdir()
    server, port, stop, thread = _serving(runs)
    saved = deliver(json.dumps(REPORT), f"http://127.0.0.1:{port}/runs")
    _stopped(server, stop, thread)
    assert saved == 200
    assert [p.name for p in runs.iterdir()] == ["run-0001.json"]
    assert json.loads((runs / "run-0001.json").read_text()) == REPORT


def test_6c2b8e17(tmp_path):
    """Example: a POST with 101 headers, more than the collector reads,
    then a report from another run.
    The request is answered 400 and not saved, and the collector goes on
    serving, so the report is saved as run-0001.json and answered 200."""
    server, port, stop, thread = _serving(tmp_path)
    headers = b"".join(b"X-Run-%d: 1\r\n" % n for n in range(101))
    reply = _exchange(port, b"POST /runs HTTP/1.1\r\n" + headers + b"\r\n")
    saved = deliver(json.dumps(REPORT), f"http://127.0.0.1:{port}/runs")
    _stopped(server, stop, thread)
    assert (reply, saved) == (
        "HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n",
        200,
    )
    assert [p.name for p in tmp_path.iterdir()] == ["run-0001.json"]


def test_6c2b8e0f(tmp_path):
    """Example: a report the collector cannot save, as its dir is missing,
    then the dir made and a second report sent. A report not saved takes
    no number, so the second is run-0001.json."""
    runs = tmp_path / "runs"
    server, port, stop, thread = _serving(runs)
    failed = deliver(
        json.dumps({"decisions": {}}), f"http://127.0.0.1:{port}/runs"
    )
    runs.mkdir()
    saved = deliver(json.dumps(REPORT), f"http://127.0.0.1:{port}/runs")
    _stopped(server, stop, thread)
    assert (failed, saved) == (500, 200)
    assert [p.name for p in runs.iterdir()] == ["run-0001.json"]
    assert json.loads((runs / "run-0001.json").read_text()) == REPORT


def test_6c2b8e10(tmp_path):
    """Example: a report POSTed to /alive. Only a GET of /alive or /ready
    is a probe; a POST to either is a report, saved like any other."""
    server, port, stop, thread = _serving(tmp_path)
    assert deliver(json.dumps(REPORT), f"http://127.0.0.1:{port}/alive") == 200
    _stopped(server, stop, thread)
    assert json.loads((tmp_path / "run-0001.json").read_text()) == REPORT


def test_6c2b8e03(tmp_path):
    """Example: a POST with Content-Length 120 whose sender stops after
    10 bytes, as when it dies mid-send.
    The body is not a whole report, so nothing is saved.
    The reply is 400. A whole report sent next takes the first number."""
    server, port, stop, thread = _serving(tmp_path)
    reply = _exchange(
        port,
        b'POST /runs HTTP/1.1\r\nContent-Length: 120\r\n\r\n{"decisions":{',
    )
    unsaved = sorted(p.name for p in tmp_path.iterdir())
    whole = _report_posted(port)
    _stopped(server, stop, thread)
    assert reply == "HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n"
    assert whole == "HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n"
    assert unsaved == []
    assert [p.name for p in tmp_path.iterdir()] == ["run-0001.json"]


def test_6c2b8e04(tmp_path):
    """Example: GET /alive, GET /ready, then a POST, and GET /ready to a
    collector whose dir is missing
    /alive is answered 200 while the collector runs.
    /ready is answered 200 when its dir is writable, 503 when not.
    Neither saves anything or uses up a run number."""
    server, port, stop, thread = _serving(tmp_path)
    alive = _exchange(port, b"GET /alive HTTP/1.1\r\n\r\n")
    ready = _exchange(port, b"GET /ready HTTP/1.1\r\n\r\n")
    deliver(json.dumps(REPORT), f"http://127.0.0.1:{port}/")
    _stopped(server, stop, thread)
    ok = "HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n"
    assert [alive, ready] == [ok, ok]
    assert [p.name for p in tmp_path.iterdir()] == ["run-0001.json"]
    server, port, stop, thread = _serving(tmp_path / "missing")
    unready = _exchange(port, b"GET /ready HTTP/1.1\r\n\r\n")
    _stopped(server, stop, thread)
    assert (
        unready
        == "HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\n\r\n"
    )


def test_6c2b8e08(tmp_path):
    """Example: a connection closed without a request, as a TCP liveness
    check makes, then a POST.
    The empty connection is closed unanswered and saves nothing, so the
    POST's report is still run 1."""
    server, port, stop, thread = _serving(tmp_path)
    assert _exchange(port, b"") == ""
    assert deliver(json.dumps(REPORT), f"http://127.0.0.1:{port}/runs") == 200
    _stopped(server, stop, thread)
    assert [p.name for p in tmp_path.iterdir()] == ["run-0001.json"]


def test_6c2b8e0c(tmp_path):
    """Example: a report delivered to http://127.0.0.1:PORT, a url with no
    path.
    It is POSTed to /, and the collector saves it."""
    server, port, stop, thread = _serving(tmp_path)
    status = deliver(json.dumps(REPORT), f"http://127.0.0.1:{port}")
    _stopped(server, stop, thread)
    assert status == 200
    assert json.loads((tmp_path / "run-0001.json").read_text()) == REPORT


def test_6c2b8e12():
    """Example: a report delivered to http://127.0.0.1:PORT, a url with no
    path, a plain socket listening there and replying 200.
    The request line deliver sends POSTs to /."""
    status, request, _ = _plain_answer(json.dumps(REPORT), "")
    assert (status, request[0]) == (200, b"POST / HTTP/1.1\r\n")


def test_6c2b8e13():
    """Example: a report delivered to http://127.0.0.1:PORT/runs, a plain
    socket listening there and replying 200.
    deliver POSTs to /runs, saying its body is JSON, and how long."""
    body = json.dumps(REPORT)
    status, request, port = _plain_answer(body, "/runs")
    assert (status, request) == (
        200,
        [
            b"POST /runs HTTP/1.1\r\n",
            f"Host: 127.0.0.1:{port}\r\n".encode(),
            b"Accept-Encoding: identity\r\n",
            f"Content-Length: {len(body)}\r\n".encode(),
            b"Content-Type: application/json\r\n",
        ],
    )


def test_6c2b8e14():
    """Example: a report delivered to a socket that accepts it and never
    answers.
    deliver waits a second for the reply, then passes over it in silence,
    returning None."""
    server = socket.create_server(("127.0.0.1", 0))
    done = threading.Event()

    def hold():
        """Accepts the one connection and holds it, silent, until done, or
        for 3 seconds at most."""
        client, _ = server.accept()
        with client:
            done.wait(3)

    thread = threading.Thread(target=hold)
    thread.start()
    start = time.monotonic()
    status = deliver(
        json.dumps(REPORT), f"http://127.0.0.1:{server.getsockname()[1]}/runs"
    )
    elapsed = time.monotonic() - start
    done.set()
    thread.join()
    server.close()
    assert (status, 1 <= elapsed < 1.5) == (None, True)


def _plain_answer(body, path):
    """(status, request, port) of delivering body to path at a plain socket
    on port that replies 200: deliver's status, and the request's lines up
    to the blank line ending its headers."""
    server = socket.create_server(("127.0.0.1", 0))
    port = server.getsockname()[1]
    received = []

    def answer():
        """Reads the one request's lines up to its headers' end, then
        replies 200."""
        client, _ = server.accept()
        with client, client.makefile("rb") as reader:
            received.extend(iter(reader.readline, b"\r\n"))
            client.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n")

    thread = threading.Thread(target=answer)
    thread.start()
    status = deliver(body, f"http://127.0.0.1:{port}{path}")
    thread.join()
    server.close()
    return status, received, port


def test_6c2b8e09(tmp_path):
    """Example: GET /ready to a collector whose dir exists but is read-only.
    A report sent now could not be saved, so it is answered 503."""
    runs = tmp_path / "runs"
    runs.mkdir()
    runs.chmod(0o500)
    server, port, stop, thread = _serving(runs)
    unready = _exchange(port, b"GET /ready HTTP/1.1\r\n\r\n")
    _stopped(server, stop, thread)
    runs.chmod(0o700)
    assert (
        unready
        == "HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\n\r\n"
    )


@pytest.mark.parametrize("args", [["-h"], ["-h", "9000", "runs"]])
def test_6c2b8e0a(monkeypatch, capsys, args):
    """Example: path_coverage_collector -h, its entry point run in this
    process, alone and followed by a PORT and DIR.
    A first argument of -h prints its usage, exactly, and exits 0, whatever
    follows it."""
    monkeypatch.setattr(sys, "argv", ["path_coverage_collector", *args])
    with pytest.raises(SystemExit) as exited:
        collector.command()
    assert exited.value.code == 0
    out = capsys.readouterr().out
    assert (
        out.startswith("Usage: path_coverage_collector PORT DIR\n"),
        out,
    ) == (True, collector.HELP)


def test_6c2b8e0b(tmp_path):
    """Example: the collector's main, run in this process with a DIR whose
    parent is missing too, sent a report, then TERM.
    It creates DIR and its parent, saves the report, and on TERM stops
    serving and returns 0."""
    runs = tmp_path / "reports" / "runs"
    assert _main_sent_report(runs) == (0, [200])
    assert json.loads((runs / "run-0001.json").read_text()) == REPORT


def test_6c2b8e11(tmp_path):
    """Example: the collector's main, run in this process with a DIR that
    already exists, as when a collector is started again, sent a report,
    then TERM. It serves into the dir it finds."""
    runs = tmp_path / "runs"
    runs.mkdir()
    assert _main_sent_report(runs) == (0, [200])
    assert json.loads((runs / "run-0001.json").read_text()) == REPORT


def _main_sent_report(runs):
    """Runs the collector's main in this process, serving into runs, while
    a thread POSTs it one report and then sends TERM. Returns main's exit
    status and the replies the report got."""
    port = _free_port()
    replies = []

    def send_then_term():
        """POSTs a report until the collector answers, then sends TERM;
        deliver gives None while no collector is listening."""
        while (
            status := deliver(json.dumps(REPORT), f"http://127.0.0.1:{port}/")
        ) is None:
            time.sleep(0.05)
        replies.append(status)
        os.kill(os.getpid(), signal.SIGTERM)

    previous = signal.getsignal(signal.SIGTERM)
    threading.Thread(target=send_then_term, daemon=True).start()
    try:
        status = collector.main([str(port), str(runs)])
    finally:
        signal.signal(signal.SIGTERM, previous)
    return status, replies


def test_6c2b8e05():
    """Example: a collector that is not running
    deliver passes over it in silence, returning None, so the run's own
    output and exit status stay as they are."""
    port = _free_port()
    assert deliver(json.dumps(REPORT), f"http://127.0.0.1:{port}/") is None


def test_6c2b8e0d():
    """Example: a collector that is not running, its url with no path; and
    a collector url whose host holds a space, with a path and without.
    deliver passes over each in silence, returning None: one it cannot
    connect to, and one whose host no connection can even be made for."""
    port = _free_port()
    urls = [
        f"http://127.0.0.1:{port}",
        f"http://collector host:{port}/runs",
        f"http://collector host:{port}",
    ]
    assert [deliver(json.dumps(REPORT), url) for url in urls] == [
        None,
        None,
        None,
    ]


def test_6c2b8e06(tmp_path):
    """Example: python -m path_coverage.collector PORT DIR, sent half a
    report, then TERM, then the rest.
    It creates DIR, finishes the report in hand, saves it, answers 200,
    and exits 0, printing nothing."""
    port = _free_port()
    runs = tmp_path / "runs"
    process = subprocess.Popen(
        [sys.executable, "-m", "path_coverage.collector", str(port), str(runs)],
        env={**os.environ, "PYTHONPATH": SRC},
        stderr=subprocess.PIPE,
    )
    while True:
        try:
            assert _exchange(port, b"GET /ready HTTP/1.1\r\n\r\n").startswith(
                "HTTP/1.1 200"
            )
            break
        except OSError:
            time.sleep(0.1)
    body = json.dumps(REPORT).encode()
    half = len(body) // 2
    with socket.create_connection(("127.0.0.1", port)) as client:
        client.sendall(
            b"POST / HTTP/1.1\r\nContent-Length: %d\r\n\r\n" % len(body)
            + body[:half]
        )
        time.sleep(0.2)
        process.send_signal(signal.SIGTERM)
        time.sleep(0.2)
        client.sendall(body[half:])
        client.shutdown(socket.SHUT_WR)
        reply = client.recv(4096).decode()
    _, stderr = process.communicate(timeout=5)
    assert reply == "HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n"
    assert json.loads((runs / "run-0001.json").read_text()) == REPORT
    assert [process.returncode, stderr] == [0, b""]


def test_6c2b8e07():
    """Example: python -m path_coverage.collector -h.
    It prints its usage, with an example, and exits 0."""
    done = subprocess.run(
        [sys.executable, "-m", "path_coverage.collector", "-h"],
        env={**os.environ, "PYTHONPATH": SRC},
        capture_output=True,
        text=True,
        check=False,
    )
    assert [done.returncode, done.stderr] == [0, ""]
    assert "Usage: path_coverage_collector PORT DIR" in done.stdout
    assert "path_coverage_collector 4570 " in done.stdout
