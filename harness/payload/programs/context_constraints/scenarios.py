"""Scenarios (ADR-0025, ADR-0026, ADR-0027, ADR-0084): shape, data and fixed readings.

A Scenario's shape is its Slice kind's: a command Slice's When issues that
command and its Then records the aggregate's events or refuses; a read model's
has no When and its Then is rows; a policy's has no When and its Then issues
the policy's command or nothing; a domain service's Given gives no event, its
When calls that service and its Then is a result. Every data key is a field
the element declares, a refusal's data excepted, since the Code model declares
the rejection's payload. A Then value the clock or the id generator produces,
or a created aggregate's identity, rests on a Given that fixes it. No command
sends a field that an event its Scenarios record marks as the id generator's:
the board would say both that the actor sends it and that the generator draws
it, and an id the actor provides carries no mark. Every event of an aggregate
carries the aggregate's identity field, and so does every command its
lifecycle allows past the initial state.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.context_constraints.board import (
    CONTEXT_PATH,
    SliceKind,
    slice_path,
)
from payload.programs.context_model import (
    BoardMark,
    ClockReads,
    CommandWhen,
    GivenEvent,
    Inputs,
    Issued,
    Recorded,
    Rejected,
    Result,
    Rows,
    ServiceWhen,
)
from payload.programs.model_constraints.violation import Violation

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping

    from payload.programs.context_constraints.board import Board
    from payload.programs.context_model import (
        Aggregate,
        Command,
        Data,
        DomainService,
        Mark,
        Scenario,
        Slice,
        Then,
    )

SHAPE = "scenario-shape"
UNDECLARED = "field-undeclared"
UNFIXED = "fixed-reading-missing"
IDENTITY_MISSING = "identity-missing"
SENT = "id-mark-sent"


@dataclass(frozen=True)
class SentMark:
    """A field a command sends that an event its Slice's Scenarios record marks generated."""

    slice: Slice
    reason: str


def scenario_constraints(board: Board) -> list[Violation]:
    """Return a violation per Scenario off its shape, data key undeclared or reading unfixed.

    Each field a command sends that its recorded events mark generated is one too.
    """
    return [
        *_identities(board),
        *(Violation(SENT, CONTEXT_PATH, found.reason) for found in sent_marks(board)),
        *(
            v
            for slice_ in board.model.slices
            for _rule, scenario in slice_.ruled_scenarios
            for v in _scenario(board, slice_, scenario)
        ),
    ]


def sent_marks(board: Board) -> list[SentMark]:
    """Return each field a command sends that an event its Scenarios record marks generated.

    The Translation runs this before it writes, as the storm's close does, and
    returns the command's Slice to its Storm on each (ADR-0084).
    """
    return [
        found
        for aggregate in board.model.aggregates
        for command in aggregate.commands
        for found in _sent(board, aggregate, command)
    ]


def _sent(board: Board, aggregate: Aggregate, command: Command) -> Iterator[SentMark]:
    recorded = board.recorded_by(command.name)
    for event in (e for e in aggregate.events if e.name in recorded):
        for field in (f for f in command.fields if f in event.id_generated):
            reason = (
                f"command {command.name!r} sends {field!r}, which {event.name!r} marks as the"
                " id generator's: does the actor send it, or the generator draw it?"
            )
            yield SentMark(board.slices_of(command.name)[0], reason)


def _identities(board: Board) -> Iterator[Violation]:
    for aggregate in board.model.aggregates:
        yield from _commands_without_identity(aggregate)
        for event in aggregate.events:
            if aggregate.identity and aggregate.identity not in event.fields:
                reason = (
                    f"event {event.name!r} of {aggregate.name!r} does not list"
                    f" the aggregate's identity field {aggregate.identity!r}"
                )
                yield Violation(IDENTITY_MISSING, CONTEXT_PATH, reason)


