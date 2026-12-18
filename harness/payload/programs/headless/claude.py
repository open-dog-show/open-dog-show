"""The programs' one port for a model call (ADR-0047), and its `claude -p` adapter.

Every step nobody talks to runs headless, so a program asks a model through
`Headless`: a pinned model ID and a prompt in, `claude -p`'s JSON result
document out, as bytes, which `result.py` reads. Tests hand a program a fake
that replays recorded result documents, so every model-calling program is
proved at its command line with no model call (seam C). `ClaudeCli` is the
port on the real runtime: `claude -p --model <id> --output-format json`, the
prompt on stdin, run at the target's root, with `HARNESS_HEADLESS` set, so
the Session tally's hook, which the target's settings may run when the call
ends, records no Session: the program reports the call's usage itself. A
call the API refuses still writes its result document, and exits 1; the
document says what failed, so it is returned all the same, and only a call
that writes none raises.
`ToollessClaudeCli` is the same port with every tool off, for a step that
must judge its prompt alone, and `WorkingClaudeCli` the same port for the
implement run, which edits files and runs the commands its method names.
"""

import os
import shutil
import subprocess
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

CLAUDE = "claude"
# Set on every run this port starts; the Session tally's hook skips a session that carries it.
HEADLESS = "HARNESS_HEADLESS"
# An implement run may take long; a call past this is a timeout, retried on the same model.
TIMEOUT_SECONDS = 3600


class HeadlessError(Exception):
    """A headless call gave no result document the runner can read; the message names it."""


class TimedOutError(HeadlessError):
    """A headless call ran past its timeout: a transient failure, retried on the same model."""


class Headless(Protocol):
    """A model call, headless: the model and the prompt, and the call's JSON result document."""

    def ask(self, model: str, prompt: str) -> bytes:
        """Ask `model` the prompt; return the result document the call wrote."""
        ...


type ClaudeRunner = Callable[[Sequence[str], bytes], bytes]


def run_claude(root: Path, arguments: Sequence[str], stdin: bytes) -> bytes:
    """Run `claude` at `root` with the arguments and stdin; return its stdout, or raise naming it.

    A non-zero exit with a result document on stdout is returned: the document
    names the failure.
    """
    claude = shutil.which(CLAUDE)
    if claude is None:
        msg = f"{CLAUDE} is not on PATH"
        raise HeadlessError(msg)
    command = f"{CLAUDE} {' '.join(arguments)}"
    try:
        completed = subprocess.run(  # noqa: S603 - claude, arguments built here
            [claude, *arguments],
            cwd=root,
            env={**os.environ, HEADLESS: "1"},
            input=stdin,
            capture_output=True,
            check=False,
            timeout=TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as expired:
        msg = f"{command} ran past {TIMEOUT_SECONDS} seconds"
        raise TimedOutError(msg) from expired
    if not completed.stdout.strip():
        output = completed.stderr.decode("utf-8", errors="replace")
        msg = f"{command} exited {completed.returncode} with no result:\n{output}"
        raise HeadlessError(msg)
    return completed.stdout


class ClaudeCli:
    """The port on the runtime at `root`, through `claude -p`.

    `run` runs one `claude` command; a test passes its own to read the commands sent.
    """

    def __init__(self, root: Path, run: ClaudeRunner | None = None) -> None:
        """Hold the target's root and how a `claude` command is run there."""
        self.root = root
        self.run = run or self._in_root

    def _in_root(self, arguments: Sequence[str], stdin: bytes) -> bytes:
        return run_claude(self.root, arguments, stdin)

    def ask(self, model: str, prompt: str) -> bytes:
        """Ask `model` the prompt, on stdin, and return the call's JSON result document."""
        arguments = ["-p", "--model", model, "--output-format", "json", *self.options()]
        return self.run(arguments, prompt.encode("utf-8"))

    def options(self) -> tuple[str, ...]:
        """Return the options a call adds after its output format; none here."""
        return ()


class ToollessClaudeCli(ClaudeCli):
    """The port for a step that may read nothing but its prompt, a reviewer or a Verifier.

    Each call runs with `--tools ""`, every built-in tool off, and with
    `--strict-mcp-config` and no MCP config given, so no MCP server the
    target configures is loaded: the model has no tool to open a file or run
    a command with (ADR-0030), and judges what the prompt holds.
    """

    def options(self) -> tuple[str, ...]:
        """Return the options that turn every built-in tool off and load no MCP server."""
        return ("--tools", "", "--strict-mcp-config")


# The commands the implement run's method runs besides its stack's test runner: git, and the
# Payload's programs through uv. Everything else is refused, since nobody is there to be asked.
WORKING_COMMANDS = ("Bash(git:*)", "Bash(uv run:*)")


class WorkingClaudeCli(ClaudeCli):
    """The port for the implement run, which nobody watches: edits accepted, its commands allowed.

    Each call runs with `--permission-mode acceptEdits`, so a file edit is not
    asked about, and `--allowedTools` naming `WORKING_COMMANDS` and the rule
    allowing the target's test runner, so no other shell command runs; the
    Gates, not the permissions, hold which files it may change.
    """

    def __init__(self, root: Path, test_runner: str, run: ClaudeRunner | None = None) -> None:
        """Hold the target's root, the rule allowing its test runner, and how `claude` is run."""
        super().__init__(root, run)
        self.test_runner = test_runner

    def options(self) -> tuple[str, ...]:
        """Return the options that accept edits and allow the method's commands."""
        allowed = (*WORKING_COMMANDS, self.test_runner)
        return ("--permission-mode", "acceptEdits", "--allowedTools", *allowed)
