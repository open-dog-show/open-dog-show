"""The human's rulings on the Fit check's items (ADR-0052, HAR-CHART-04), and what they open.

Each item is ruled fits, `/domain-modeling` or Big Picture, by the
set-of-contexts test. A `/domain-modeling` item is a decision ticket of its
own on the map, a grilling that asks the item's question. Every Big Picture
item goes to one Big Picture storm ticket, since one storm covers the flagged
scope: the capabilities the items name, the contexts they and those
capabilities are keyed to, and the events one step across each edge. With no
context map there is nothing to rule, and the storm covers the whole effort.
The rulings are one Decisions-so-far line per stage, grounded on the human's say-so,
and each ruled capability's Decisions name its rulings, as the forked
`/wayfinder` keeps its What list. Every text here is the target's: it names
no harness ADR.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from payload.programs.fit_check.items import ItemKind, joined

if TYPE_CHECKING:
    from payload.programs.fit_check.items import Item
    from payload.programs.fit_check.map_body import Capability, Stage

BIG_PICTURE_TITLE = "Big Picture storm over the Fit check's flagged scope"
WHOLE_EFFORT_TITLE = "Big Picture storm over the whole effort"
STORM_QUESTION = (
    "Run the `big-picture-storm` skill over the scope below. Its distillate goes to "
    "`CONTEXT-MAP.md` and `CONTEXT.md` through `/domain-modeling`, and the map's What list is "
    "re-keyed on the new context map. Keep a boundary broad when in doubt."
)
ACROSS_EDGES = "- The events one step across each edge from the neighbouring contexts."
GROUNDING = "Grounding: say-so"
# With no map, nothing is ruled: the storm follows from the rule that a target without one storms.
NO_MAP_GROUNDING = "Grounding: source"
CHANGES = {
    ItemKind.SPLIT: "split {}",
    ItemKind.MERGE: "merge {}",
    ItemKind.NEW: "gain the context {}",
    ItemKind.RETIRED: "retire {}",
}


class Ruling(StrEnum):
    """The human's ruling on one item, as the items file writes it."""

    FITS = "fits"
    DOMAIN_MODELING = "domain-modeling"
    BIG_PICTURE = "big-picture"


class TicketType(StrEnum):
    """The forked `/wayfinder` type a decision ticket is labelled with: it names what runs it."""

    GRILLING = "grilling"
    STORM = "storm"


@dataclass(frozen=True)
class Ticket:
    """A decision ticket to open on the map: its title, its body and its type."""

    title: str
    body: str
    kind: TicketType


@dataclass(frozen=True)
class Opened:
    """A decision ticket once opened: its number and its title."""

    number: int
    title: str

    @property
    def named(self) -> str:
        """Return the ticket by name, its number riding inside, as the map refers to it."""
        return f"{self.title} (#{self.number})"


@dataclass(frozen=True)
class Recorded:
    """One ruled item, and the ticket its ruling opened; None for one that fits."""

    item: Item
    ruling: Ruling
    ticket: Opened | None


def decision_line(recorded: tuple[Recorded, ...], stage: Stage) -> str:
    """Return the stage's one Decisions-so-far line that holds every ruling, in item order."""
    return f"- {stage.label}: {'; '.join(_ruled(each) for each in recorded)}. {GROUNDING}"


def no_map_line(storm: Opened, stage: Stage) -> str:
    """Return the stage's Decisions-so-far line for a target with no context map."""
    covers = f"no context map, so {storm.named} covers the whole effort"
    return f"- {stage.label}: {covers}. {NO_MAP_GROUNDING}"


def capability_rulings(recorded: tuple[Recorded, ...]) -> dict[str, str]:
    """Return, per capability an item names, its rulings as its Decisions sub-line names them.

    A ruling two items gave one capability is named once.
    """
    found: dict[str, dict[str, None]] = {}
    for each in recorded:
        for name in each.item.capabilities:
            found.setdefault(name, {})[_short(each)] = None
    return {name: f"Fit check: {', '.join(rulings)}" for name, rulings in found.items()}


def whole_effort_rulings(capabilities: tuple[Capability, ...], storm: Opened) -> dict[str, str]:
    """Return, per capability, the Decisions entry of a storm over the whole effort."""
    return {capability.name: f"Fit check: {_big_picture(storm)}" for capability in capabilities}


