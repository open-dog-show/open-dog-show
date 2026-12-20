"""The Spec (ADR-0038, ADR-0041): refused while its model is unanswered, else rendered as Markdown.

The projection has no Holes. It refuses while the Context model holds an open
Hot spot (HAR-SPEC-01) or while a journey the Feature ticket names is missing
from `journeys/` (HAR-SPEC-02). Otherwise the Spec is rendered from the
storm's diff: the header; the goal from Why; the journeys from Where, each
linked to its file; the constraints, the non-functional requirements the
storm raised, which the model has no element for yet, so none is raised; the
Out of scope, every `advisory` entry of the repo's Context models keyed by
the Spec's name, each rule once; the Confirmed list from the storm's
`Confirmed` trailers; the resolved Hot spot tickets per Slice, by the Slice's
name or a Rule's, from its `Hot-spot-resolved` trailers; and each Slice the
storm added or changed, linked to its model file and rendered in Gherkin's
vocabulary, then the names of those it removed. A Slice is changed when its
rendering is, so a restated invariant changes every Slice whose Rule quotes
it. A Feature whose Slice the Translation returned has a storm reopened
after the first (ADR-0027), and its Spec spans every storm: each one's Confirmed
and resolved Hot spot tickets, oldest first, and each Slice any of them
added or changed, once, rendered as the last storm left it and marked as the
first storm to touch it did. The same inputs render the same bytes.
`spec_slices` reads those Slices' names back from a rendered Spec, as the
Slice-ticket job does from the signed Spec in a Feature ticket.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from itertools import pairwise
from typing import TYPE_CHECKING

from payload.programs.context_model import DIRECTORY
from payload.programs.gherkin import slice_blocks
from payload.programs.journeys import DIRECTORY as JOURNEYS

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping, Sequence

    from payload.programs.context_model import ContextModel, ScopedAdvisory, Slice
    from payload.programs.ledger.rendering import Links
    from payload.programs.spec_projection.feature import Feature

# The Spec heads itself at level 1 under the ticket's six sections, so each Slice sits at 3.
SLICE_LEVEL = 3
# A `Hot-spot-resolved` trailer's value: `<name> (#<ticket>) about <names> — <answer>`.
RESOLVED_VALUE = re.compile(
    r"(?P<name>\S+)(?: \(#(?P<ticket>[1-9]\d*)\))? about (?P<about>.+?) — (?P<answer>.+)"
)
NONE = "None."
SLICES = "## Slices"
# The Spec's constraints are the non-functional requirements a storm raised
# (ADR-0019), and the Context model has no element to hold one yet.
NO_CONSTRAINT = "None raised."


class Change(StrEnum):
    """What the storm did to a Slice the Spec renders."""

    ADDED = "added"
    CHANGED = "changed"


@dataclass(frozen=True)
class Resolved:
    """A Hot spot the storm resolved, as its `Hot-spot-resolved` trailer names it.

    `ticket` is its Hot spot ticket, None for one answered on the spot; `about`
    names the elements it was about, a Slice among them by the Slice's name.
    """

    name: str
    ticket: int | None
    about: tuple[str, ...]
    answer: str


@dataclass(frozen=True)
class Storm:
    """The storm's diff and history: its model at the tip and at the base, its trailers.

    `base` is None where main held no model of the context yet; `confirmed`
    and `resolved` hold the trailers' values oldest first.
    """

    tip: ContextModel
    base: ContextModel | None
    confirmed: tuple[str, ...] = ()
    resolved: tuple[str, ...] = ()


@dataclass(frozen=True)
class Repo:
    """What the Spec reads beyond its context: the accepted journeys and every advisory entry.

    `journeys` holds each journey in `journeys/` by its name, with its file's
    path below `journeys/`.
    """

    journeys: Mapping[str, str]
    advisory: tuple[ScopedAdvisory, ...] = ()


@dataclass(frozen=True)
class Rendering:
    """Where the Spec is rendered from: its links into the home at `ref`, and if it is signed."""

    links: Links
    ref: str
    signed: bool = False


@dataclass(frozen=True)
class Projection:
    """Everything one Spec is rendered from.

    `storm` is the storm being closed or signed; `earlier` holds the Feature's
    storms merged before it, oldest first, none for a Feature's first storm.
    """

    feature: Feature
    storm: Storm
    repo: Repo
    rendering: Rendering
    earlier: tuple[Storm, ...] = ()

    @property
    def storms(self) -> tuple[Storm, ...]:
        """Return every storm of the Feature the Spec spans, oldest first, this one last."""
        return (*self.earlier, self.storm)


@dataclass(frozen=True)
class SliceChange:
    """A Slice the Spec renders, and what the storm did to it."""

    slice_: Slice
    change: Change


def refusals(model: ContextModel, feature: Feature, accepted: Collection[str]) -> tuple[str, ...]:
    """Return why the Spec cannot be rendered: each open Hot spot, then each missing journey."""
    found = [
        f"the Hot spot `{hot_spot.name}` is open: {hot_spot.question}"
        for hot_spot in model.hot_spots
    ]
    found += [
        f"the journey `{name}`, which the Feature ticket's Where names, is not in journeys/"
        for name in feature.journeys
        if name not in accepted
    ]
    return tuple(found)


def parse_resolved(value: str) -> Resolved | None:
    """Return the Hot spot a `Hot-spot-resolved` trailer's value names, or None when it misfits."""
    matched = RESOLVED_VALUE.fullmatch(value.strip())
    if matched is None:
        return None
    ticket = int(matched["ticket"]) if matched["ticket"] else None
    about = tuple(name.strip() for name in matched["about"].split(","))
    return Resolved(matched["name"], ticket, about, matched["answer"])


