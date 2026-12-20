"""The approved list (ADR-0038, ADR-0053): the features the chosen Holes leave, in phase order.

The Holes' choices combine in one order. A dropped line's features leave
the list. A merge folds a feature into the earlier one it names, and that
one's own merge carries both on, so a merged feature takes its first
member's name and place; a merge into a dropped feature is void. A merged
feature falls in the earliest phase of its members, a feature spanning
phases taking the earliest, and is supplied by what supplies any member,
the supplier read as the merged feature it is now part of, never itself and
never a dropped one. The list is sorted by phase, and features of one phase
keep capability-line order; with no pivotal events the capability-line
order stands.
"""

from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.feature_cut.holes import APART, DROP, HoleKind

if TYPE_CHECKING:
    from collections.abc import Mapping

    from payload.programs.feature_cut.holes import Feature, FilledHole
    from payload.programs.fit_check.map_body import CapabilityLine


class UnchosenError(Exception):
    """A Hole has no choice yet, so the list cannot be cut; the message names the Holes."""


@dataclass(frozen=True)
class CutFeature:
    """One feature of the approved list: its members, first the one it is named by.

    `phase` is the phase it falls in, empty with no pivotal events;
    `suppliers` names the features that supply a domain service it consumes.
    """

    members: tuple[Feature, ...]
    phase: str
    suppliers: tuple[str, ...]

    @property
    def name(self) -> str:
        """Return the feature's name: its first member's, the Feature ticket's title."""
        return self.members[0].name

    @property
    def context(self) -> str:
        """Return the bounded context the feature is in, every member's."""
        return self.members[0].context

    @property
    def lines(self) -> tuple[CapabilityLine, ...]:
        """Return the capability lines its members were cut from, each once, in list order."""
        return tuple(dict.fromkeys(member.line for member in self.members))


@dataclass(frozen=True)
class Dropped:
    """A capability line the cut dropped, and the reason its Hole gives."""

    line: CapabilityLine
    reason: str


@dataclass(frozen=True)
class Cut:
    """The approved list in the order its Feature tickets open, and the lines it dropped."""

    features: tuple[CutFeature, ...]
    dropped: tuple[Dropped, ...]


@dataclass(frozen=True)
class Choices:
    """The chosen Holes by kind and subject, read once."""

    by_key: Mapping[tuple[HoleKind, str], FilledHole]

    def chosen(self, kind: HoleKind, subject: str) -> tuple[str, ...]:
        """Return the choice of the Hole of this kind on this subject; none where none is raised."""
        filled = self.by_key.get((kind, subject))
        return (filled.fill.choice or ()) if filled else ()

    def reason(self, kind: HoleKind, subject: str) -> str:
        """Return the reason of the Hole of this kind on this subject."""
        return self.by_key[kind, subject].fill.reason


@dataclass(frozen=True)
class Placing:
    """What each merged feature is read against: the group each name is in now, and the phases.

    `root_of` maps every kept feature's name to its group's first member's.
    """

    root_of: Mapping[str, str]
    phases: tuple[str, ...]

    def phase_index(self, label: str) -> int:
        """Return the phase's place in timeline order; 0 for none, with no pivotal events."""
        return self.phases.index(label) if label in self.phases else 0


def cut(
    features: tuple[Feature, ...], filled: tuple[FilledHole, ...], phases: tuple[str, ...]
) -> Cut:
    """Return the list the chosen Holes cut from the features, or raise while one is unchosen."""
    unchosen = [
        f"{each.hole.kind} on {each.hole.subject}" for each in filled if each.fill.choice is None
    ]
    if unchosen:
        msg = f"no option is chosen yet for {'; '.join(unchosen)}"
        raise UnchosenError(msg)
    choices = Choices(MappingProxyType({(e.hole.kind, e.hole.subject): e for e in filled}))
    dropped = tuple(
        dict.fromkeys(
            f.line for f in features if choices.chosen(HoleKind.DROP, f.line.name) == (DROP,)
        )
    )
    kept = tuple(feature for feature in features if feature.line not in dropped)
    groups = _merged(kept, choices)
    root_of = {member.name: group[0].name for group in groups for member in group}
    placing = Placing(MappingProxyType(root_of), phases)
    listed = tuple(_cut_feature(group, choices, placing) for group in groups)
    ordered = sorted(listed, key=lambda feature: placing.phase_index(feature.phase))
    return Cut(
        tuple(ordered),
        tuple(Dropped(line, choices.reason(HoleKind.DROP, line.name)) for line in dropped),
    )


def listing(approved: Cut) -> tuple[str, ...]:
    """Return the list as lines a reader checks: each feature in order, then each line dropped."""
    lines = [f"{number}. {_listed(feature)}" for number, feature in enumerate(approved.features, 1)]
    lines.extend(f"dropped: {each.line.name}: {each.reason}" for each in approved.dropped)
    return tuple(lines)


def _listed(feature: CutFeature) -> str:
    said = [f"{feature.name}, in {feature.context}"]
    if len(feature.members) > 1:
        said.append(f"merging {', '.join(member.name for member in feature.members[1:])}")
    if feature.phase:
        said.append(feature.phase)
    if feature.suppliers:
        said.append(f"supplied by {', '.join(feature.suppliers)}")
    return "; ".join(said)


def _merged(kept: tuple[Feature, ...], choices: Choices) -> tuple[tuple[Feature, ...], ...]:
    """Return the kept features grouped by their merges, each group led by its first member."""
    root: dict[str, str] = {}
    for feature in kept:
        into = choices.chosen(HoleKind.MERGE, feature.name)
        target = into[0] if into and into[0] != APART else ""
        root[feature.name] = root.get(target, feature.name)
    groups: dict[str, list[Feature]] = {}
    for feature in kept:
        groups.setdefault(root[feature.name], []).append(feature)
    return tuple(tuple(group) for group in groups.values())


def _cut_feature(group: tuple[Feature, ...], choices: Choices, placing: Placing) -> CutFeature:
    """Return the group as one feature: its earliest phase, its suppliers read as groups."""
    chosen_phases = [choices.chosen(HoleKind.PHASE, member.name) for member in group]
    phase = min(
        (chosen[0] for chosen in chosen_phases if chosen),
        key=placing.phase_index,
        default="",
    )
    supplied = (
        placing.root_of[name]
        for member in group
        for name in choices.chosen(HoleKind.SUPPLIER, member.name)
        if name in placing.root_of
    )
    suppliers = tuple(name for name in dict.fromkeys(supplied) if name != group[0].name)
    return CutFeature(group, phase, suppliers)
