"""The integration workflow's instances (ADR-0022, ADR-0073): one per Journey test, behind a proxy.

On main, the integration workflow's "deploy" is an instance of the target
started on the runner: its entry point, which `harness.yml` names under
`instance`, built on the Stack profile and run as a process with `PORT` set to
a free port. `run_journey_set` builds it once, then for each Journey test
starts a fresh instance, waits until it listens, puts a recording proxy in
front of it, runs the test against the proxy, whose URL it names in
`HARNESS_INSTANCE_URL`, and stops it. So every journey starts from a fresh
process, whose store is empty when it is in-process as the reference
target's is, and every crash belongs to the journey whose run it happened in.

The proxy records each response the instance answered, and answers a request
it could not pass on, the instance gone, as a bad gateway, itself a server
error. The instance's output, both streams, is its log. This module is the
shell: processes, sockets, threads and the clock sit here, and the Gates that
judge a run read only the values it returns (`journey_run.py`).
"""

import os
import socket
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, Any, override

from payload.programs.evidence.fields import RUNNER_FOLDER
from payload.programs.journey_run import Answered, InstanceRun, JourneyRun
from payload.programs.target_config import Stack, load_target_config
from payload.programs.typescript import profile

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

    from payload.programs.suite_report import FileResult

INSTANCE_URL = "HARNESS_INSTANCE_URL"
PORT = "PORT"
LOCALHOST = "127.0.0.1"
BUILD = f"{RUNNER_FOLDER}/instance"
READY_SECONDS = 30.0
POLL_SECONDS = 0.1
STOP_SECONDS = 10.0
REQUEST_SECONDS = 30.0
BAD_GATEWAY = 502
# Headers that hold for one hop only, which the proxy never passes on (RFC 9110, 7.6.1).
HOP_BY_HOP = frozenset(
    {"connection", "keep-alive", "transfer-encoding", "upgrade", "content-length"}
)


class InstanceError(Exception):
    """An instance could not be built or started, or never listened; the message names why."""


@dataclass(frozen=True)
class Started:
    """A running instance: its process, the port it listens on, and the file its output goes to."""

    process: subprocess.Popen[bytes]
    port: int
    log: Path


@dataclass(frozen=True)
class Forwarded:
    """One request the proxy passes on: its method, its path as sent, its headers and its body."""

    method: str
    path: str
    headers: Mapping[str, str]
    body: bytes | None


@dataclass
class Recorder:
    """What the proxy answered, appended to from its request threads under one lock."""

    upstream: int
    answered: list[Answered] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def record(self, answered: Answered) -> None:
        """Keep one response, in the order answered."""
        with self.lock:
            self.answered.append(answered)


class _Proxy(ThreadingHTTPServer):
    """The recording proxy's server, holding its recorder for its request handlers."""

    def __init__(self, recorder: Recorder) -> None:
        super().__init__((LOCALHOST, 0), _Forward)
        self.recorder = recorder