def domain_modeling_ticket(item: Item) -> Ticket:
    """Return the grilling ticket a `/domain-modeling` ruling opens, asking the item's question."""
    body = f"## Question\n\n{_question(item)}\n"
    return Ticket(f"Fit check: {item.label}", body, TicketType.GRILLING)


def big_picture_ticket(items: tuple[Item, ...], capabilities: tuple[Capability, ...]) -> Ticket:
    """Return the Big Picture storm ticket over the scope the items ruled Big Picture flag."""
    named = tuple(dict.fromkeys(name for item in items for name in item.capabilities))
    keyed = {capability.name: capability.contexts for capability in capabilities}
    contexts = dict.fromkeys(
        [
            *(c for item in items for c in item.contexts),
            *(c for n in named for c in keyed.get(n, ())),
        ]
    )
    ruled = "\n".join(
        f"- {item.label}{f': {item.reason}' if item.reason else ''}" for item in items
    )
    scope = f"- Capabilities: {', '.join(_bold(named))}\n- Contexts: {', '.join(contexts)}"
    body = (
        "## Question\n\nWhich bounded contexts hold the scope the Fit check flagged? "
        f"{STORM_QUESTION}\n\n## Scope\n\n{scope}\n{ACROSS_EDGES}\n\n"
        f"## Ruled Big Picture by the Fit check\n\n{ruled}\n"
    )
    return Ticket(BIG_PICTURE_TITLE, body, TicketType.STORM)


def whole_effort_ticket(capabilities: tuple[Capability, ...]) -> Ticket:
    """Return the Big Picture storm ticket over the whole effort, for a target with no map."""
    names = tuple(capability.name for capability in capabilities)
    body = (
        "## Question\n\nThe target has no `CONTEXT-MAP.md`: which bounded contexts hold this "
        f"effort? {STORM_QUESTION}\n\n## Scope\n\nThe whole effort, every capability on the "
        f"What list.\n\n- Capabilities: {', '.join(_bold(names))}\n"
    )
    return Ticket(WHOLE_EFFORT_TITLE, body, TicketType.STORM)


def cleared(item: Item, lines: tuple[str, ...]) -> bool:
    """Whether an earlier Fit check line ruled this very signal: a line keyed to several contexts.

    The label names the capability and the contexts it was keyed to, so a line
    re-keyed since, or ruled only on another signal, is not cleared. The Feature
    cut is to let a ruled spanning line through and refuse every other signal,
    so the check before the map closes skips only these.
    """
    if item.kind is not ItemKind.SEVERAL:
        return False
    ruled = re.compile(rf"(?:: |; ){re.escape(item.label)} (?:fits|goes to )")
    return any(ruled.search(line) for line in lines)


def _ruled(recorded: Recorded) -> str:
    label, ticket = recorded.item.label, recorded.ticket
    if recorded.ruling is Ruling.FITS or ticket is None:
        return f"{label} fits"
    if recorded.ruling is Ruling.DOMAIN_MODELING:
        return f"{label} goes to `/domain-modeling` in {ticket.named}"
    return f"{label} goes to a Big Picture storm in {ticket.named}"


def _short(recorded: Recorded) -> str:
    ticket = recorded.ticket
    if recorded.ruling is Ruling.FITS or ticket is None:
        return "fits"
    if recorded.ruling is Ruling.DOMAIN_MODELING:
        return f"`/domain-modeling` (#{ticket.number})"
    return _big_picture(ticket)


def _big_picture(storm: Opened) -> str:
    return f"Big Picture (#{storm.number})"


def _question(item: Item) -> str:
    capabilities, contexts = joined(_bold(item.capabilities)), joined(item.contexts)
    if item.kind is ItemKind.NO_CONTEXT:
        return f"Which context on `CONTEXT-MAP.md` holds {capabilities}?"
    if item.kind is ItemKind.SEVERAL:
        return f"Does {capabilities} span {contexts}, or belong to one of them?"
    if item.kind is ItemKind.NOT_ON_MAP:
        return f"{contexts} is not on `CONTEXT-MAP.md`: which context on it holds {capabilities}?"
    change = CHANGES[item.kind].format(contexts)
    return (
        f"Should the context map {change}? {item.reason} "
        f"The capabilities behind it: {capabilities}."
    )


def _bold(names: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(f"**{name}**" for name in names)
