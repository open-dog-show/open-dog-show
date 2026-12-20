"""The features by the cut's two mechanical rules, and the Holes they leave (HAR-CUT-H1 to H4).

One feature per capability line, and a line keyed to several contexts split
into one feature per context, named `<capability> (<context>)`. The list
does not decide four things, each a Hole with enumerated options:

- **drop** (H2), on each line no decision of the map kept: `keep` or `drop`;
- **merge** (H1), on each feature whose context and impact an earlier
  feature shares: `none`, or the earlier feature it merges into; a line
  with no `- Impact:` serves no impact it could share;
- **supplier** (H3), on each feature whose context `CONTEXT-MAP.md`
  relates downstream of another: the upstream contexts' features that
  supply a domain service it consumes, a list, empty for none, a
  pick-order hint and never a blocking edge;
- **phase** (H4), on each feature, raised only when `CONTEXT-MAP.md`
  records pivotal events: the gap between them it falls in, named by the
  events that bracket it.

One `/grill-with-docs` thread raises only the supplier Hole, and the phase
Hole when its ticket joins an Effort ticket's order.

Each Hole is raised over the mechanical features, so no Hole's options hang
on another Hole's choice; `cut.py` settles how they combine. They come in
that order, each kind in list order, so the same map raises the same Holes.
"""

from dataclasses import dataclass
from enum import StrEnum
from itertools import pairwise
from typing import TYPE_CHECKING

from payload.programs.feature_cut.closed_map import kept

if TYPE_CHECKING:
    from payload.programs.feature_cut.closed_map import ClosedMap
    from payload.programs.fit_check.context_map import ContextMap
    from payload.programs.fit_check.map_body import CapabilityLine

KEEP, DROP, APART = "keep", "drop", "none"


class HoleKind(StrEnum):
    """What a Hole decides, as the proposal writes it: drop H2, merge H1, supplier H3, phase H4."""

    DROP = "drop"
    MERGE = "merge"
    SUPPLIER = "supplier"
    PHASE = "phase"

    @property
    def many(self) -> bool:
        """Whether its choice is a set of its options rather than exactly one."""
        return self is HoleKind.SUPPLIER


@dataclass(frozen=True)
class Feature:
    """One feature as the mechanical rules cut it: its name, its context and its line."""

    name: str
    context: str
    line: CapabilityLine


@dataclass(frozen=True)
class Hole:
    """One choice the list leaves open: its kind, the line or feature it is on, its options."""

    kind: HoleKind
    subject: str
    options: tuple[str, ...]


@dataclass(frozen=True)
class Fill:
    """One Hole's choice and its reason; `choice` is None while no option is chosen.

    An enumerated Hole's choice holds exactly one option, a supplier Hole's any
    number of them.
    """

    choice: tuple[str, ...] | None
    reason: str


@dataclass(frozen=True)
class FilledHole:
    """A Hole and its fill: the filler's, or the human's where they changed it."""

    hole: Hole
    fill: Fill


def misfit(hole: Hole, choice: tuple[str, ...]) -> str:
    """Return why the choice does not fit the Hole's options, or empty when it fits."""
    unknown = [option for option in choice if option not in hole.options]
    if unknown:
        return f"{hole.kind} on {hole.subject} has no option {', '.join(unknown)}"
    if len(set(choice)) != len(choice):
        return f"{hole.kind} on {hole.subject} names an option twice"
    if not hole.kind.many and len(choice) != 1:
        return f"{hole.kind} on {hole.subject} takes one option, not {len(choice)}"
    return ""


def cut_features(lines: tuple[CapabilityLine, ...]) -> tuple[Feature, ...]:
    """Return one feature per line, a line keyed to several contexts one per context."""
    return tuple(
        Feature(_name(line, context), context, line) for line in lines for context in line.contexts
    )


def phases(pivotal_events: tuple[str, ...]) -> tuple[str, ...]:
    """Return the phases the pivotal events mark, in timeline order; none with no event."""
    if not pivotal_events:
        return ()
    between = (f"between `{first}` and `{then}`" for first, then in pairwise(pivotal_events))
    return (f"before `{pivotal_events[0]}`", *between, f"after `{pivotal_events[-1]}`")


def raise_holes(
    closed: ClosedMap, features: tuple[Feature, ...], context_map: ContextMap
) -> tuple[Hole, ...]:
    """Return every Hole the features leave on the closed map, drops first, then each kind."""
    drops = tuple(
        Hole(HoleKind.DROP, line.name, (KEEP, DROP)) for line in closed.lines if not kept(line)
    )
    suppliers = _suppliers(features, context_map)
    return (*drops, *_merges(features), *suppliers, *_phases(features, context_map))


def raise_thread_holes(
    features: tuple[Feature, ...], context_map: ContextMap, *, ordered: bool
) -> tuple[Hole, ...]:
    """Return the Holes one thread's features leave: suppliers, then phases when `ordered`.

    The thread keeps its one line, and its features share no context, so it
    raises no drop and no merge. Its tickets join an order only under an
    Effort ticket, so only then is a phase raised, and only with pivotal events.
    """
    phased = _phases(features, context_map) if ordered else ()
    return (*_suppliers(features, context_map), *phased)


def _name(line: CapabilityLine, context: str) -> str:
    return line.name if len(line.contexts) == 1 else f"{line.name} ({context})"


def _merges(features: tuple[Feature, ...]) -> tuple[Hole, ...]:
    holes: list[Hole] = []
    for index, feature in enumerate(features):
        earlier = tuple(
            other.name
            for other in features[:index]
            if (other.context, other.line.impact) == (feature.context, feature.line.impact)
        )
        if earlier and feature.line.impact:
            holes.append(Hole(HoleKind.MERGE, feature.name, (APART, *earlier)))
    return tuple(holes)


def _suppliers(features: tuple[Feature, ...], context_map: ContextMap) -> tuple[Hole, ...]:
    holes: list[Hole] = []
    for feature in features:
        upstream = context_map.upstream_of(feature.context)
        others = tuple(other.name for other in features if other.context in upstream)
        if others:
            holes.append(Hole(HoleKind.SUPPLIER, feature.name, others))
    return tuple(holes)


def _phases(features: tuple[Feature, ...], context_map: ContextMap) -> tuple[Hole, ...]:
    options = phases(context_map.pivotal_events)
    if not options:
        return ()
    return tuple(Hole(HoleKind.PHASE, feature.name, options) for feature in features)
