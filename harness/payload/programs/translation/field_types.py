"""The type of every field name (ADR-0027 rows 1 and 4, ADR-0042): an id type or a value type.

One type per field name, spelled from the name: `roomId` is a `RoomId`,
`capacity` a `Capacity`. Whether that type is an id type or a value type is
row 4's reference kind. A field is an identity when it is an aggregate's or an
actor's identity field in any Context model of the repo, or one of the
context's acts-for names. A field named as an identity, its last word `Id`,
that no Context model identifies is a Hole: a member entity's local identity
or an owned value. A field a command binds from the Actor takes the type of
what it binds, so `bookedBy` from `staffMemberId` is a `StaffMemberId`.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.code_model import TypedField
from payload.programs.context_model import FromTheActor
from payload.programs.names import pascal, words
from payload.programs.translation.holes import EvidenceKind, Hole, HoleKind, evidence

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping

    from payload.programs.context_constraints.board import Board
    from payload.programs.context_model import Command, ContextModel, Event
    from payload.programs.translation.ledger import Judge

IDENTITY = "identity"
VALUE = "value"


@dataclass(frozen=True)
class FieldTypes:
    """Which field names an id type types, and which the Actor binds, to what."""

    identities: frozenset[str]
    bound: Mapping[str, str]

    def of(self, name: str) -> TypedField:
        """Return the field typed: by what it binds when bound, else by its own name."""
        return TypedField(name, pascal(self.bound.get(name, name)))

    def all_of(self, names: Iterable[str]) -> tuple[TypedField, ...]:
        """Return each field typed, in order."""
        return tuple(self.of(name) for name in names)

    def is_value(self, name: str) -> bool:
        """Whether a value type types the field: it is no identity and binds nothing."""
        return name not in self.identities and name not in self.bound

    def id_types(self, used: Iterable[str]) -> tuple[str, ...]:
        """Return the id type of every identity among `used`, sorted."""
        return tuple(sorted({pascal(name) for name in used if name in self.identities}))


def field_types(board: Board, judge: Judge) -> FieldTypes:
    """Return the context's field types, raising a local-identity Hole per unidentified id field."""
    model = board.model
    known = _known_identities(board)
    bound = _bound(model)
    chosen = {
        name
        for name in _unidentified(model, known | bound.keys())
        if judge.choose(_local_identity(model, name)) == IDENTITY
    }
    return FieldTypes(frozenset(known | chosen), bound)


def context_fields(model: ContextModel) -> tuple[str, ...]:
    """Return every field name the context's elements declare, once, in declaration order."""
    return tuple(dict.fromkeys(name for _owner, name in _declared(model)))


def _declared(model: ContextModel) -> Iterator[tuple[str, str]]:
    """Yield each declared field name with the element that declares it."""
    for command in _commands(model):
        yield from ((command.name, name) for name in command.fields)
    for event in _events(model):
        yield from ((event.name, name) for name in event.fields)
    for read_model in model.read_models:
        yield from ((read_model.name, name) for name in read_model.fields)
    for service in model.domain_services:
        yield from ((service.name, name) for name in (*service.inputs, *service.result))
    for consumed in model.consumed_events:
        yield from ((consumed.name, name) for name in consumed.fields)


def _commands(model: ContextModel) -> Iterator[Command]:
    yield from (c for a in model.aggregates for c in a.commands)
    yield from (c for s in model.external_systems for c in s.fulfils)


def _events(model: ContextModel) -> Iterator[Event]:
    yield from (e for a in model.aggregates for e in a.events)
    yield from (e for s in model.external_systems for e in s.triggers)
    yield from model.time_triggered_events


def _known_identities(board: Board) -> set[str]:
    model = board.model
    own = {
        *(a.identity for a in model.aggregates if a.identity is not None),
        *(a.identity for a in model.actors if a.identity is not None),
        *(name for a in model.actors for name in a.acts_for),
    }
    elsewhere = {
        name
        for other in board.others
        for name in (*other.aggregate_identities, *other.actor_identities)
    }
    return own | (elsewhere & set(context_fields(model)))


def _bound(model: ContextModel) -> dict[str, str]:
    return {
        name: mark.binds
        for command in _commands(model)
        for name, mark in command.marks.items()
        if isinstance(mark, FromTheActor)
    }


def _unidentified(model: ContextModel, typed: Iterable[str]) -> tuple[str, ...]:
    settled = set(typed)
    return tuple(
        name
        for name in context_fields(model)
        if name not in settled and words(name)[-1:] == ("Id",)
    )


def _local_identity(model: ContextModel, name: str) -> Hole:
    owners = (owner for owner, declared in _declared(model) if declared == name)
    return Hole(
        element=name,
        kind=HoleKind.LOCAL_IDENTITY,
        options=(IDENTITY, VALUE),
        candidate=IDENTITY,
        evidence=(*evidence(EvidenceKind.FIELD, [name]), *evidence(EvidenceKind.ELEMENT, owners)),
    )
