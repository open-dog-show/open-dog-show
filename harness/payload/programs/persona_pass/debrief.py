"""A persona's debrief (ADR-0037, ADR-0041): at most eight ranked Hot spot proposals, each based.

A persona never places a sticky: it answers with its mission, its ranked
proposals and what it could not judge, one JSON object checked by the
schema. Each proposal holds a Hot spot's own fields but those the facilitator
sets, so a kept one maps onto the Hot spot one to one: `raised_by` is
`persona:<role>`, and the rank is for triage and not stored. Ranks run from
1 with none repeated, a name is given once, and only the walking persona
returns a Walk, which it must. A proposal of kind `branch` is no proposal: a
branch is parked for step 6, and the pass runs on a board with none parked.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from payload.programs.headless.answer import AnswerInvalidError, json_answer
from payload.programs.persona_pass.briefs import SCHEMA
from payload.programs.schemas import Definition

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.persona_pass.briefs import Persona

# The schema's own cap on a debrief's proposals, which the prompt states (ADR-0037).
CAP = 8


@dataclass(frozen=True)
class Proposal:
    """One ranked proposal: its rank, then the Hot spot's fields it fills, in the format's order."""

    rank: int
    name: str
    question: str
    kind: str
    about: tuple[str, ...]
    raised_by: str
    basis: str
    basis_detail: str
    why: str
    answer_by: str
    boundary: bool


@dataclass(frozen=True)
class Debrief:
    """One persona's debrief: its role, mission, proposals in rank order, obstacles, and Walk."""

    role: str
    mission: str
    proposals: tuple[Proposal, ...]
    obstacles: str
    walk: tuple[str, ...] = ()


def raised_by(persona: Persona) -> str:
    """Return the `raised_by` a Hot spot kept from `persona`'s debrief carries."""
    return f"persona:{persona.role}"


def read_debrief(text: str, persona: Persona) -> Debrief:
    """Return `persona`'s debrief from its answer `text`.

    Raises:
        AnswerInvalidError: no debrief of the schema, ranks off 1 to n, a name
            given twice, or a Walk missing or unasked; the message names the persona.
    """
    source = f"the {persona.role} persona's debrief"
    found = json_answer(text, Definition(SCHEMA, "debrief"), source)
    proposals = tuple(
        sorted((_proposal(p, persona) for p in found["proposals"]), key=lambda p: p.rank)
    )
    walk = tuple(found.get("walk", ()))
    why = [*_misranked(proposals), *_renamed(proposals), *_walk_misfit(walk, persona)]
    if why:
        msg = f"{source}: {'; '.join(why)}"
        raise AnswerInvalidError(msg)
    return Debrief(persona.role, found["mission"], proposals, found["obstacles"], walk)


def _proposal(found: dict[str, Any], persona: Persona) -> Proposal:
    return Proposal(
        rank=found["rank"],
        name=found["name"],
        question=found["question"],
        kind=found["kind"],
        about=tuple(found["about"]),
        raised_by=raised_by(persona),
        basis=found["basis"],
        basis_detail=found["basis_detail"],
        why=found["why"],
        answer_by=found["answer_by"],
        boundary=found["boundary"],
    )


def _misranked(proposals: Sequence[Proposal]) -> list[str]:
    ranks = [proposal.rank for proposal in proposals]
    expected = list(range(1, len(proposals) + 1))
    return [] if ranks == expected else [f"ranks run {ranks}, not 1 to {len(proposals)}"]


def _renamed(proposals: Sequence[Proposal]) -> list[str]:
    names = [proposal.name for proposal in proposals]
    return [
        f"the name {name} is given twice" for name in sorted(set(names)) if names.count(name) > 1
    ]


def _walk_misfit(walk: tuple[str, ...], persona: Persona) -> list[str]:
    if persona.walk and not walk:
        return ["the persona walks the feature as its user and returned no Walk"]
    if walk and not persona.walk:
        return ["the persona returned a Walk it was not asked for"]
    return []