class _Forward(BaseHTTPRequestHandler):
    """Pass one request on to the instance, answer its response, and record it."""

    server: _Proxy

    def do_GET(self) -> None:
        """Pass a GET on."""
        self._forward()

    def do_HEAD(self) -> None:
        """Pass a HEAD on."""
        self._forward()

    def do_POST(self) -> None:
        """Pass a POST on."""
        self._forward()

    def do_PUT(self) -> None:
        """Pass a PUT on."""
        self._forward()

    def do_PATCH(self) -> None:
        """Pass a PATCH on."""
        self._forward()

    def do_DELETE(self) -> None:
        """Pass a DELETE on."""
        self._forward()

    @override
    def log_message(self, format: str, *args: Any) -> None:
        """Log nothing: the recorder keeps what the crash script reads."""

    def _forward(self) -> None:
        length = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(length) if length else None
        request = Forwarded(self.command, self.path, dict(self.headers.items()), body)
        try:
            status, answered_headers, content = _passed_on(self.server.recorder.upstream, request)
        except OSError, HTTPException:
            status, answered_headers, content = BAD_GATEWAY, {}, b""
        self.server.recorder.record(Answered(self.command, self.path, status))
        self.send_response(status)
        for name, value in answered_headers.items():
            self.send_header(name, value)
        self.send_header("content-length", str(len(content)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(content)


def _passed_on(port: int, request: Forwarded) -> tuple[int, dict[str, str], bytes]:
    """Send the request to the instance at `port`; return its status, headers and body."""
    connection = HTTPConnection(LOCALHOST, port, timeout=REQUEST_SECONDS)
    try:
        connection.request(
            request.method, request.path, body=request.body, headers=dict(request.headers)
        )
        response = connection.getresponse()
        content = response.read()
        kept = {k: v for k, v in response.getheaders() if k.lower() not in HOP_BY_HOP}
        return response.status, kept, content
    finally:
        connection.close()


@contextmanager
def proxied(upstream: int) -> Iterator[tuple[str, Recorder]]:
    """Run a recording proxy in front of the instance at `upstream`; yield its URL and recorder."""
    recorder = Recorder(upstream)
    server = _Proxy(recorder)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://{LOCALHOST}:{server.server_address[1]}", recorder
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def free_port() -> int:
    """Return a port free on the loopback interface now, for an instance to listen on."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind((LOCALHOST, 0))
        return int(probe.getsockname()[1])


def listens(port: int) -> bool:
    """Whether something accepts a connection on the loopback port."""
    try:
        with socket.create_connection((LOCALHOST, port), timeout=POLL_SECONDS):
            return True
    except OSError:
        return False


def start(command: Sequence[str], cwd: Path, log: Path) -> Started:
    """Start the instance on a free port, its output to `log`; return once it listens or ends.

    Raises:
        InstanceError: it neither listened nor ended within `READY_SECONDS`.
    """
    port = free_port()
    with log.open("wb") as output:
        process = subprocess.Popen(  # noqa: S603 - the Stack profile's command, built there
            list(command),
            cwd=cwd,
            env={**os.environ, PORT: str(port)},
            stdout=output,
            stderr=subprocess.STDOUT,
        )
    deadline = time.monotonic() + READY_SECONDS
    while process.poll() is None and not listens(port):
        if time.monotonic() > deadline:
            process.kill()
            process.wait()
            msg = f"the instance `{' '.join(command)}` did not listen on {port} in {READY_SECONDS}s"
            raise InstanceError(msg)
        time.sleep(POLL_SECONDS)
    return Started(process, port, log)


def stop(started: Started) -> int | None:
    """Stop the instance; return its exit status if it had ended by itself, None if it ran on."""
    exited = started.process.poll()
    if exited is None:
        started.process.terminate()
        try:
            started.process.wait(STOP_SECONDS)
        except subprocess.TimeoutExpired:
            started.process.kill()
            started.process.wait()
    return exited


def log_lines(log: Path) -> tuple[str, ...]:
    """Return each line the instance wrote, as text."""
    return tuple(log.read_bytes().decode("utf-8", errors="replace").splitlines())


def observe(home: Path, command: Sequence[str], test: str) -> JourneyRun:
    """Start a fresh instance, run the one Journey test against it through the proxy, stop it."""
    with tempfile.TemporaryDirectory() as scratch:
        started = start(command, home, Path(scratch) / "instance.log")
        try:
            with proxied(started.port) as (url, recorder):
                result = run_journey_test(home, test, {INSTANCE_URL: url})
        finally:
            exited = stop(started)
        instance = InstanceRun(log_lines(started.log), tuple(recorder.answered), exited)
        return JourneyRun(test, result, instance)


def journey_tests(home: Path) -> tuple[str, ...]:
    """Return each Journey test file at the home, sorted, as its Stack profile names one."""
    match load_target_config(home).stack:
        case Stack.TYPESCRIPT:
            return tuple(profile.journey_tests(home))


def build(home: Path) -> list[str]:
    """Build the instance's entry point `harness.yml` names; return the command that starts one.

    Raises:
        InstanceError: the config names no entry point, or the build failed.
    """
    config = load_target_config(home)
    if config.instance is None:
        msg = "harness.yml names no instance: the Journey tests have nothing to run against"
        raise InstanceError(msg)
    match config.stack:
        case Stack.TYPESCRIPT:
            try:
                return profile.build_instance(home, config.instance, home / BUILD)
            except profile.ToolError as failed:
                raise InstanceError(str(failed)) from failed


def run_journey_test(home: Path, test: str, environment: Mapping[str, str]) -> FileResult:
    """Run one Journey test at the home on its Stack profile, with the instance it is to reach."""
    match load_target_config(home).stack:
        case Stack.TYPESCRIPT:
            return profile.run_journey_test(home, test, environment)


def run_journey_set(home: Path) -> tuple[JourneyRun, ...]:
    """Run every Journey test at the home, each against an instance of its own; none if none.

    Raises:
        InstanceError: there is a Journey test and no instance could be built or started.
    """
    tests = journey_tests(home)
    if not tests:
        return ()
    command = build(home)
    return tuple(observe(home, command, test) for test in tests)
