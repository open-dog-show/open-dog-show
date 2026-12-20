"""Where a Feature ticket added later goes in its Effort ticket's order (ADR-0053, ADR-0044).

The Effort ticket's sub-issue order is its effort's order of Feature
tickets. A Feature ticket the one-session route adds later goes in after
the last Feature ticket of its phase, read from the Phase line on each
one's Where, or of an earlier phase where its own holds none; with none
before it, it goes in first. With no pivotal events every Feature ticket is
in the one phase, so it goes in after the last. A sub-issue that is no
Feature ticket, the Journeys ticket or a storm ticket, is never one to go
in after, and a Feature ticket whose phase the context map no longer marks
is passed over.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.feature_cut.tickets import feature_context, feature_phase

if TYPE_CHECKING:
    from payload.programs.github import Issue


# The number of a Feature ticket the listing places before it is opened: no issue is numbered 0.
UNOPENED = 0


@dataclass(frozen=True)
class Slot:
    """One sub-issue in the order: its number, its title, and its phase; None for no Feature ticket.

    A Feature ticket of an effort with no pivotal events has the empty phase,
    and one not opened yet the number `UNOPENED`.
    """

    number: int
    title: str
    phase: str | None


@dataclass(frozen=True)
class Order:
    """An Effort ticket's sub-issues in its order, and the phases the context map marks now."""

    slots: tuple[Slot, ...]
    phases: tuple[str, ...]

    def after(self, phase: str) -> Slot | None:
        """Return the sub-issue a Feature ticket of `phase` goes in after, or None to go first."""
        rank = self._rank(phase)
        earlier = [
            slot
            for slot in self.slots
            if slot.phase is not None and (held := self._rank(slot.phase)) is not None
            if rank is None or held <= rank
        ]
        return earlier[-1] if earlier else None

    def with_ticket(self, slot: Slot) -> Order:
        """Return the order with the Feature ticket put in where its phase places it."""
        after = self.after(slot.phase or "")
        at = 0 if after is None else self.slots.index(after) + 1
        return Order((*self.slots[:at], slot, *self.slots[at:]), self.phases)

    def _rank(self, phase: str) -> int | None:
        """Return the phase's place in timeline order; 0 with no phases, None for one not marked."""
        if not self.phases:
            return 0
        return self.phases.index(phase) if phase in self.phases else None


def order_of(sub_issues: tuple[Issue, ...], phases: tuple[str, ...]) -> Order:
    """Return the Effort ticket's sub-issues as its order, each Feature ticket with its phase."""
    slots = tuple(Slot(issue.number, issue.title, _phase(issue.body)) for issue in sub_issues)
    return Order(slots, phases)


def _phase(body: str) -> str | None:
    """Return a Feature ticket's phase, empty for none; None for a sub-issue of another kind."""
    return feature_phase(body) if feature_context(body) is not None else None
