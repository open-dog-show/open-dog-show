"""HAR-GATE-SKILLSHAPE, the skill-shape Gate (ADR-0031, ADR-0045): no third shape of skill.

A product-facing skill, every skill the Payload ships, is a thin invoker that
runs one program by its exact command, or a conversation that calls scripts
for its candidates. A script tells them apart by the command: a skill whose
`SKILL.md` runs a Payload program as `python -m payload.programs.<module>` is
an invoker, and one that runs none is a conversation, whatever else it holds.
An invoker holds its command in a fenced block and says `Do not alter it`, the
guard its exact command needs. An invoker that runs a second program, holds a
command or fenced block besides its one command, or carries scripts of its own
is doing both, the third shape, and is split. A program run any other way, or
a command in a file beside `SKILL.md`, is not seen, and what a conversation
says is judgement: neither is checked here.
"""

import re
from typing import TYPE_CHECKING

from payload.programs.gates.hit import Rule

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from payload.programs.gates.hit import Hit
    from payload.programs.skills import Skill

ROW = "HAR-GATE-SKILLSHAPE"
TWO_PROGRAMS = Rule(ROW, "two-programs", ROW)
MORE_THAN_THE_COMMAND = Rule(ROW, "more-than-the-command", ROW)
WITH_SCRIPTS = Rule(ROW, "invoker-with-scripts", ROW)
UNGUARDED = Rule(ROW, "unguarded-command", ROW)
RULES = (TWO_PROGRAMS, MORE_THAN_THE_COMMAND, WITH_SCRIPTS, UNGUARDED)
GUARD = "Do not alter it"

PROGRAM = re.compile(r"\bpython[\w.]*\s+-m\s*(payload\.programs(?:\.\w+)+)")
# A CommonMark fenced block: backticks or tildes, three or more, indented or not,
# closed by the same fence on a line of its own.
FENCED = re.compile(r"^[ \t]*(`{3,}|~{3,})[^\n]*\n(.*?)^[ \t]*\1[ \t]*$", re.MULTILINE | re.DOTALL)


def programs_run(body: str) -> tuple[str, ...]:
    """Return the modules of every Payload program `body` runs by command, sorted, each once."""
    return tuple(sorted(set(PROGRAM.findall(body))))


def commands(block: str) -> int:
    r"""Return the commands a fenced block holds: non-blank lines, a line ending `\` joined on."""
    return sum(1 for line in block.replace("\\\n", " ").split("\n") if line.strip())


def extras(body: str) -> int:
    """Return what an invoker holds besides its one command: other commands and fenced blocks."""
    blocks = [match.group(2) for match in FENCED.finditer(body)]
    held = [block for block in blocks if PROGRAM.search(block)]
    if not held:
        return len(blocks)
    return len(blocks) - 1 + commands(held[0]) - 1


def unguarded(body: str) -> list[str]:
    """Return what an invoker's `body` lacks of its command's guard, as a hit names it."""
    fenced = any(PROGRAM.search(match.group(2)) for match in FENCED.finditer(body))
    lacks = [] if fenced else ["holds its command in no fenced block"]
    return lacks if GUARD in body else [*lacks, f"does not say `{GUARD}`"]


def _hits(skill: Skill) -> Iterator[Hit]:
    run = programs_run(skill.body)
    if not run:
        return
    if len(run) > 1:
        reason = f"runs {len(run)} programs, {' and '.join(run)}; a thin invoker runs one"
        yield TWO_PROGRAMS.hit(skill.path, reason)
    held = extras(skill.body)
    if held:
        reason = f"runs a program and holds {held} besides its one command: commands or blocks"
        yield MORE_THAN_THE_COMMAND.hit(skill.path, reason)
    if skill.has_scripts:
        yield WITH_SCRIPTS.hit(skill.path, "runs a program and carries scripts of its own")
    lacks = unguarded(skill.body)
    if lacks:
        yield UNGUARDED.hit(skill.path, f"runs a program but {' and '.join(lacks)}")


def check(skills: Sequence[Skill]) -> list[Hit]:
    """Return a hit per skill and broken rule; a thin invoker or a conversation has none."""
    return [hit for skill in skills for hit in _hits(skill)]
