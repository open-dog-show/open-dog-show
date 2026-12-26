"""What the schema admits and no Emitter renders yet, refused by name before anything is planned.

The Code model's schema holds every construct the walking skeleton needs, and
the TypeScript Emitter renders each in the form the reference model uses it,
and only that form, which leaves the shapes this module names refused:
validating value types on a text, integer, decimal, boolean or date base, a
date checked for its written form and its day and declaring no range, value
types with attributes and their equality functions, actors with what they act
for, creating and target commands with their rejections and fields bound from
the Actor, an aggregate's lifecycle, member entities an event adds, a Decision
model over the events of its context's one log, its own aggregate's and
others', with another aggregate's lifecycle read through its moves-to
(ADR-0081), an Existence check whose rejection
carries no command field but the one it loads by (ADR-0078), a
domain service and the commands that call it, a policy that issues the command
an external system fulfils, with or without a condition, and a read model its
readers query, projected from declared mappings and its projection Fill: a
source that sets every field adds or replaces the row its key names, one that
sets it and only some others updates those on it, and the Fill then takes the
event and the rows the key fields it carries select (ADR-0080), and a list
value type with no validate region as a domain service's input or result or
as an attribute of a value type (ADR-0087). A construct
the Emitter would silently drop would generate a shell that compiles and means
something else, so `generate` refuses each one by name, as the Draft refuses
what it does not derive. An entry leaves this list in the ticket that renders
it.
"""

from typing import TYPE_CHECKING

