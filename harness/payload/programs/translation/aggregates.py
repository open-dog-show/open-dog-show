"""An aggregate's declarations (ADR-0027 rows 2, 3, 8 and 13, ADR-0053, ADR-0059).

Mechanical: the identity, generated early through the id generator where an
event marks it so; the default projection, every field of the aggregate's own
events a state field the same-named event field sets, the identity set only by
an event that starts an instance; the lifecycle, copied.

Two Holes. The data boundary prunes the projection, never of the aggregate's
identity, gathers member entities an event adds to, and names the fields that
exist only in one state. Whether the aggregate stores state or events is the
storage Hole, whose candidate follows the context's pattern.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.code_model import (
    Add,
    CodeAggregate,
    CodeEvent,
    Identity,
    IdentityStrategy,
    IdentityTiming,
    MemberEntity,
)
from payload.programs.translation import choices
from payload.programs.translation.commands import Commands
from payload.programs.translation.holes import EvidenceKind, Hole, HoleKind, evidence
from payload.programs.translation.lifecycle import STATUS_FIELD, copy_lifecycle
from payload.programs.translation.refusals import ChoiceInvalidError, NotDerivedError

if TYPE_CHECKING:
    from collections.abc import Mapping

    from payload.programs.code_model import EvolveSource
    from payload.programs.context_model import Aggregate, Event
    from payload.programs.translation.drafting import Drafting
    from payload.programs.translation.holes import Choice

STATE_STORED = "state-stored"
EVENT_SOURCED = "event-sourced"


@dataclass(frozen=True)
class _Boundary:
    """The data boundary chosen: the pruned fields, the members, the fields only in a state."""

    prune: tuple[str, ...]
    members: tuple[MemberEntity, ...]
    only_in: Mapping[str, tuple[str, ...]]


@dataclass(frozen=True)
class Aggregates:
    """Derives each aggregate of the context; `storage` is the candidate the pattern implies."""

    drafting: Drafting
    storage: str

    def aggregate(self, aggregate: Aggregate) -> CodeAggregate:
        """Return the aggregate's declarations, raising its data-boundary and storage Holes.

        Raises:
            NotDerivedError: an identity no id generator makes, event sourcing chosen, or a
                state field that bears the lifecycle field's name.
            ChoiceInvalidError: the data boundary names a field the projection lacks.
            SliceReturnedError: a Scenario contradicts the aggregate's lifecycle.
        """
        self.refuse_event_sourcing(aggregate)
        identity = self.identity(aggregate)
        projection = tuple(dict.fromkeys(f for e in aggregate.events for f in e.fields))
        boundary = self.boundary(aggregate, projection)
        member_fields = {f.field for m in boundary.members for f in m.fields}
        state = tuple(f for f in projection if f not in boundary.prune and f not in member_fields)
        if aggregate.lifecycle is not None and STATUS_FIELD in state:
            msg = f"{aggregate.name!r} has a state field {STATUS_FIELD!r}, its lifecycle's field"
            raise NotDerivedError(msg)
        lifecycle = copy_lifecycle(aggregate, self.drafting.board.model.slices, boundary.only_in)
        guard = None if lifecycle is None else lifecycle.rejection
        starting = self.drafting.starting_events(aggregate)
        commands = Commands(self.drafting, aggregate, guard)
        return CodeAggregate(
            name=aggregate.name,
            identity=identity,
            state=self.drafting.types.all_of(state),
            commands=tuple(commands.command(c) for c in aggregate.commands),
            events=tuple(
                CodeEvent(
                    e.name,
                    self.drafting.types.all_of(e.fields),
                    _evolve(e, _Projected(state, boundary.members, identity.field, starting)),
                )
                for e in aggregate.events
            ),
            lifecycle=lifecycle,
            members=boundary.members,
        )

    def identity(self, aggregate: Aggregate) -> Identity:
        """Return the identity, generated early, which is the one strategy derived yet."""
        name = aggregate.identity or ""
        if not any(name in event.id_generated for event in aggregate.events):
            msg = f"no event of {aggregate.name!r} marks {name!r} as generated"
            raise NotDerivedError(msg + "; any other identity strategy is not derived yet")
        id_type = self.drafting.types.of(name).type
        return Identity(name, id_type, IdentityStrategy.ID_GENERATOR, IdentityTiming.EARLY)

    def refuse_event_sourcing(self, aggregate: Aggregate) -> None:
        """Raise the storage Hole and refuse event sourcing, which the Code model cannot hold."""
        hole = Hole(
            element=aggregate.name,
            kind=HoleKind.STORAGE,
            options=(STATE_STORED, EVENT_SOURCED),
            candidate=self.storage,
            evidence=evidence(EvidenceKind.EVENT, (e.name for e in aggregate.events)),
        )
        judge = self.drafting.judge
        if choices.text(judge.choose(hole), hole) == EVENT_SOURCED and judge.settled(hole):
            msg = f"{aggregate.name!r} is event-sourced, which the Code model does not hold yet"
            raise NotDerivedError(msg)

    def boundary(self, aggregate: Aggregate, projection: tuple[str, ...]) -> _Boundary:
        """Raise the data-boundary Hole and return the boundary chosen."""
        candidate: Choice = {"prune": [], "members": [], "only_in": {}}
        hole = Hole(
            element=aggregate.name,
            kind=HoleKind.DATA_BOUNDARY,
            options=projection,
            candidate=candidate,
            evidence=evidence(EvidenceKind.EVENT, (e.name for e in aggregate.events)),
            inputs=projection,
        )
        chosen = choices.mapping(self.drafting.judge.choose(hole), hole)
        boundary = _Boundary(
            prune=choices.names(chosen.get("prune", []), hole),
            members=tuple(self.member(m, hole) for m in _items(chosen.get("members", []), hole)),
            only_in={
                state: choices.names(fields, hole)
                for state, fields in choices.mapping(chosen.get("only_in", {}), hole).items()
            },
        )
        _refuse_unheld(aggregate, boundary, projection)
        return boundary

    def member(self, choice: Choice, hole: Hole) -> MemberEntity:
        """Return one member entity a data-boundary choice declares, its fields typed."""
        member = choices.mapping(choice, hole)
        types = self.drafting.types
        return MemberEntity(
            name=choices.text(member["name"], hole),
            field=choices.text(member["field"], hole),
            identity=types.of(choices.text(member["identity"], hole)),
            attributes=types.all_of(choices.names(member.get("attributes", []), hole)),
        )


def _refuse_unheld(aggregate: Aggregate, boundary: _Boundary, projection: tuple[str, ...]) -> None:
    """Refuse a boundary that names a field no event carries, or prunes the aggregate's identity.

    The state holds its own identity: only an evolve that sets it marks the
    events that start an instance, which HAR-GATE-DMCOV reads (ADR-0078).
    """
    named = {*boundary.prune, *(f.field for m in boundary.members for f in m.fields)}
    if not named <= set(projection):
        msg = f"the data boundary of {aggregate.name!r} names {sorted(named - set(projection))},"
        raise ChoiceInvalidError(msg + " which no event of it carries")
    if aggregate.identity in boundary.prune:
        msg = f"the data boundary of {aggregate.name!r} prunes its identity {aggregate.identity!r}"
        raise ChoiceInvalidError(msg + ", which its state must hold")


def _items(choice: Choice, hole: Hole) -> list[Choice]:
    if not isinstance(choice, list):
        msg = f"the {hole.kind} of {hole.element!r} lists no members"
        raise ChoiceInvalidError(msg)
    return choice


@dataclass(frozen=True)
class _Projected:
    """What an event's evolve is written against: state, members, identity, starting events."""

    state: tuple[str, ...]
    members: tuple[MemberEntity, ...]
    identity: str
    starting: frozenset[str]


def _evolve(event: Event, projected: _Projected) -> dict[str, EvolveSource]:
    """Return each state field the event sets from its same-named field, and each member it adds."""
    evolve: dict[str, EvolveSource] = {
        f: f
        for f in projected.state
        if f in event.fields and (f != projected.identity or event.name in projected.starting)
    }
    for member in projected.members:
        if member.identity.field in event.fields:
            added = {f.field: f.field for f in member.fields if f.field in event.fields}
            evolve[member.field] = Add(added)
    return evolve
