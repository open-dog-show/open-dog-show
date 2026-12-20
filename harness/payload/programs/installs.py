"""The installs a home's Gates need (ADR-0086): the Payload's pinned tools, then the target's own.

`python -m payload.programs.installs <home>` installs the Stack profile's
pinned tools into the Payload's project, unless the same pins are installed
there already, then runs the command the home's `harness.yml` names under
`install`, at the home, through the shell, so the target's code resolves its
own dependencies when the pinned tools check it. The target's package manager
is the target's: this program never reads its manifest or its lockfile. It
prints what each install printed and exits 0 when both pass, 1 when one
fails, the target's command not run after a failed tools install, and 2,
before anything installs, on a home whose config names no install command.
"""

import argparse
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs.target_config import CONFIG_FILE, Stack, load_target_config
from payload.programs.typescript import profile
from payload.programs.typescript.profile import ToolRun

if TYPE_CHECKING:
    from collections.abc import Callable

INSTALLED = 0
FAILED = 1
REFUSED = 2


class NoInstallCommandError(Exception):
    """The home's config names no command that installs the target's dependencies."""


def install_all(home: Path, tools: Callable[[], ToolRun] | None = None) -> ToolRun:
    """Install the pinned tools, then run the home's install command there; see the module.

    `tools` installs the pinned tools, the stack's install unless a test gives another.

    Raises:
        NoInstallCommandError: the home's `harness.yml` names no install command.
    """
    config = load_target_config(home)
    if config.install is None:
        msg = f"{CONFIG_FILE} names no `install` command for the target's own dependencies"
        raise NoInstallCommandError(msg)
    installed = (tools or _stack_tools(config.stack))()
    if not installed.passed:
        return installed
    own = run_command(config.install, home)
    return ToolRun(own.passed, installed.output + own.output)


def _stack_tools(stack: Stack) -> Callable[[], ToolRun]:
    """Return what installs the pinned tools of the Stack profile the stack key picks."""
    match stack:
        case Stack.TYPESCRIPT:
            return profile.install


def run_command(command: str, cwd: Path) -> ToolRun:
    """Run the target's own command through the shell at `cwd`; whether it passed, what it said."""
    completed = subprocess.run(  # noqa: S602 - the target's own command, from its own config
        command,
        shell=True,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return ToolRun(completed.returncode == 0, completed.stdout + completed.stderr)


def main(argv: list[str]) -> int:
    """Run both installs at the home `argv` names; see the module."""
    parser = argparse.ArgumentParser(prog="installs", description=__doc__.splitlines()[0])
    parser.add_argument("home", type=Path)
    home: Path = parser.parse_args(argv).home
    try:
        installed = install_all(home)
    except NoInstallCommandError as refused:
        print(f"installs: refused; {refused}", file=sys.stderr)  # noqa: T201 - the refusal
        return REFUSED
    print(installed.output, end="")  # noqa: T201 - what the installs printed
    return INSTALLED if installed.passed else FAILED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
