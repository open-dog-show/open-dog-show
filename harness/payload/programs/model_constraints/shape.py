"""The Code model's shape: what ADR-0024's constraints and ADR-0042's Actor mark demand.

Every state field is set by some event, every member entity has an id type
for its local identity and every member an event adds has each of its fields
set, every lifecycle state is reachable
from the initial one, every command is allowed in some state, every read-model
field traces to an event field, a field bound from the Actor names what
every allowed actor carries, and a field drawn from the id generator is drawn
by a command that holds the id generator port, typed by an id type and not
bound from the Actor as well (ADR-0084). A list value type holds no list
directly: a level of nesting goes through a named attribute (ADR-0087).
"""

from typing import TYPE_CHECKING

from payload.programs.code_model import CONTEXT_PATH, ID_GENERATOR_PORT, Add, aggregate_path
from payload.programs.model_constraints.violation import Violation

if TYPE_CHECKING:
    from collections.abc import Iterator

    from payload.programs.code_model import CodeAggregate, CodeCommand, CodeModel, Lifecycle

STATE_UNSET = "state-field-unset"
MEMBER_FIELD_UNSET = "member-field-unset"
MEMBER_IDENTITY_NOT_AN_ID = "member-identity-not-an-id-type"
UNREACHABLE = "lifecycle-state-unreachable"
ALLOWED_NOWHERE = "command-allowed-nowhere"
UNTRACED = "read-model-field-untraced"
NOT_CARRIED = "actor-binding-not-carried"
DRAWN_UNWIRED = "drawn-field-unwired"
LIST_OF_LIST = "list-of-list"
RULES = (
    STATE_UNSET,
    MEMBER_IDENTITY_NOT_AN_ID,
    MEMBER_FIELD_UNSET,
    UNREACHABLE,
    ALLOWED_NOWHERE,
    UNTRACED,
    NOT_CARRIED,
    DRAWN_UNWIRED,
    LIST_OF_LIST,
)
"""The tool rule of every shape check, in the order `shape` yields them."""


def shape(code: CodeModel) -> list[Violation]:
    """Return a violation per state field, state, command, read-model field, binding, list amiss."""
    return [
        *(v for aggregate in code.aggregates for v in _aggregate(code, aggregate)),
        *_untraced(code),
        *_lists_of_lists(code),
    ]


def _lists_of_lists(code: CodeModel) -> Iterator[Violation]:
    """Yield each list value type whose items are a list: the inner level would carry no name."""
    lists = {value.name for value in code.value_types if value.list_of is not None}
    for value in code.value_types:
        if value.list_of in lists:
            reason = (
                f"list value type {value.name!r} holds the list {value.list_of!r} directly;"
                " nest it through a named attribute of a value type"
            )
            yield Violation(LIST_OF_LIST, CONTEXT_PATH, reason)


def _aggregate(code: CodeModel, aggregate: CodeAggregate) -> Iterator[Violation]:
    yield from _unset(aggregate)
    yield from _member_identities(code, aggregate)
    yield from _member_fields_unset(aggregate)
    if aggregate.lifecycle is not None:
        yield from _unreachable(aggregate, aggregate.lifecycle)
        yield from _allowed_nowhere(aggregate, aggregate.lifecycle)
    for command in aggregate.commands:
        yield from _not_carried(code, aggregate, command)
        yield from _drawn_unwired(code, aggregate, command)


def _unset(aggregate: CodeAggregate) -> Iterator[Violation]:
    set_ = {field for event in aggregate.events for field in event.evolve}
    for field in aggregate.state:
        if field.field not in set_:
            reason = (
                f"state field {field.field!r} of {aggregate.name!r} is set by no event's evolve"
            )
            yield Violation(STATE_UNSET, aggregate_path(aggregate.name), reason)


def _member_identities(code: CodeModel, aggregate: CodeAggregate) -> Iterator[Violation]:
    """Yield each member entity whose local identity a value type types (ADR-0058).

    A type nothing declares is the name check's, not this one's.
    """
    values = {value.name for value in code.value_types}
    for member in aggregate.members:
        identity = member.identity
        if identity.type in values:
            reason = (
                f"member entity {member.name!r} of {aggregate.name!r} has its identity"
                f" {identity.field!r} typed by the value type {identity.type!r}, not an id type"
            )
            yield Violation(MEMBER_IDENTITY_NOT_AN_ID, aggregate_path(aggregate.name), reason)


