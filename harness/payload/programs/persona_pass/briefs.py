"""The persona briefs (ADR-0041): one mission and its areas per role, confirmed by the human.

At step 8 the facilitator drafts one brief per role the human picked, and the
human confirms them in one batch; the facilitator writes them to a briefs
file. It names the storm's Feature ticket, the Journeys ticket where the
walk is posted when there is one, and each persona: its role, its mission,
the areas to look at, and `walk` for the feature's primary user, whose
mission is to walk the feature as its user. Roles are the personas' only
identity, so two personas never share one, and only one persona walks.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from payload.programs.files import read_yaml
from payload.programs.schemas import Definition, ModelInvalidError, validate

if TYPE_CHECKING:
    from pathlib import Path

SCHEMA = "persona-pass.schema.json"


@dataclass(frozen=True)
class Persona:
    """One persona's brief: its role, its mission, the areas it looks at, and whether it walks."""

    role: str
    mission: str
    areas: tuple[str, ...]
    walk: bool = False


@dataclass(frozen=True)
class Briefs:
    """The confirmed briefs: the Feature ticket, the Journeys ticket if any, and each persona."""

    feature: int
    personas: tuple[Persona, ...]
    journeys_ticket: int | None = None


def parse_briefs(document: object, source: str) -> Briefs:
    """Return the briefs `document` holds, once it fits its schema and names each role once.

    Raises:
        ModelInvalidError: the document misfits the schema, repeats a role, or
            has more than one persona walk; the message names `source`.
    """
    validate(document, Definition(SCHEMA, "briefs"), source)
    found = cast("dict[str, Any]", document)
    personas = tuple(
        Persona(p["role"], p["mission"], tuple(p["areas"]), p.get("walk", False))
        for p in found["personas"]
    )
    roles = [persona.role for persona in personas]
    repeated = sorted({role for role in roles if roles.count(role) > 1})
    if repeated:
        msg = f"{source}: a role names one persona, and {', '.join(repeated)} names more"
        raise ModelInvalidError(msg)
    if sum(persona.walk for persona in personas) > 1:
        msg = f"{source}: one persona walks the feature as its user, not several"
        raise ModelInvalidError(msg)
    return Briefs(found["feature"], personas, found.get("journeys_ticket"))


def read_briefs(path: Path) -> Briefs:
    """Read the briefs file at `path`."""
    return parse_briefs(read_yaml(path), path.name)
