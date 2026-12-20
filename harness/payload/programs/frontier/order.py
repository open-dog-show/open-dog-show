"""The frontier's pick order (ADR-0043, ADR-0053): which open ticket a session takes next.

A pick order is never an edge: it orders what a session may take and holds
nothing back. A session may take an open ticket nobody is assigned, that no
open ticket blocks, and that no Stop took off the frontier, its
`stopped:<kind>` label still on; every other is held, with why.

For storming, the frontier offers the Feature tickets not yet signed: those
the Walking skeleton crosses, labelled `walking-skeleton`, first, with every
open feature that supplies them a consumed domain service, its own suppliers
included, since a consumer's Translation waits on its supplier's model on
main; a held supplier is passed through to its own, and the reason names it.
Then the rest. Each group
is in the Effort ticket's sub-issue order, with a supplier moved before the
features it supplies. Two features that
supply each other are a cycle the hint cannot order, so the Effort ticket's
order breaks it. For building, it offers the Slice tickets: the
labelled ones first, then the rest; in each group by Feature ticket, in the
Effort ticket's order, and inside one by the Slice's place on its storm's
baseline path. A Slice whose place was not read comes after its Feature
ticket's others, in the order their tickets opened. A Feature ticket on no
Effort ticket, a standalone one, comes after every Effort ticket's, oldest
first. The effort order is every open Effort ticket's sub-issues, oldest
Effort ticket first.
"""

from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.feature_cut.tickets import named_suppliers
from payload.programs.runner.handover import is_stopped_label
from payload.programs.slice_tickets.ticket import named_spec

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from payload.programs.github import TrackedIssue

SIGNED, WALKING_SKELETON = "signed", "walking-skeleton"
ON_THE_SKELETON = "on the Walking skeleton"
IN_EFFORT_ORDER = "in the Effort ticket's order"
STANDALONE = "a standalone Feature ticket"


@dataclass(frozen=True)
class Offer:
    """A ticket the frontier offers, and why it stands where it does."""

    number: int
    title: str
    reason: str


@dataclass(frozen=True)
class Held:
    """A ticket the frontier holds back, and why: blocked, assigned or stopped."""

    number: int
    title: str
    why: str


@dataclass(frozen=True)
class Frontier:
    """What a session may take, in pick order, and what is held back, oldest first."""

    offers: tuple[Offer, ...]
    held: tuple[Held, ...]


def holding(issue: TrackedIssue) -> str | None:
    """Return why the frontier holds the ticket back, or None when a session may take it."""
    if issue.blocked:
        return "blocked by an open ticket"
    if issue.assigned:
        return "assigned"
    return next((label for label in issue.labels if is_stopped_label(label)), None)


def storming(features: Sequence[TrackedIssue], effort_order: Sequence[int]) -> Frontier:
    """Return the storming frontier over the open Feature tickets, in the effort's order."""
    unsigned = [issue for issue in features if SIGNED not in issue.labels]
    found = _split(unsigned)
    by_title = {issue.title: issue.number for issue in unsigned}
    named = {
        issue.number: frozenset(
            by_title[name] for name in named_suppliers(issue.body) if name in by_title
        )
        for issue in unsigned
    }
    held = frozenset(each.number for each in found.held)
    supplies = {issue.number: _past_held(named, issue.number, held) for issue in found.takeable}
    offers: list[Offer] = []
    for group in _skeleton_first(_in_effort_order(found.takeable, effort_order), supplies):
        offers += _suppliers_first(group, supplies, effort_order)
    return Frontier(tuple(offers), found.held)


def building(
    slices: Sequence[TrackedIssue], effort_order: Sequence[int], baseline: Mapping[int, int]
) -> Frontier:
    """Return the building frontier over the open Slice tickets.

    `baseline` gives each Slice ticket whose place was read its Slice's place on
    its storm's baseline path, from 0.
    """
    found = _split(slices)
    place = _effort_place(effort_order)

    def key(issue: TrackedIssue) -> tuple[bool, tuple[int, int], bool, int, int]:
        spec = named_spec(issue.body) or 0
        unread = issue.number not in baseline
        return (
            WALKING_SKELETON not in issue.labels,
            place(spec),
            unread,
            baseline.get(issue.number, 0),
            issue.number,
        )

    ordered = sorted(found.takeable, key=key)
    return Frontier(tuple(_slice_offer(issue, baseline) for issue in ordered), found.held)


@dataclass(frozen=True)
class _Split:
    takeable: tuple[TrackedIssue, ...]
    held: tuple[Held, ...]


