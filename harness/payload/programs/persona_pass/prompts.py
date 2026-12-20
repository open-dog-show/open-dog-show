"""Each persona's prompt (ADR-0037, ADR-0041): the shared charter, its brief, the given material.

Every persona reads the same material the facilitator had and nothing else:
the board's text rendering, the Feature ticket and this context's glossary,
`CONTEXT.md`; in a Big Picture storm (ADR-0052), the walked timeline and the
storm's ticket. The invariants are on the board. The prompt holds it all, since
the persona runs with no tools and never reads the code. The charter is the
prototype's shared brief in Bach's form: a mission, the areas to look at,
the rules that keep a persona from placing a sticky, the cap, and the
debrief's fixed shape, with the Walk asked of the walking persona alone.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from payload.programs.persona_pass.debrief import CAP

if TYPE_CHECKING:
    from payload.programs.persona_pass.briefs import Persona

TEMPLATES = Path(__file__).parent / "prompts"
PROMPT = "persona.md.j2"
NO_GLOSSARY = "This context has no CONTEXT.md yet.\n"


@dataclass(frozen=True)
class GivenMaterial:
    """What every persona reads: the board's text rendering, the storm's ticket and the glossary.

    `big_picture` marks a Big Picture storm's walked timeline and its storm
    ticket, in place of a Design storm's board and its Feature ticket.
    """

    board: str
    feature_ticket: str
    glossary: str = NO_GLOSSARY
    big_picture: bool = False


def persona_prompt(persona: Persona, given: GivenMaterial) -> str:
    """Return the prompt that runs `persona`'s session over the given material."""
    templates = Environment(
        loader=FileSystemLoader(TEMPLATES),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
        trim_blocks=True,
        lstrip_blocks=True,
        autoescape=False,  # noqa: S701 - renders a Markdown prompt, not HTML, so nothing is escaped
    )
    return templates.get_template(PROMPT).render(
        persona=persona,
        cap=CAP,
        board=_ended(given.board),
        feature_ticket=_ended(given.feature_ticket),
        glossary=_ended(given.glossary),
        big_picture=given.big_picture,
    )


def _ended(text: str) -> str:
    """Return `text` ending in one newline, so its closing tag sits on a line of its own."""
    return text.rstrip("\n") + "\n"