def _member_fields_unset(aggregate: CodeAggregate) -> Iterator[Violation]:
    """Yield each field of a member that an event adds without setting it.

    A field that holds no member is the name check's, not this one's.
    """
    members = {member.field: member for member in aggregate.members}
    for event in aggregate.events:
        for field, source in event.evolve.items():
            if not isinstance(source, Add) or field not in members:
                continue
            member = members[field]
            for unset in (f.field for f in member.fields if f.field not in source.fields):
                reason = (
                    f"event {event.name!r} adds a {member.name!r} to {field!r}"
                    f" without setting its {unset!r}"
                )
                yield Violation(MEMBER_FIELD_UNSET, aggregate_path(aggregate.name), reason)


def _unreachable(aggregate: CodeAggregate, lifecycle: Lifecycle) -> Iterator[Violation]:
    """Yield each state that is neither the initial one nor where some event moves it.

    The Code model does not say which events a command records, so a state is
    taken as reachable once some event moves to it, whatever allows that event.
    """
    reached = {lifecycle.initial, *lifecycle.moves_to.values()}
    for state in lifecycle.states:
        if state not in reached:
            reason = (
                f"state {state!r} of {aggregate.name!r} is not initial and no event moves to it"
            )
            yield Violation(UNREACHABLE, aggregate_path(aggregate.name), reason)


def _allowed_nowhere(aggregate: CodeAggregate, lifecycle: Lifecycle) -> Iterator[Violation]:
    for command in aggregate.commands:
        if not lifecycle.allowed_in.get(command.name):
            reason = f"command {command.name!r} of {aggregate.name!r} is allowed in no state"
            yield Violation(ALLOWED_NOWHERE, aggregate_path(aggregate.name), reason)


def _not_carried(
    code: CodeModel, aggregate: CodeAggregate, command: CodeCommand
) -> Iterator[Violation]:
    """Yield each binding to a name some allowed actor does not carry, or with no actor at all.

    An actor nothing declares is the name check's, not this one's.
    """
    carries = {actor.name: actor.carries for actor in code.actors}
    for field, bound in command.from_actor.items():
        lacking = [a for a in command.actors if a in carries and bound not in carries[a]]
        binds = f"command {command.name!r} binds {field!r} from the Actor's {bound!r}"
        if not command.actors:
            reason = f"{binds}, but the command has no actor"
        elif lacking:
            reason = f"{binds}, which {', '.join(repr(a) for a in lacking)} does not carry"
        else:
            continue
        yield Violation(NOT_CARRIED, aggregate_path(aggregate.name), reason)


def _drawn_unwired(
    code: CodeModel, aggregate: CodeAggregate, command: CodeCommand
) -> Iterator[Violation]:
    """Yield each drawn field the handler cannot draw: no port, no id type, or bound as well.

    One violation per field, its first breach in that order. A field no field
    of the command declares is the name check's, not this one's.
    """
    types = {f.field: f.type for f in command.fields}
    for field in command.from_id_generator:
        draws = f"command {command.name!r} draws {field!r} from the id generator"
        if ID_GENERATOR_PORT not in command.ports:
            reason = f"{draws} but has no {ID_GENERATOR_PORT!r} port"
        elif field in types and types[field] not in code.id_types:
            reason = f"{draws}, but {types[field]!r} types it, which is no id type"
        elif field in command.from_actor:
            reason = f"{draws}, but also binds it from the Actor"
        else:
            continue
        yield Violation(DRAWN_UNWIRED, aggregate_path(aggregate.name), reason)


def _untraced(code: CodeModel) -> Iterator[Violation]:
    for read_model in code.read_models:
        mapped = {field for source in read_model.sources for field in source.mapping}
        for field in read_model.fields:
            if field.field not in mapped:
                reason = (
                    f"field {field.field!r} of read model {read_model.name!r}"
                    " is mapped from no source event's field"
                )
                yield Violation(UNTRACED, CONTEXT_PATH, reason)