def slice_changes(storm: Storm) -> tuple[SliceChange, ...]:
    """Return each Slice at the tip the storm added or whose rendering it changed, in file order."""
    before = _renderings(storm.base)
    changes = []
    for slice_ in storm.tip.slices:
        now = _rendering(slice_, storm.tip)
        if slice_.name not in before:
            changes.append(SliceChange(slice_, Change.ADDED))
        elif before[slice_.name] != now:
            changes.append(SliceChange(slice_, Change.CHANGED))
    return tuple(changes)


def removed_slices(storm: Storm) -> tuple[str, ...]:
    """Return the name of each Slice the base held and the tip no longer does, in file order."""
    kept = {slice_.name for slice_ in storm.tip.slices}
    base = storm.base.slices if storm.base else ()
    return tuple(slice_.name for slice_ in base if slice_.name not in kept)


def feature_slice_changes(storms: Sequence[Storm]) -> tuple[SliceChange, ...]:
    """Return each Slice at the last storm's tip that any of `storms` added or changed.

    Each is listed once, in the last tip's file order, as that tip holds it,
    with what the first storm to touch it did. One storm lists its own changes.
    """
    first: dict[str, Change] = {}
    for storm in storms:
        for change in slice_changes(storm):
            first.setdefault(change.slice_.name, change.change)
    tip = storms[-1].tip
    return tuple(SliceChange(s, first[s.name]) for s in tip.slices if s.name in first)


def feature_removed_slices(storms: Sequence[Storm]) -> tuple[str, ...]:
    """Return each Slice some storm removed that the last tip lacks and none of them added.

    A Slice one storm added and a later one removed was never the Feature's to remove.
    """
    kept = {slice_.name for slice_ in storms[-1].tip.slices}
    added = {
        change.slice_.name
        for storm in storms
        for change in slice_changes(storm)
        if change.change is Change.ADDED
    }
    removed = dict.fromkeys(name for storm in storms for name in removed_slices(storm))
    return tuple(name for name in removed if name not in kept | added)


def render_spec(projection: Projection) -> str:
    """Return the Spec as Markdown: blocks parted by blank lines, one final newline."""
    storms = projection.storms
    changes = feature_slice_changes(storms)
    confirmed = [value for storm in storms for value in storm.confirmed]
    resolved = [value for storm in storms for value in storm.resolved]
    blocks = [
        *_header(projection),
        *_section("Goal", [projection.feature.goal or NONE]),
        *_section("Journeys", _journeys(projection)),
        *_section("Constraints", [NO_CONSTRAINT]),
        *_section("Out of scope", _out_of_scope(projection)),
        *_section("Confirmed", _confirmed(confirmed)),
        *_section("Resolved Hot spot tickets", _resolved(resolved, changes)),
        *_section(SLICES.removeprefix("## "), _slices(projection, changes)),
    ]
    return "\n\n".join(blocks) + "\n"


def spec_slices(spec: str) -> tuple[str, ...]:
    """Return the name of each Slice a rendered Spec added or changed, in the Spec's order.

    A Slice is a heading at `SLICE_LEVEL` under the Slices section whose next
    block says what the storm did to it; a text with no Slices section lists none.
    """
    text = spec.replace("\r\n", "\n")
    _before, found, section = text.partition(f"\n{SLICES}\n\n")
    if not found:
        return ()
    blocks = section.split("\n\n")
    heading = f"{'#' * SLICE_LEVEL} "
    marks = tuple(f"_{change.capitalize()}:_ " for change in Change)
    return tuple(
        block.removeprefix(heading)
        for block, after in pairwise(blocks)
        if block.startswith(heading) and after.startswith(marks)
    )


