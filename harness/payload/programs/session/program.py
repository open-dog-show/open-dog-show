"""The `SessionEnd` hook's program (ADR-0034, ADR-0047): a detached tally writes the Session record.

Claude Code runs `python -m payload.programs.session.program hook` when a
session ends, the event as JSON on stdin; the Payload's
`hooks/claude-session-end.json` registers it. The hooks share a short time
budget, so the hook reads the event's session id, transcript and folder,
starts the tally as a process of its own that outlives it, and exits at
once: 0 once the tally started, 1 when it could not start, 2 on an event it
cannot read. A session the headless port started, which carries
`HARNESS_HEADLESS`, starts no tally and exits 0: its program reports its
usage itself, so only a conversation gets a Session record. On Windows the
tally leaves Claude Code's job where the job lets it, and starts inside it
where not. A hook that never fired, or a tally that
failed, loses the session's number: the capture is best-effort, and the
session has no record, a gap the nightly roll-up (#175) is to show.

The tally, `python -m payload.programs.session.program tally <root> <session>
<transcript>`, reads the transcript (none read is an empty one), the branch
checked out at `<root>`, and the launcher's `HARNESS_ASSIGNMENT` and
`HARNESS_ASSIGNED_MODEL` from the environment the session handed its hooks,
and writes the Session record onto the target's `scoreboard` branch through
the GitHub port, unattested, since nothing outside the developer's machine
saw it. The record is keyed by the session id, so a resumed session that ends
again rewrites it. It exits 0 once written and 1 when the write failed. A
command line the program cannot read exits 2, writing nothing.
"""

import argparse
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git, scoreboard
from payload.programs.files import PAYLOAD, read_bytes
from payload.programs.github import GhCli, GitHub, GitHubError
from payload.programs.headless.claude import HEADLESS
from payload.programs.launcher import ASSIGNED_MODEL, ASSIGNMENT
from payload.programs.scoreboard import ScoreboardError, Stamp
from payload.programs.session.tally import Ending, Launched, session_record

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

WRITTEN, FAILED, REFUSED = 0, 1, 2
STARTED = WRITTEN
MODULE = "payload.programs.session.program"
# Windows: no console, so the tally outlives the hook; out of Claude Code's job where it may.
DETACHED = getattr(subprocess, "DETACHED_PROCESS", 0)
BREAKAWAY = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)


class SessionEventError(Exception):
    """The `SessionEnd` event is not the shape the hook reads; the message names the field."""


@dataclass(frozen=True)
class SessionEnd:
    """What the hook reads of the event: the session's id, its transcript and its folder."""

    session: str
    transcript: Path
    folder: Path


@dataclass(frozen=True)
class Shell:
    """The program's effects: the event read, a process started, the port and the environment."""

    event: Callable[[], str]
    start: Callable[[Sequence[str]], None]
    github: Callable[[Path], GitHub]
    environ: Mapping[str, str]


def session_end(event: str) -> SessionEnd:
    """Return the session end the event names.

    Raises:
        SessionEventError: the event is no JSON object, or a field is missing or no text.
    """
    try:
        document = json.loads(event)
    except json.JSONDecodeError as unread:
        msg = f"the SessionEnd event is no JSON: {unread}"
        raise SessionEventError(msg) from unread
    if not isinstance(document, dict):
        msg = "the SessionEnd event is no JSON object"
        raise SessionEventError(msg)
    session, transcript, folder = (
        _text(document, field) for field in ("session_id", "transcript_path", "cwd")
    )
    return SessionEnd(session, Path(transcript), Path(folder))


def tally_command(ended: SessionEnd) -> tuple[str, ...]:
    """Return the command line that tallies the ended session, run from the Payload's project."""
    return (
        sys.executable,
        "-m",
        MODULE,
        "tally",
        str(ended.folder),
        ended.session,
        str(ended.transcript),
    )


def launched(environ: Mapping[str, str]) -> Launched | None:
    """Return the launcher's assignment in the environment; None for a session it did not open."""
    key, model = environ.get(ASSIGNMENT, ""), environ.get(ASSIGNED_MODEL, "")
    return Launched(key, model) if key and model else None


def hook(shell: Shell) -> int:
    """Start the tally of the session the event names, detached; 0 started, 1 not, 2 unread."""
    if shell.environ.get(HEADLESS):
        return STARTED
    try:
        ended = session_end(shell.event())
    except SessionEventError as unread:
        print(f"session hook: {unread}", file=sys.stderr)  # noqa: T201 - why no tally started
        return REFUSED
    try:
        shell.start(tally_command(ended))
    except OSError as unstarted:
        print(f"session hook: the tally did not start: {unstarted}", file=sys.stderr)  # noqa: T201
        return FAILED
    return STARTED


def tally(arguments: argparse.Namespace, shell: Shell) -> int:
    """Write the ended session's Session record onto `scoreboard`; 0 written, 1 failed."""
    root: Path = arguments.root
    ending = Ending(arguments.session, _branch(root), launched(shell.environ))
    record = session_record(ending, _read(arguments.transcript))
    try:
        stamp = Stamp(scoreboard.payload_version(), attested=False)
        scoreboard.write(shell.github(root), [record], stamp)
    except (GitHubError, ScoreboardError, git.GitError) as failed:
        print(f"session tally: {failed}", file=sys.stderr)  # noqa: T201 - why no record
        return FAILED
    return WRITTEN


def start_detached(argv: Sequence[str]) -> None:
    """Start `argv` from the Payload's project as a process that outlives this one.

    A Windows job that forbids breaking away refuses the start; it is made again inside the job.
    """
    try:
        _start(argv, DETACHED | BREAKAWAY)
    except PermissionError:
        _start(argv, DETACHED)


def _start(argv: Sequence[str], flags: int) -> None:
    subprocess.Popen(  # noqa: S603 - this interpreter, arguments built here
        argv,
        cwd=PAYLOAD.parent,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
        start_new_session=os.name != "nt",
    )


def real_shell() -> Shell:
    """Return the shell of a real run: stdin, a detached process, `gh`, this environment."""
    return Shell(sys.stdin.read, start_detached, GhCli, os.environ)


def main(argv: Sequence[str] | None = None, shell: Shell | None = None) -> int:
    """Run the hook or the tally the command line names; see the module for the exit codes."""
    parser = argparse.ArgumentParser(prog="session", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("hook", help="start the tally of the session the event on stdin names")
    counting = commands.add_parser("tally", help="write one ended session's Session record")
    counting.add_argument("root", type=Path, help="the session's folder in the target")
    counting.add_argument("session", help="the session's id")
    counting.add_argument("transcript", type=Path, help="the session's transcript")
    try:
        arguments = parser.parse_args(argv)
    except SystemExit:
        return REFUSED
    shell = shell or real_shell()
    return hook(shell) if arguments.command == "hook" else tally(arguments, shell)


def _text(document: Mapping[str, object], field: str) -> str:
    value = document.get(field)
    if not isinstance(value, str) or not value:
        msg = f"the SessionEnd event's `{field}` is {value!r}, not a text"
        raise SessionEventError(msg)
    return value


def _branch(root: Path) -> str | None:
    try:
        name = git.branch(root)
    except git.GitError:
        return None
    return None if name == "HEAD" else name


def _read(transcript: Path) -> str:
    content = read_bytes(transcript)
    return "" if content is None else content.decode("utf-8", errors="replace")


if __name__ == "__main__":
    sys.exit(main())