def _split(issues: Sequence[TrackedIssue]) -> _Split:
    """Return the tickets a session may take and those held back, each oldest first."""
    ordered = sorted(issues, key=lambda issue: issue.number)
    held = tuple(
        Held(issue.number, issue.title, why) for issue in ordered if (why := holding(issue))
    )
    kept = {each.number for each in held}
    return _Split(tuple(issue for issue in ordered if issue.number not in kept), held)


def _effort_place(effort_order: Sequence[int]) -> Callable[[int], tuple[int, int]]:
    """Return a Feature ticket's place: its index in the effort order, else after it by number."""
    index = {number: at for at, number in enumerate(effort_order)}
    return lambda number: (0, index[number]) if number in index else (1, number)


def _in_effort_order(
    issues: Sequence[TrackedIssue], effort_order: Sequence[int]
) -> tuple[TrackedIssue, ...]:
    place = _effort_place(effort_order)
    return tuple(sorted(issues, key=lambda issue: place(issue.number)))


def _past_held(
    named: Mapping[int, frozenset[int]], number: int, held: frozenset[int]
) -> dict[int, int | None]:
    """Return the feature's suppliers, each held one replaced by its own, however deep.

    Each maps to the held supplier the feature names that it is reached through,
    or to None when the feature names it itself, which wins over a held path.
    """
    found: dict[int, int | None] = {}
    seen: set[int] = set()
    behind: deque[tuple[int, int | None]] = deque((each, None) for each in sorted(named[number]))
    while behind:
        supplier, through = behind.popleft()
        if supplier in seen:
            continue
        seen.add(supplier)
        if supplier in held:
            first = supplier if through is None else through
            behind.extend((each, first) for each in sorted(named[supplier]))
        else:
            found[supplier] = through
    return found


@dataclass(frozen=True)
class _Group:
    """Feature tickets offered together, in the effort's order; the first group the skeleton's."""

    issues: tuple[TrackedIssue, ...]
    on_skeleton: bool


def _skeleton_first(
    issues: tuple[TrackedIssue, ...], supplies: Mapping[int, Mapping[int, int | None]]
) -> tuple[_Group, _Group]:
    """Return the labelled features with every supplier they reach, then the rest."""
    first = {issue.number for issue in issues if WALKING_SKELETON in issue.labels}
    reached = set(first)
    while reached:
        reached = {n for number in reached for n in supplies[number]} - first
        first |= reached
    return (
        _Group(tuple(issue for issue in issues if issue.number in first), on_skeleton=True),
        _Group(tuple(issue for issue in issues if issue.number not in first), on_skeleton=False),
    )


def _suppliers_first(
    group: _Group,
    supplies: Mapping[int, Mapping[int, int | None]],
    effort_order: Sequence[int],
) -> list[Offer]:
    """Return the group in order, each feature after its suppliers in the group where it can be.

    The next feature taken is the first in order whose suppliers in the group are
    all taken; where none is, a cycle, the first in order is.
    """
    left = list(group.issues)
    offers: list[Offer] = []
    while left:
        waiting = {issue.number for issue in left}
        ready = next(
            (issue for issue in left if not supplies[issue.number].keys() & waiting), left[0]
        )
        left.remove(ready)
        consumers = [
            _consumer(number, supplies[number][ready.number])
            for number in sorted(issue.number for issue in left)
            if ready.number in supplies[number]
        ]
        reason = _feature_reason(ready, consumers, on_skeleton=group.on_skeleton)
        if reason is None:
            reason = IN_EFFORT_ORDER if ready.number in effort_order else STANDALONE
        offers.append(Offer(ready.number, ready.title, reason))
    return offers


def _consumer(number: int, through: int | None) -> str:
    """Return a consumer as its supplier's reason names it, with the held feature between them."""
    return f"#{number}" if through is None else f"#{number} through held #{through}"


def _feature_reason(
    issue: TrackedIssue, consumers: Sequence[str], *, on_skeleton: bool
) -> str | None:
    """Return why a labelled feature or a supplier stands where it does; None for the rest."""
    if WALKING_SKELETON in issue.labels:
        return ON_THE_SKELETON
    if not consumers:
        return None
    supplied = f"supplies a domain service to {', '.join(consumers)}"
    return f"{supplied} {ON_THE_SKELETON}" if on_skeleton else supplied


def _slice_offer(issue: TrackedIssue, baseline: Mapping[int, int]) -> Offer:
    if WALKING_SKELETON in issue.labels:
        return Offer(issue.number, issue.title, ON_THE_SKELETON)
    spec = named_spec(issue.body)
    feature = f"#{spec}" if spec else "no Feature ticket"
    if issue.number in baseline:
        reason = f"on {feature}'s baseline path"
    else:
        reason = f"{feature}, in the order its Slice tickets opened"
    return Offer(issue.number, issue.title, reason)
