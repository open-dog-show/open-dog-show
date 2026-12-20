"""The persona wave (ADR-0041, ADR-0047): every persona asked at once, each headless on one model.

Each persona is one headless call on the persona pass's Model assignment,
with no tools, and all of them run in one parallel wave, so no persona sees
another's debrief and the pass takes about as long as its slowest persona.
Each comes back as a debrief or unanswered, with why: failed, or halted
when its model refused or another one answered. The outcomes keep the briefs' order
whichever persona finished first.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.headless.answer import AnswerInvalidError
from payload.programs.headless.claude import HeadlessError
from payload.programs.headless.step import ModelUnavailableError, StepFailedError, ask
from payload.programs.persona_pass.debrief import Debrief, read_debrief
from payload.programs.persona_pass.prompts import persona_prompt

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.headless.claude import Headless
    from payload.programs.persona_pass.briefs import Persona
    from payload.programs.persona_pass.prompts import GivenMaterial


@dataclass(frozen=True)
class Unanswered:
    """A persona that gave no debrief, and why; `halted` when its model was unavailable."""

    role: str
    why: str
    halted: bool = False


type Outcome = Debrief | Unanswered


@dataclass(frozen=True)
class Wave:
    """What a wave asks: the persona pass's model, the given material, and the personas.

    The briefs' schema holds at least one persona, so a wave never asks none.
    """

    model: str
    given: GivenMaterial
    personas: tuple[Persona, ...]


def run_wave(headless: Headless, wave: Wave) -> tuple[Outcome, ...]:
    """Ask every persona of `wave` at once through `headless`; return outcomes in brief order."""
    with ThreadPoolExecutor(max_workers=len(wave.personas)) as pool:
        return tuple(pool.map(lambda persona: _outcome(headless, wave, persona), wave.personas))


def _outcome(headless: Headless, wave: Wave, persona: Persona) -> Outcome:
    try:
        answer = ask(headless, wave.model, persona_prompt(persona, wave.given))
        return read_debrief(answer.text, persona)
    except ModelUnavailableError as halted:
        return Unanswered(persona.role, str(halted), halted=True)
    except (AnswerInvalidError, StepFailedError, HeadlessError) as failed:
        return Unanswered(persona.role, str(failed))


def split(outcomes: Sequence[Outcome]) -> tuple[list[Debrief], list[Unanswered]]:
    """Return the outcomes sorted into debriefs and unanswered personas, each in brief order."""
    debriefs = [outcome for outcome in outcomes if isinstance(outcome, Debrief)]
    unanswered = [outcome for outcome in outcomes if isinstance(outcome, Unanswered)]
    return debriefs, unanswered
