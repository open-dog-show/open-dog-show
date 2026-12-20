"""What every Context-model constraint looks up: the model indexed by name, and the repo around it.

A board is built once per check and indexes the model on first use: each
command and event to the element that holds it, each Slice to the kind of
element it names, and each command to the events its Scenarios' Thens record,
which is what the colour grammar and the lifecycle walk read. Where the model
names one thing twice, the first declaration wins; the duplicate is the
namespace check's to report.
"""

from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from typing import TYPE_CHECKING

from payload.programs.context_model import CONTEXT_FILE, DIRECTORY, Recorded

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from payload.programs.context_constraints.other_context import OtherContext
    from payload.programs.context_model import (
        Actor,
        Aggregate,
        Command,
        ContextModel,
        Event,
        ExternalSystem,
        Policy,
        ReadModel,
        Slice,
    )

CONTEXT_PATH = f"{DIRECTORY}/{CONTEXT_FILE}"


def slice_path(slice_: Slice) -> str:
    """Return the Slice's file relative to the context's home."""
    return f"{DIRECTORY}/{slice_.source}"


class SliceKind(StrEnum):
    """The kind of element a Slice is named by (ADR-0025)."""

    COMMAND = "command"
    READ_MODEL = "read model"
    POLICY = "policy"
    DOMAIN_SERVICE = "domain service"


class EventKind(StrEnum):
    """Where an event comes from (ADR-0026, ADR-0028)."""

    AGGREGATE = "an aggregate's"
    TIME = "time-triggered"
    CONSUMED = "consumed"
    EXTERNAL = "triggered by an external system"


@dataclass(frozen=True)
class KnownEvent:
    """An event the context declares or consumes: the event with its marks, its kind, its fields.

    A consumed event has field names and no marks, so `event` is None for it.
    """

    event: Event | None
    kind: EventKind
    fields: tuple[str, ...]


def first_by_name[T](pairs: Iterable[tuple[str, T]]) -> dict[str, T]:
    """Return each name's value, the first pair winning where a name repeats."""
    found: dict[str, T] = {}
    for name, value in pairs:
        found.setdefault(name, value)
    return found


@dataclass(frozen=True)
class Board:
    """One Context model indexed by name, with the repo's other Context models beside it."""

    model: ContextModel
    others: tuple[OtherContext, ...] = ()

    @cached_property
    def owners(self) -> Mapping[str, Aggregate]:
        """Each aggregate command's aggregate."""
        return first_by_name((c.name, a) for a in self.model.aggregates for c in a.commands)

    @cached_property
    def fulfillers(self) -> Mapping[str, ExternalSystem]:
        """Each command an external system fulfils, and that system."""
        return first_by_name((c.name, s) for s in self.model.external_systems for c in s.fulfils)

    @cached_property
    def commands(self) -> Mapping[str, Command]:
        """Every command the context declares, under an aggregate or an external system."""
        model = self.model
        return first_by_name(
            (c.name, c)
            for c in (
                *(c for a in model.aggregates for c in a.commands),
                *(c for s in model.external_systems for c in s.fulfils),
            )
        )

    @cached_property
    def events(self) -> Mapping[str, KnownEvent]:
        """Every event the context declares or consumes, with its kind."""
        model = self.model
        return first_by_name(
            (
                *(
                    (e.name, KnownEvent(e, EventKind.AGGREGATE, e.fields))
                    for a in model.aggregates
                    for e in a.events
                ),
                *(
                    (e.name, KnownEvent(e, EventKind.TIME, e.fields))
                    for e in model.time_triggered_events
                ),
                *(
                    (e.name, KnownEvent(None, EventKind.CONSUMED, e.fields))
                    for e in model.consumed_events
                ),
                *(
                    (e.name, KnownEvent(e, EventKind.EXTERNAL, e.fields))
                    for s in model.external_systems
                    for e in s.triggers
                ),
            )
        )

    @cached_property
    def event_owners(self) -> Mapping[str, Aggregate]:
        """Each aggregate event's aggregate."""
        return first_by_name((e.name, a) for a in self.model.aggregates for e in a.events)

    @cached_property
    def actors(self) -> Mapping[str, Actor]:
        """Every declared actor by name."""
        return first_by_name((a.name, a) for a in self.model.actors)

    @cached_property
    def read_models(self) -> Mapping[str, ReadModel]:
        """Every read model by name."""
        return first_by_name((r.name, r) for r in self.model.read_models)

    @cached_property
    def policies(self) -> Mapping[str, Policy]:
        """Every policy by name."""
        return first_by_name((p.name, p) for p in self.model.policies)

    @cached_property
    def kinds(self) -> Mapping[str, SliceKind]:
        """The kind of each element a Slice can be named by, an aggregate command first."""
        model = self.model
        return first_by_name(
            (
                *((name, SliceKind.COMMAND) for name in self.owners),
                *((r.name, SliceKind.READ_MODEL) for r in model.read_models),
                *((p.name, SliceKind.POLICY) for p in model.policies),
                *((d.name, SliceKind.DOMAIN_SERVICE) for d in model.domain_services),
            )
        )

    def kind(self, slice_: Slice) -> SliceKind | None:
        """Return the kind of element `slice_` is named by, or None when it names none."""
        return self.kinds.get(slice_.name)

    def slices_of(self, command: str) -> tuple[Slice, ...]:
        """Return the Slices named by `command`: one, or none, or several when misnamed twice."""
        return tuple(s for s in self.model.slices if s.name == command)

    def recorded_by(self, command: str) -> frozenset[str]:
        """Return the events the Thens of `command`'s Scenarios record, whatever their Rule."""
        return frozenset(
            outcome.event
            for slice_ in self.slices_of(command)
            for _rule, scenario in slice_.ruled_scenarios
            if isinstance(scenario.then, Recorded)
            for outcome in scenario.then.events
        )
