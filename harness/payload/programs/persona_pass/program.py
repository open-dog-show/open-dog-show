"""The persona challenge pass program (ADR-0037, ADR-0041, ADR-0047): step 8 of a Design storm.

Run as `python -m payload.programs.persona_pass.program <context-home> <briefs> <debriefs>`,
through the design-storm skill's script, once the human has confirmed the
persona briefs. It reads the given material: the board's text rendering, as
the model check's `--render` prints it, the Feature ticket the briefs name,
through the tracker, and the context's `CONTEXT.md` at its home. Then it runs
every persona in one wave, each headless with no tools on the `persona-pass`
Model assignment, and writes each debrief, and each persona that failed, to
the debriefs file for the facilitator's triage. The walking persona's Walk is
posted on the Journeys ticket, when the briefs name one, as draft input; it
is written neither to the model nor to `journeys/`. Nothing is written to
the model: a kept proposal becomes a Hot spot through the storm's own batch.

With `--board <board-file>` it is step 3 of a Big Picture storm (ADR-0052),
run unmeasured: every persona reads the walked timeline in place of the
Context model's rendering, the briefs' `feature` being the storm's ticket,
and the target's root is the home whose `CONTEXT.md` they read.

It exits 0 when every persona debriefed, 1 when a persona's model was
unavailable, which it prints as `model unavailable` naming the key, and 2
when a persona failed or the program refused its inputs. The debriefs that
came back are written in every case, so no answered persona is lost.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs.big_picture_board import load_board, timeline_text
from payload.programs.files import ModelFileError, write_text
from payload.programs.github import GhCli, GitHubError
from payload.programs.headless.claude import ToollessClaudeCli
from payload.programs.model_assignment import PERSONA_KEY, AssignmentError, assigned_model
from payload.programs.model_check import NotRenderedError, board_rendering
from payload.programs.persona_pass.briefs import read_briefs
from payload.programs.persona_pass.debriefs_file import debriefs_text
from payload.programs.persona_pass.prompts import NO_GLOSSARY, GivenMaterial
from payload.programs.persona_pass.wave import Wave, run_wave, split
from payload.programs.schemas import ModelInvalidError
from payload.programs.touchpoints import program_mark

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.github import GitHub
    from payload.programs.headless.claude import Headless
    from payload.programs.persona_pass.briefs import Briefs
    from payload.programs.persona_pass.debrief import Debrief
    from payload.programs.persona_pass.wave import Unanswered

WALK_PROGRAM = "persona-walk"
DEBRIEFED, HALTED, FAILED = 0, 1, 2
GLOSSARY = "CONTEXT.md"
REFUSED = (
    AssignmentError,
    ModelFileError,
    ModelInvalidError,
    NotRenderedError,
    GitHubError,
    OSError,
)


@dataclass(frozen=True)
class Pass:
    """One pass: the home, the briefs file, the debriefs file it writes, and any board file.

    `board` is a Big Picture storm's board, None for a Design storm's Context model.
    """

    home: Path
    briefs: Path
    debriefs: Path
    board: Path | None = None


def given_material(run: Pass, briefs: Briefs, github: GitHub) -> GivenMaterial:
    """Return what every persona reads: the board, the storm's ticket, and `CONTEXT.md` if any."""
    ticket = github.read_issue(briefs.feature)
    glossary = run.home / GLOSSARY
    board = board_rendering(run.home) if run.board is None else timeline_text(load_board(run.board))
    return GivenMaterial(
        board,
        f"# {ticket.title}\n\n{ticket.body}",
        glossary.read_text(encoding="utf-8") if glossary.is_file() else NO_GLOSSARY,
        big_picture=run.board is not None,
    )


def walk_comment(debrief: Debrief, feature: int) -> str:
    """Return the Journeys ticket's comment: the walking persona's Walk, as draft input.

    It opens with the program's mark, so no Touchpoint counts it as the human's comment.
    """
    steps = "\n".join(f"{number}. {step}" for number, step in enumerate(debrief.walk, start=1))
    return (
        f"{program_mark(WALK_PROGRAM)}\n"
        f"**Walk** of the feature as its user, by the {debrief.role} persona of the persona "
        f"challenge pass on #{feature}. It is draft input for this ticket's journeys, and is "
        f"written neither to the Context model nor to `journeys/`.\n\n{steps}\n"
    )


def run_pass(run: Pass, github: GitHub, headless: Headless) -> int:
    """Run every persona of the briefs and write their debriefs; return as `main` does."""
    briefs = read_briefs(run.briefs)
    model = assigned_model(run.home, PERSONA_KEY)
    wave = Wave(model, given_material(run, briefs, github), briefs.personas)
    debriefs, unanswered = split(run_wave(headless, wave))
    write_text(run.debriefs, debriefs_text(briefs.feature, debriefs, unanswered))
    _post_walk(briefs, debriefs, github)
    _report(debriefs, unanswered)
    _say(f"debriefs written to {run.debriefs}")
    if any(persona.halted for persona in unanswered):
        return HALTED
    return FAILED if unanswered else DEBRIEFED


def _post_walk(briefs: Briefs, debriefs: Sequence[Debrief], github: GitHub) -> None:
    """Post the walking persona's Walk on the Journeys ticket, when both exist."""
    walker = next((debrief for debrief in debriefs if debrief.walk), None)
    if walker and briefs.journeys_ticket:
        github.comment(briefs.journeys_ticket, walk_comment(walker, briefs.feature))


def _report(debriefs: Sequence[Debrief], unanswered: Sequence[Unanswered]) -> None:
    """Print each persona's proposal count, and why each other persona gave no debrief."""
    for debrief in debriefs:
        _say(f"{debrief.role}: {len(debrief.proposals)} proposals")
    for persona in unanswered:
        if persona.halted:
            _warn(
                f"model unavailable: `{PERSONA_KEY}` for the {persona.role} persona: {persona.why}"
            )
        else:
            _warn(f"persona pass: the {persona.role} persona failed: {persona.why}")


def main(
    argv: Sequence[str] | None = None,
    github: GitHub | None = None,
    headless: Headless | None = None,
) -> int:
    """Run the persona pass `argv` names; 0 every persona debriefed, 1 halted, 2 failed."""
    parser = argparse.ArgumentParser(prog="persona_pass", description=__doc__)
    parser.add_argument("home", type=Path, help="the context's home, holding context-model/")
    parser.add_argument("briefs", type=Path, help="the persona briefs the human confirmed")
    parser.add_argument("debriefs", type=Path, help="the file the debriefs are written to")
    parser.add_argument("--board", type=Path, help="a Big Picture storm's board file, if any")
    arguments = parser.parse_args(argv)
    run = Pass(arguments.home, arguments.briefs, arguments.debriefs, arguments.board)
    try:
        return run_pass(run, github or GhCli(run.home), headless or ToollessClaudeCli(run.home))
    except REFUSED as refused:
        _warn(f"persona pass: {refused}")
        return FAILED


def _say(line: str) -> None:
    print(line)  # noqa: T201 - the pass's report


def _warn(line: str) -> None:
    print(line, file=sys.stderr)  # noqa: T201 - why a persona or the pass failed


if __name__ == "__main__":
    sys.exit(main())