def _commands_without_identity(aggregate: Aggregate) -> Iterator[Violation]:
    """Yield each command a lifecycle allows past the initial state that lacks the identity.

    A command allowed in a later state targets an existing instance. Without a
    lifecycle the model does not say which commands do: a command without the
    identity field is read as creating the aggregate, and the fixed-reading
    check holds its Scenarios to that.
    """
    lifecycle, identity = aggregate.lifecycle, aggregate.identity
    if lifecycle is None or identity is None:
        return
    for command in aggregate.commands:
        later = [s for s in lifecycle.allowed_in.get(command.name, ()) if s != lifecycle.initial]
        if later and identity not in command.fields:
            reason = (
                f"command {command.name!r} of {aggregate.name!r} is allowed in {later[0]!r},"
                f" so targets an existing instance, but does not list {identity!r}"
            )
            yield Violation(IDENTITY_MISSING, CONTEXT_PATH, reason)


def _scenario(board: Board, slice_: Slice, scenario: Scenario) -> Iterator[Violation]:
    path = slice_path(slice_)
    for misfit in _misfits(board, slice_, scenario):
        yield Violation(SHAPE, path, f"Scenario {scenario.title!r} {misfit}")
    for element, keys, fields in _data(board, slice_, scenario):
        for key in keys:
            if key not in fields:
                reason = f"Scenario {scenario.title!r} gives {key!r}, not a field of {element}"
                yield Violation(UNDECLARED, path, reason)
    for unfixed in _unfixed(board, scenario):
        yield Violation(UNFIXED, path, f"Scenario {scenario.title!r} {unfixed}")


def _misfits(board: Board, slice_: Slice, scenario: Scenario) -> Iterator[str]:
    """Yield each way the Scenario's Given, When or Then misfits its Slice kind's shape."""
    kind = board.kind(slice_)
    if kind is SliceKind.COMMAND:
        yield from _command_misfits(board, slice_.name, scenario)
    elif kind is SliceKind.DOMAIN_SERVICE:
        yield from _service_misfits(slice_.name, scenario)
    elif kind is not None:
        if scenario.when is not None:
            yield f"has a When, which a {kind} Scenario never has"
        if kind is SliceKind.POLICY:
            yield from _policy_misfits(board, slice_.name, scenario.then)
        elif scenario.then is not None and not isinstance(scenario.then, Rows):
            yield "has a Then other than the read model's rows"


def _command_misfits(board: Board, name: str, scenario: Scenario) -> Iterator[str]:
    when, then = scenario.when, scenario.then
    if not (isinstance(when, CommandWhen) and when.command == name):
        yield f"does not issue the command {name!r} in its When"
    if isinstance(then, Recorded):
        aggregate = board.owners[name].name
        for outcome in then.events:
            owner = board.event_owners.get(outcome.event)
            if owner is None or owner.name != aggregate:
                yield f"records {outcome.event!r}, which is not an event of {aggregate!r}"
    elif then is not None and not isinstance(then, Rejected):
        yield "has a Then that neither records events nor refuses"


def _service_misfits(name: str, scenario: Scenario) -> Iterator[str]:
    """Yield each way the Scenario misfits a domain-service Slice's shape.

    Its Given is the service's inputs (ADR-0025): the service declares no port
    (ADR-0063), so an event in the Given reaches no test of it.
    """
    when, then = scenario.when, scenario.then
    for given in scenario.given:
        if isinstance(given, GivenEvent):
            yield (
                f"gives the event {given.event!r}, which a domain service never sees;"
                " what the service needs of it is one of its inputs"
            )
    if not (isinstance(when, ServiceWhen) and when.service == name):
        yield f"does not call the domain service {name!r} in its When"
    if then is not None and not isinstance(then, Result):
        yield "has a Then other than the service's result"


def _policy_misfits(board: Board, name: str, then: Then | None) -> Iterator[str]:
    if then is None:
        return
    issues = board.policies[name].issues
    if not isinstance(then, Issued):
        yield "has a Then other than the command the policy issues"
    elif then.command is not None and then.command != issues:
        yield f"issues {then.command!r}, but the policy issues {issues!r}"


