"""How a human or an agent runs a Payload program: from its uv project, the lockfile's tools.

A program that hands someone the next command to run, such as the frontier
naming how its first offer is taken, or the implement prompt naming the Gate
runner, writes it here, so every such command runs the program as the hooks
and the workflows do: `uv run --locked --no-dev` from the Payload's project.
"""

from payload.programs.files import PAYLOAD

PROJECT = PAYLOAD.parent


def program_command(module: str, *arguments: str) -> str:
    """Return the command that runs `payload.programs.<module>` with the arguments as written."""
    head = f'uv run --locked --no-dev --directory "{PROJECT}" python -m payload.programs.{module}'
    return " ".join((head, *arguments))
