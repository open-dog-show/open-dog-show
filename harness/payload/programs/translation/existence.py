"""A command's Existence checks (ADR-0078): the referenced aggregate it loads by a field.

Mechanical, with no Hole. For a command field F, the check is declared when
all three hold: F is the identity of another aggregate X of the context, row
4's foreign identity (ADR-0027); a Scenario refuses the command, other than at
the Input gate or the lifecycle guard, and no Given event in it carries F's
value; and the command's other Scenarios show X only through an event that
starts it and carries its identity. The refused Scenario's reason becomes the
check's rejection, declared under that Scenario's Rule, and the events that
start X are then read by the check, not by a Decision model. Scenarios that
refuse with two reasons that way name no one existence Rule, so no check is
declared.

The check is declared only when no Decision model of the command reads X.
One does when a Rule needs X's state, not its existence: two Scenarios give
the starting event of the X the command names, with different data, and end
differently, a refusal at the Input gate or the lifecycle guard ending no Rule.
Then X stays on the Decision-model path, and with it the existence Rule in
decide.
"""

from dataclasses import dataclass
from itertools import combinations
from typing import TYPE_CHECKING

from payload.programs.code_model import ExistenceCheck
from payload.programs.context_model import CommandWhen, GivenEvent, Rejected, gate_refusal

if TYPE_CHECKING:
    from collections.abc import Iterator

    from payload.programs.context_model import Aggregate, Command, Data, Scenario, Slice
    from payload.programs.translation.drafting import Drafting


@dataclass(frozen=True)
class Checked:
    """An Existence check, and the events that start its aggregate, which it reads."""

    check: ExistenceCheck
    reads: frozenset[str]


@dataclass(frozen=True)
class _Issued:
    """A Scenario of the Slice whose When issues the command, with its When."""

    scenario: Scenario
    when: CommandWhen

    def givens(self) -> Iterator[GivenEvent]:
        """Yield each Given event of the Scenario, in order."""
        yield from (g for g in self.scenario.given if isinstance(g, GivenEvent))

    def outcome(self) -> str | None:
        """The reason the Scenario refuses with, or None when it records events."""
        then = self.scenario.then
        return then.reason if isinstance(then, Rejected) else None

    def ends_at(self, guard: str | None) -> bool:
        """Whether the Scenario is refused at the Input gate or the lifecycle guard, by no Rule."""
        then = self.scenario.then
        return isinstance(then, Rejected) and (gate_refusal(then) or then.reason == guard)


@dataclass(frozen=True)
class _Referenced:
    """A command field, the other aggregate whose identity it is, and what a check of it reads.

    `starting` holds the aggregate's starting events that carry its identity:
    only those set it in the Code model, which is how HAR-GATE-DMCOV finds them.
    """

    field: str
    aggregate: Aggregate
    starting: frozenset[str]


@dataclass(frozen=True)
class Existence:
    """Derives the Existence checks of one aggregate's commands; `guard` is its lifecycle's."""

    drafting: Drafting
    aggregate: Aggregate
    guard: str | None

    def checks(self, command: Command, slice_: Slice) -> tuple[Checked, ...]:
        """Return the command's Existence checks, one per field that meets all three conditions."""
        issued = tuple(_issued(command, slice_))
        found = (self.checked(referenced, issued) for referenced in self.referenced(command))
        return tuple(checked for checked in found if checked is not None)

    def referenced(self, command: Command) -> Iterator[_Referenced]:
        """Yield each command field that is the identity of another aggregate of the context."""
        others = {
            a.identity: a
            for a in self.drafting.board.model.aggregates
            if a.identity is not None and a.name != self.aggregate.name
        }
        for field in command.fields:
            if field in others:
                other = others[field]
                carrying = {e.name for e in other.events if field in e.fields}
                starting = self.drafting.starting_events(other) & carrying
                yield _Referenced(field, other, starting)

    def checked(self, referenced: _Referenced, issued: tuple[_Issued, ...]) -> Checked | None:
        """Return the field's check when its Scenarios declare one, else None."""
        refusals = [(i, self.refusal(i, referenced.field)) for i in issued]
        reasons = tuple(dict.fromkeys(r.reason for _i, r in refusals if r is not None))
        others = tuple(i for i, refusal in refusals if refusal is None)
        ruled = tuple(i for i in issued if not i.ends_at(self.guard))
        if (
            len(reasons) != 1
            or not _only_started(referenced, others)
            or _stateful(referenced, ruled)
        ):
            return None
        check = ExistenceCheck(referenced.field, referenced.aggregate.name, reasons[0])
        return Checked(check, referenced.starting)

    def refusal(self, issued: _Issued, field: str) -> Rejected | None:
        """Return the Scenario's refusal when no Given event carries the field's value, else None.

        The Input gate's refusals and the lifecycle guard's belong to no Rule of existence.
        """
        then = issued.scenario.then
        if not isinstance(then, Rejected) or issued.ends_at(self.guard):
            return None
        value = issued.when.data.get(field)
        absent = value is not None and all(g.data.get(field) != value for g in issued.givens())
        return then if absent else None


def _issued(command: Command, slice_: Slice) -> Iterator[_Issued]:
    for _rule, scenario in slice_.ruled_scenarios:
        when = scenario.when
        if isinstance(when, CommandWhen) and when.command == command.name:
            yield _Issued(scenario, when)


def _only_started(referenced: _Referenced, issued: tuple[_Issued, ...]) -> bool:
    """Whether the Scenarios show the referenced aggregate only by an event that starts it."""
    own = frozenset(e.name for e in referenced.aggregate.events)
    return all(g.event in referenced.starting for i in issued for g in i.givens() if g.event in own)


def _stateful(referenced: _Referenced, issued: tuple[_Issued, ...]) -> bool:
    """Whether two Scenarios start the named aggregate with different data and end differently."""
    shown = [
        (given.event, _without(given.data, referenced.field), i.outcome())
        for i in issued
        for given in i.givens()
        if given.event in referenced.starting
        and given.data.get(referenced.field) == i.when.data.get(referenced.field)
    ]
    return any(
        event == other and data != other_data and outcome != other_outcome
        for (event, data, outcome), (other, other_data, other_outcome) in combinations(shown, 2)
    )


def _without(data: Data, field: str) -> Data:
    return {name: value for name, value in data.items() if name != field}