type _Given = tuple[str, Iterable[str], Iterable[str]]
"""An element a Scenario gives data on, the keys it gives and the fields the element declares."""


def _data(board: Board, slice_: Slice, scenario: Scenario) -> Iterator[_Given]:
    service = _service(board, slice_.name)
    for given in scenario.given:
        if isinstance(given, GivenEvent) and given.event in board.events:
            yield f"event {given.event!r}", given.data, board.events[given.event].fields
        elif isinstance(given, Inputs) and service is not None:
            yield f"the inputs of {service.name!r}", given.data, service.inputs
    when = scenario.command_when
    for issuer in (scenario.reader, when.actor if when else None):
        if issuer is not None and issuer.name in board.actors:
            actor = board.actors[issuer.name]
            carried = (*((actor.identity,) if actor.identity else ()), *actor.acts_for)
            yield f"actor {actor.name!r}", issuer.data, carried
    if when is not None and when.command in board.commands:
        yield f"command {when.command!r}", when.data, board.commands[when.command].fields
    yield from _then_data(board, slice_.name, scenario.then)


def _then_data(board: Board, name: str, then: Then | None) -> Iterator[_Given]:
    service = _service(board, name)
    if isinstance(then, Recorded):
        for outcome in then.events:
            if outcome.event in board.events:
                fields = board.events[outcome.event].fields
                yield f"event {outcome.event!r}", outcome.data, fields
    elif isinstance(then, Issued) and then.command is not None and then.command in board.commands:
        yield f"command {then.command!r}", then.data, board.commands[then.command].fields
    elif isinstance(then, Rows) and name in board.read_models:
        fields = board.read_models[name].fields
        for row in then.rows:
            yield f"read model {name!r}", row, fields
    elif isinstance(then, Result) and service is not None:
        yield f"the result of {service.name!r}", then.data, service.result


def _service(board: Board, name: str) -> DomainService | None:
    return next((s for s in board.model.domain_services if s.name == name), None)


def _unfixed(board: Board, scenario: Scenario) -> Iterator[str]:
    """Yield each Then value the clock or id generator produces that no Given fixes.

    An id or an instant is text, so a value with attributes carries no mark.
    A marked id the When's command sends is `id-mark-sent`'s, not this check's.
    """
    ids = set(scenario.next_ids)
    clock = any(isinstance(given, ClockReads) for given in scenario.given)
    for element, data, marks in _marked_then(board, scenario):
        for field, value in data.items():
            mark = marks.get(field) if isinstance(value, str) else None
            if mark is BoardMark.ID_GENERATOR and value not in ids:
                yield f"expects {value!r} in {field!r} of {element}; no Given fixes the next ids"
            elif mark is BoardMark.CLOCK and not clock:
                yield f"expects {value!r} in {field!r} of {element}; no Given fixes the clock"


def _marked_then(
    board: Board, scenario: Scenario
) -> Iterator[tuple[str, Data, Mapping[str, Mark]]]:
    """Yield each element of the Then with its data and the marks that bind its values.

    The identity field of an aggregate the When creates is marked as the id
    generator's: a command that does not carry its aggregate's identity creates it.
    """
    then = scenario.then
    if isinstance(then, Recorded):
        created = _created_identity(board, scenario)
        for outcome in then.events:
            known = board.events.get(outcome.event)
            marks = dict(known.event.marks) if known and known.event else {}
            if created is not None:
                marks.setdefault(created, BoardMark.ID_GENERATOR)
            yield f"event {outcome.event!r}", outcome.data, marks
    elif isinstance(then, Issued) and then.command is not None and then.command in board.commands:
        command = board.commands[then.command]
        yield f"command {command.name!r}", then.data, command.marks


def _created_identity(board: Board, scenario: Scenario) -> str | None:
    when = scenario.command_when
    if when is None or when.command not in board.owners:
        return None
    identity = board.owners[when.command].identity
    fields = board.commands[when.command].fields
    return identity if identity is not None and identity not in fields else None