def _header(projection: Projection) -> list[str]:
    rendering = projection.rendering
    signature = (
        "Signed by merging its storm pull request."
        if rendering.signed
        else "Merging the storm pull request signs it."
    )
    origin = f"the {projection.storm.tip.name} Context model at `{rendering.ref}`"
    return [
        f"# Spec: {projection.feature.name}",
        f"The Spec of #{projection.feature.number}, projected from {origin}. {signature}",
    ]


def _section(heading: str, blocks: Sequence[str]) -> list[str]:
    return [f"## {heading}", *(blocks or [NONE])]


def _bullets(lines: Sequence[str]) -> list[str]:
    return ["\n".join(f"- {line}" for line in lines)] if lines else []


def _journeys(projection: Projection) -> list[str]:
    links, accepted = projection.rendering.links, projection.repo.journeys
    return _bullets(
        [
            f"{name}: {links.at(f'{JOURNEYS}/{accepted[name]}')}"
            for name in projection.feature.journeys
        ]
    )


def _out_of_scope(projection: Projection) -> list[str]:
    """Return each advisory rule keyed by the Spec's name once, its own context's first.

    A rule entered again in another context it concerns is listed once, where
    it is first found; a rule from another context names that context.
    """
    own = projection.storm.tip.name
    scoped = sorted(
        (s for s in projection.repo.advisory if s.advisory.spec == projection.feature.name),
        key=lambda s: (s.context != own, s.context),
    )
    first: dict[str, str] = {}
    for s in scoped:
        first.setdefault(s.advisory.rule, s.context)
    return _bullets(
        [rule if context == own else f"{rule} ({context})" for rule, context in first.items()]
    )


def _confirmed(confirmed: Sequence[str]) -> list[str]:
    return _bullets(list(confirmed))


def _resolved(values: Sequence[str], changes: Sequence[SliceChange]) -> list[str]:
    """Return the resolved Hot spot tickets under each Slice they were about, the rest after.

    A Hot spot is about a Slice when it names the Slice or one of its Rules. A
    trailer value that misfits the trailer's form is listed as written, last.
    """
    parsed = [(value, parse_resolved(value)) for value in values]
    ticketed = [r for _value, r in parsed if r is not None and r.ticket is not None]
    owned = [(change.slice_.name, _names(change.slice_)) for change in changes]
    groups = [(name, [r for r in ticketed if names & set(r.about)]) for name, names in owned]
    covered = set().union(*(names for _name, names in owned))
    elsewhere = [
        f"{_ticket(r)} About {', '.join(r.about)}." for r in ticketed if not covered & set(r.about)
    ]
    elsewhere += [value for value, r in parsed if r is None]
    blocks = [
        f"**{name}**\n\n" + "\n".join(f"- {_ticket(r)}" for r in held)
        for name, held in groups
        if held
    ]
    if elsewhere:
        lines = "\n".join(f"- {line}" for line in elsewhere)
        blocks.append(f"**About no Slice of this Spec**\n\n{lines}")
    return blocks


def _names(slice_: Slice) -> set[str]:
    """Return the names a Hot spot's `about` can give the Slice by: its own and its Rules'."""
    return {slice_.name, *(rule.name for rule in slice_.rules)}


def _ticket(resolved: Resolved) -> str:
    return f"#{resolved.ticket} `{resolved.name}`: {resolved.answer}"


def _slices(projection: Projection, changes: Sequence[SliceChange]) -> list[str]:
    links, tip = projection.rendering.links, projection.storm.tip
    blocks: list[str] = []
    for change in changes:
        heading, *rest = slice_blocks(change.slice_, tip, SLICE_LEVEL)
        model_file = links.at(f"{DIRECTORY}/{change.slice_.source}")
        blocks += [heading, f"_{change.change.capitalize()}:_ {model_file}", *rest]
    removed = feature_removed_slices(projection.storms)
    if removed:
        blocks.append(f"Removed: {', '.join(removed)}.")
    return blocks


def _renderings(model: ContextModel | None) -> dict[str, str]:
    if model is None:
        return {}
    return {slice_.name: _rendering(slice_, model) for slice_ in model.slices}


def _rendering(slice_: Slice, model: ContextModel) -> str:
    return "\n\n".join(slice_blocks(slice_, model, SLICE_LEVEL))
