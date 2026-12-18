"""The launcher (ADR-0047): a conversation skill opened on its Model assignment.

A skill's `model:` frontmatter holds for one turn only, so a conversation,
such as a Design storm, is opened from the terminal by this program:
`claude --model <model> "/<skill> <argument>"` at the target's root, the model
being the key's effective assignment. The session gets its key and the model
it was started on in its environment, `HARNESS_ASSIGNMENT` and
`HARNESS_ASSIGNED_MODEL`, which its hooks inherit, so the Session record
carries both beside the models that answered (`payload/programs/session/`).
A substituted model is not refused: Claude Code warns the human at startup,
and the Session record marks the session off its assignment. Each other conversation
joins `SKILLS` with the skill the Payload ships for it.

Run as `python -m payload.programs.launcher <target-root> <key> [<argument>...]`.
It exits with the session's own exit code, or 2, opening nothing, when the
key is no conversation the Payload ships a skill for, its assignment is one
no model runs, or `claude` is not on PATH.
"""

import argparse
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.model_assignment import CONVERSATIONS, AssignmentError, assigned_model

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

CLAUDE = "claude"
ASSIGNMENT, ASSIGNED_MODEL = "HARNESS_ASSIGNMENT", "HARNESS_ASSIGNED_MODEL"
REFUSED = 2
# The skill each conversation's key opens, for the conversations whose skill ships.
SKILLS: Mapping[str, str] = MappingProxyType(
    {
        "big-picture-storm": "big-picture-storm",
        "design-storm": "design-storm",
        "domain-modeling": "domain-modeling",
        "hot-spot-session": "hot-spot",
        "journeys-draft": "journeys",
    }
)

type Interactive = Callable[[Sequence[str], Path, Mapping[str, str]], int]


class LaunchError(Exception):
    """The launcher opens no session for the key; the message says why."""


@dataclass(frozen=True)
class Launch:
    """A session to open: its command line, and what its environment gains."""

    argv: tuple[str, ...]
    env: Mapping[str, str]


def skill_of(key: str) -> str:
    """Return the skill the conversation `key` opens, or raise naming why it opens none."""
    if key not in CONVERSATIONS:
        msg = f"`{key}` is no conversation, so the launcher opens no skill for it"
        raise LaunchError(msg)
    if key not in SKILLS:
        msg = f"the Payload ships no skill for `{key}` yet"
        raise LaunchError(msg)
    return SKILLS[key]


def launch(key: str, model: str, arguments: Sequence[str]) -> Launch:
    """Return the session that opens `key`'s skill on `model`, with its arguments."""
    prompt = " ".join((f"/{skill_of(key)}", *arguments))
    return Launch((CLAUDE, "--model", model, prompt), {ASSIGNMENT: key, ASSIGNED_MODEL: model})


def run_interactive(argv: Sequence[str], root: Path, env: Mapping[str, str]) -> int:
    """Run `argv` at `root` on this terminal, its environment gaining `env`; return its exit code.

    Raises:
        LaunchError: the program `argv` names is not on PATH.
    """
    program = shutil.which(argv[0])
    if program is None:
        msg = f"{argv[0]} is not on PATH"
        raise LaunchError(msg)
    completed = subprocess.run(  # noqa: S603 - claude, arguments built here
        [program, *argv[1:]], cwd=root, env={**os.environ, **env}, check=False
    )
    return completed.returncode


def main(argv: Sequence[str] | None = None, interactive: Interactive = run_interactive) -> int:
    """Open the key's conversation on its Model assignment; return the session's exit code."""
    parser = argparse.ArgumentParser(prog="launcher", description=__doc__)
    parser.add_argument("root", type=Path, help="the target's root, where harness.yml is")
    parser.add_argument("key", help="the conversation's Model assignment key, such as design-storm")
    parser.add_argument("skill_arguments", nargs="*", help="what the skill is opened on")
    arguments = parser.parse_args(argv)
    try:
        model = assigned_model(arguments.root, arguments.key)
        session = launch(arguments.key, model, arguments.skill_arguments)
        return interactive(session.argv, arguments.root, session.env)
    except (AssignmentError, LaunchError) as refused:
        print(f"launcher: {refused}", file=sys.stderr)  # noqa: T201 - why nothing opened
        return REFUSED


if __name__ == "__main__":
    sys.exit(main())
