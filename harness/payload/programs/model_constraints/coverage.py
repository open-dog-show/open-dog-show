"""Every Given event of another aggregate is covered by a Decision model or an Existence check.

A Rule spanning the aggregate and other instances or other aggregates of the
context is placed by a Decision model on the command (ADR-0024): the handler
reads only the events it declares. A command Scenario whose Given holds an
event of another aggregate, or of another instance of its own, is such a Rule,
and without a Decision model reading that event the generated handler never
sees it. Another instance is one whose identity in the Given's data differs
from the When's, and any for a command that creates with a generated identity,
whose When carries none. An Existence check (ADR-0078) covers the events that
start its aggregate: they are what it loads to find that the aggregate exists,
and a later event of it is state, which only a Decision model reads. A Given
event the Code model does not declare, such as a consumed event, is not
checked here: consumed events join the Code model with their own ticket, and
the Context model's check resolves every Given event.
"""

from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.code_model import IdentityStrategy, aggregate_path
from payload.programs.context_model import CommandWhen, GivenEvent
from payload.programs.model_constraints.violation import Violation

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from payload.programs.code_model import CodeAggregate, CodeCommand
    from payload.programs.context_model import Scenario
    from payload.programs.model_constraints.models import Models

UNCOVERED = "given-event-uncovered"


def decision_model_coverage(models: Models) -> list[Violation]:
    """Return a violation per command and Given event of another instance its handler misses."""
    owners = MappingProxyType({e.name: a for a in models.code.aggregates for e in a.events})
    aggregates = MappingProxyType({a.name: a for a in models.code.aggregates})
    slices = {slice_.name: slice_ for slice_ in models.context.slices}
    violations = []
    for aggregate in models.code.aggregates:
        for command in aggregate.commands:
            slice_ = slices.get(command.slice)
            scenarios = (
                () if slice_ is None else tuple(s for r in slice_.rules for s in r.scenarios)
            )
            uncovered = _uncovered(_Command(aggregate, command, owners, aggregates), scenarios)
            violations += [_violation(aggregate, command, event) for event in uncovered]
    return violations


@dataclass(frozen=True)
class _Command:
    """A command with its aggregate, which aggregate owns each event, and each aggregate by name."""

    aggregate: CodeAggregate
    command: CodeCommand
    owners: Mapping[str, CodeAggregate]
    aggregates: Mapping[str, CodeAggregate]

    def read(self) -> frozenset[str]:
        """The events the handler reads: its Decision model's, and those its checks load by."""
        model = self.command.decision_model
        decided = () if model is None else (e.event for e in model.events)
        checked = (
            event
            for check in self.command.existence_checks
            if (loaded := self.aggregates.get(check.aggregate)) is not None
            for event in loaded.starting_events
        )
        return frozenset((*decided, *checked))

    def is_other_instance(self, given: GivenEvent, when: CommandWhen) -> bool:
        """Whether a Given event belongs to another aggregate or another instance of this one."""
        owner = self.owners.get(given.event)
        if owner is None:
            return False
        if owner.name != self.aggregate.name:
            return True
        identity = self.aggregate.identity
        if self.command.creates and identity.strategy is IdentityStrategy.ID_GENERATOR:
            return True
        return self._other_identity(given, when, identity.field)

    @staticmethod
    def _other_identity(given: GivenEvent, when: CommandWhen, identity: str) -> bool:
        target = when.data.get(identity)
        return target is not None and given.data.get(identity, target) != target


def _given_events(
    command: _Command, scenarios: tuple[Scenario, ...]
) -> Iterator[tuple[GivenEvent, CommandWhen]]:
    """Yield each Given event of a Scenario whose When issues the command, with that When."""
    for scenario in scenarios:
        when = scenario.when
        if isinstance(when, CommandWhen) and when.command == command.command.name:
            yield from ((g, when) for g in scenario.given if isinstance(g, GivenEvent))


def _uncovered(command: _Command, scenarios: tuple[Scenario, ...]) -> list[str]:
    """Return, once each in Scenario order, the other instances' events the handler never reads."""
    read = command.read()
    found = (
        given.event
        for given, when in _given_events(command, scenarios)
        if given.event not in read and command.is_other_instance(given, when)
    )
    return list(dict.fromkeys(found))


def _violation(aggregate: CodeAggregate, command: CodeCommand, event: str) -> Violation:
    reason = (
        f"a Scenario of command {command.name!r} gives {event!r} of another instance,"
        " which no Decision model or Existence check of the command reads"
    )
    return Violation(UNCOVERED, aggregate_path(aggregate.name), reason)