from payload.programs.code_model import (
    ID_GENERATOR_PORT,
    Add,
    IdentityStrategy,
    Literal,
    PortKind,
    Primitive,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

    from payload.programs.code_model import (
        CodeAggregate,
        CodeCommand,
        CodeModel,
        Constraints,
        Policy,
        ReadModel,
    )

# The base primitives a value type's constructor checks. A date is checked for its written
# form, `YYYY-MM-DD`, and for a day the calendar has; a timestamp needs a reading of the
# clock's format, which no Emitter writes yet.
EMITTED_BASES = frozenset(
    {Primitive.TEXT, Primitive.INTEGER, Primitive.DECIMAL, Primitive.BOOLEAN, Primitive.DATE}
)


class UnemittedConstructError(Exception):
    """A Code-model construct no Emitter renders yet; the message names each one and where."""


def refuse_unemitted(model: CodeModel) -> None:
    """Raise UnemittedConstructError naming every construct of `model` no Emitter renders yet."""
    found = unemitted(model)
    if found:
        raise UnemittedConstructError("\n".join(found))


def unemitted(model: CodeModel) -> list[str]:
    """Return a line per construct of `model` no Emitter renders yet, in the model's order."""
    return [
        f"{where} has {construct}, which the generator does not emit yet"
        for where, construct in (*_context(model), *_aggregates(model), *_lists(model))
    ]


def _context(model: CodeModel) -> Iterator[tuple[str, str]]:
    yield from _value_types(model)
    for port in model.ports:
        if port.kind is PortKind.CONTROLLING and port.name != ID_GENERATOR_PORT:
            yield f"port {port.name!r}", "a controlling port other than the id generator"
    for read_model in model.read_models:
        yield from _read_model(read_model)
    recording = frozenset(p.name for p in model.ports if p.kind is PortKind.RECORDING)
    for policy in model.policies:
        yield from _policy(policy, recording)


def _value_types(model: CodeModel) -> Iterator[tuple[str, str]]:
    for value_type in model.value_types:
        where = f"value type {value_type.name!r}"
        if value_type.list_of is not None and value_type.validate is not None:
            yield where, "a validate region over its items"
        elif value_type.base is None and value_type.validate is not None:
            yield where, "a validate region over its attributes"
        elif value_type.base is not None and value_type.base not in EMITTED_BASES:
            yield where, f"the base {value_type.base.value}"
        elif value_type.base is Primitive.DATE and _bounded(value_type.constraints):
            yield where, "a minimum or a maximum on its date"


# The elements whose typed fields a list is rendered in (ADR-0087).
RENDERED_LISTS = frozenset({"domain service", "value type"})


def _lists(model: CodeModel) -> Iterator[tuple[str, str]]:
    """A field that holds a list, itself or in its value type, anywhere but a domain service.

    A domain service's inputs and result and a value type's attributes are
    rendered as lists; every other typed field waits for the ticket that
    renders a list there (ADR-0087).
    """
    holding = model.holding_lists()
    for element in model.typed_fields():
        if element.kind in RENDERED_LISTS:
            continue
        for field in element.fields:
            if field.type in holding:
                yield f"field {field.field!r} of {element.where}", "a list"


def _bounded(constraints: Constraints | None) -> bool:
    """Whether a minimum or a maximum is declared: JSON Schema's and the checks' are numeric."""
    return constraints is not None and (
        constraints.minimum is not None or constraints.maximum is not None
    )


def _read_model(read_model: ReadModel) -> Iterator[tuple[str, str]]:
    """A read model only a policy could consult, a source short of its key, or a row nothing fills.

    A source's mapping applies to the one row its key names, so a source that
    carries only part of the key maps nothing beside it: the rows those fields
    select are its projection Fill's alone (ADR-0080), and on a read model
    without one it is refused. A source that maps only the key sets nothing: it
    is there only for the read model's projection Fill to take its event (#390),
    so on a read model without one it would compile and do nothing. Without
    one, too, a read model no source sets every field of would never list a
    row, since an update adds none.
    """
    where = f"read model {read_model.name!r}"
    if not read_model.readers:
        yield where, "no reader"
    key = frozenset(read_model.key)
    for source in read_model.sources:
        mapped = frozenset(source.mapping)
        if key <= mapped:
            continue
        if not mapped <= key:
            yield (
                where,
                f"a source, {source.event!r}, that maps part of its key beside other fields",
            )
        elif read_model.project is None:
            yield (
                where,
                f"a source, {source.event!r}, that maps part of its key, and no Fill to take it",
            )
    if read_model.project is None:
        yield from ((where, construct) for construct in _unfilled_rows(read_model))


def _unfilled_rows(read_model: ReadModel) -> Iterator[str]:
    """A source that sets nothing, or no source to add a row: a key that is every field sets all."""
    key = frozenset(read_model.key)
    fields = frozenset(f.field for f in read_model.fields)
    for source in read_model.sources:
        if frozenset(source.mapping) == key < fields:
            yield f"a source, {source.event!r}, that maps only its key, and no Fill to take it"
    if all(frozenset(source.mapping) != fields for source in read_model.sources):
        yield "no source that sets every field, and no Fill to add a row"


def _policy(policy: Policy, recording: frozenset[str]) -> Iterator[tuple[str, str]]:
    """A policy that consults a read model, or issues anything but an outgoing port's command.

    The Emitter renders a policy's handler as a call of the outgoing port; one
    issuing an aggregate's command would need that command's handler behind it,
    and one consulting a read model would need the rows passed in, which no
    Emitter writes yet.
    """
    where = f"policy {policy.name!r}"
    if policy.consults is not None:
        yield where, "a read model it consults"
    if policy.issues not in recording:
        yield where, "an aggregate's command to issue"


def _aggregates(model: CodeModel) -> Iterator[tuple[str, str]]:
    for aggregate in model.aggregates:
        yield from _aggregate(aggregate)
        for command in aggregate.commands:
            yield from _command(command)


def _aggregate(aggregate: CodeAggregate) -> Iterator[tuple[str, str]]:
    where = f"aggregate {aggregate.name!r}"
    if aggregate.identity.strategy is not IdentityStrategy.ID_GENERATOR:
        yield where, "a provided identity"
    if aggregate.lifecycle is not None and aggregate.lifecycle.only_in:
        yield where, "fields that exist only in a lifecycle state"
    for event in aggregate.events:
        if any(isinstance(source, Literal) for source in event.evolve.values()):
            yield f"event {event.name!r}", "a literal in its evolve"


def _command(command: CodeCommand) -> Iterator[tuple[str, str]]:
    where = f"command {command.name!r}"
    if not command.actors:
        yield where, "no actor"
    yield from ((where, construct) for construct in _existence_checks(command))
    yield from ((where, construct) for construct in _decision_model(command))


def _existence_checks(command: CodeCommand) -> Iterator[str]:
    """An Existence check whose rejection carries a command field other than the one it loads by.

    The handler builds the check's rejection from the field it loads by alone.
    A check on the command's own aggregate, or a rejection field the command
    does not carry, is a model the model check refuses (HAR-GATE-MODEL), not a
    construct waiting for its Emitter.
    """
    rejections = {rejection.name: rejection for rejection in command.rejections}
    for check in command.existence_checks:
        rejection = rejections.get(check.rejection)
        carried = () if rejection is None else rejection.fields
        loaded = next((f for f in command.fields if f.field == check.field), None)
        for extra in (f for f in carried if f in command.fields and f != loaded):
            yield (
                f"an Existence check on {check.field!r} whose rejection"
                f" {check.rejection!r} carries {extra.field!r}"
            )


def _decision_model(command: CodeCommand) -> Iterator[str]:
    """A Decision model whose evolve sets a literal or adds a member.

    Such a source is a filler's choice in a decision-key Hole, which the
    Emitter does not render: the only literal a Decision model holds is the
    state another aggregate's lifecycle moves to, which `lifecycles` declares
    and the Emitter derives from moves-to (ADR-0081).
    """
    model = command.decision_model
    if model is None:
        return
    sources = [source for event in model.events for source in event.evolve.values()]
    if any(isinstance(source, Literal | Add) for source in sources):
        yield "a Decision model whose evolve sets a literal or adds a member"
