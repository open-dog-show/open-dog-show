"""The Feature cut's model step (ADR-0038, ADR-0047): the filler fills every Hole at once.

The filler, on `feature-cut.filler`'s Model assignment, answers each Hole
headless with one option and one reason, a supplier Hole with a list of
them, or with `null` when no option fits, which the human then chooses. The
prompt holds the closed map's What list, Decisions so far and Out of scope,
the mechanical features, the context map and the Holes, and nothing else:
the step runs with no tools. Its verifier is `human`: the approval of the
list. An answer that misses a Hole, answers one twice, or names an option
the Hole lacks is invalid, since the human could not approve it.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from payload.programs.feature_cut.holes import Fill, FilledHole, misfit
from payload.programs.headless.answer import AnswerInvalidError, json_answer
from payload.programs.headless.step import ask
from payload.programs.schemas import Definition

if TYPE_CHECKING:
    from payload.programs.feature_cut.closed_map import Planned
    from payload.programs.feature_cut.holes import Feature, Hole
    from payload.programs.fit_check.context_map import ContextMap
    from payload.programs.headless.claude import Headless

SCHEMA = "feature-cut.schema.json"
TEMPLATES = Path(__file__).parent / "prompts"
PROMPT = "holes.md.j2"
SOURCE = "the Feature cut's Hole fills"


@dataclass(frozen=True)
class FillRequest:
    """What the filler is asked over: the map or thread, its features, context map and Holes."""

    closed: Planned
    features: tuple[Feature, ...]
    context_map: ContextMap
    holes: tuple[Hole, ...]


def holes_prompt(request: FillRequest) -> str:
    """Return the prompt that asks for one fill per Hole."""
    templates = Environment(
        loader=FileSystemLoader(TEMPLATES),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
        trim_blocks=True,
        lstrip_blocks=True,
        autoescape=False,  # noqa: S701 - renders a Markdown prompt, not HTML, so nothing is escaped
    )
    templates.filters["json"] = _json
    return templates.get_template(PROMPT).render(
        lines=request.closed.lines,
        decisions=request.closed.decisions,
        out_of_scope=request.closed.brief.out_of_scope,
        features=request.features,
        context_map=request.context_map.text,
        holes=request.holes,
    )


def _json(value: object) -> str:
    """Return the value as the JSON the answer must copy, its characters unescaped."""
    return json.dumps(value, ensure_ascii=False)


def fill(headless: Headless, model: str, request: FillRequest) -> tuple[FilledHole, ...]:
    """Ask `model` for the Holes' fills through `headless`, and return each Hole filled.

    Raises:
        ModelUnavailableError: another model answered, or none did.
        AnswerInvalidError: the answer is no fill per Hole the human could approve.
    """
    return read_fills(ask(headless, model, holes_prompt(request)).text, request.holes)


def read_fills(text: str, holes: tuple[Hole, ...]) -> tuple[FilledHole, ...]:
    """Return each Hole with the fill the answer gives it, in Hole order, each checked."""
    fills = json_answer(text, Definition(SCHEMA, "answer"), SOURCE)["fills"]
    numbers = [entry["hole"] for entry in fills]
    if sorted(numbers) != list(range(1, len(holes) + 1)):
        msg = f"{SOURCE}: answer Holes 1 to {len(holes)} once each, not {sorted(numbers)}"
        raise AnswerInvalidError(msg)
    by_number = {entry["hole"]: entry for entry in fills}
    return tuple(
        FilledHole(hole, _fill(hole, by_number[number]))
        for number, hole in enumerate(holes, start=1)
    )


def _fill(hole: Hole, entry: dict[str, Any]) -> Fill:
    answered = entry["choice"]
    if answered is None:
        return Fill(None, entry["reason"])
    choice = tuple(answered) if isinstance(answered, list) else (answered,)
    if isinstance(answered, list) != hole.kind.many:
        msg = f"{SOURCE}: {hole.kind} on {hole.subject} answered with the wrong shape"
        raise AnswerInvalidError(msg)
    why = misfit(hole, choice)
    if why:
        msg = f"{SOURCE}: {why}"
        raise AnswerInvalidError(msg)
    return Fill(choice, entry["reason"])
