"""The views of a repository's Contract test: the cases every half runs, and the fake's half.

The Contract is derived from the aggregate its repository loads and saves
(ADR-0021). Its examples are the event that starts an instance, the one whose
evolve sets the identity, spelled three ways: `first`, an instance; `rival`,
the same instance with every other value changed; and `second`, another
instance. A state is the starting event through the generated evolve.

A value comes from the Storm's Scenarios wherever they give its type one, so
a real adapter that stores a field in a typed column is given values the type
admits: the first example takes the first value the Scenarios give the type,
in file order, and another example the next, the values repeating when the
Scenarios give fewer. Only recorded events are read, never a command's input,
which a validation Scenario fills with a value the type refuses. Repeating a
value loses no case its proof: each also asserts a version or the outbox's
length, so a stale save stored, or an event leaked, still shows. An id type,
which declares no constraint, and a type no Scenario event carries take a
placeholder: the type's name and the example's number.

A Decision model's conditional save is staged once per event it reads, and
explicitly, never by interleaving two calls: read under a key, save one
instance on that reading, then save another instance on the same, now stale,
reading (ADR-0064). The two instances' events agree on every field the key
reads and differ on the rest. An event of another aggregate is staged through
that aggregate's repository on the same store, which the Contract is then
also opened with: read under the key, save the other aggregate's event, then
save an instance on the now stale reading, which is the conflict and saves
nothing (ADR-0081). An event that does not start its aggregate is saved on an
instance its starting event started before the read.
"""

import json
from datetime import date, timedelta
from typing import TYPE_CHECKING

from payload.programs.code_model import Primitive
from payload.programs.context_model import GivenEvent, Recorded
from payload.programs.generator.contract_cases import (
    ContractCase,
    case_title,
    conditional_title,
    contract_title,
    decision_events,
)
from payload.programs.generator.plan import FileKind
from payload.programs.names import kebab, pascal
from payload.programs.typescript.application import repository
from payload.programs.typescript.domain import read_aggregates
from payload.programs.typescript.primitives import base_of, literal, ts_object

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

    from payload.programs.code_model import CodeAggregate, CodeEvent, CodeModel, DecisionEvent
    from payload.programs.context_model import Data, Datum, Scenario, Slice
    from payload.programs.typescript.rendering import Rendering, View

# The example numbers: the first instance's values, and every other example's.
FIRST = 1
OTHER = 2
# The day a date's placeholder counts its number from.
PLACEHOLDER_YEAR = date(2026, 1, 1)


class UnrenderableContractError(Exception):
    """A repository whose Contract test cannot be spelled; names the aggregate and what it lacks."""


def placeholder(model: CodeModel, type_name: str, number: int) -> str:
    """Return the placeholder literal `number` of a field of `type_name`, as its raw type.

    Text is the type's name and the number, a number is the number, a boolean
    is true for the first and false for any other, a date is that day of 2026
    counted from the first of January, and a value with attributes is each
    attribute's placeholder.
    """
    value_type = model.value_type(type_name)
    if value_type is not None and value_type.attributes:
        attributes = value_type.attributes
        return ts_object((a.field, placeholder(model, a.type, number)) for a in attributes)
    return _primitive_placeholder(base_of(model, type_name), type_name, number)


def _primitive_placeholder(base: Primitive, type_name: str, number: int) -> str:
    if base is Primitive.TEXT:
        return json.dumps(f"{kebab(type_name)}-{number}")
    if base is Primitive.BOOLEAN:
        return "true" if number == FIRST else "false"
    if base is Primitive.DATE:
        return json.dumps((PLACEHOLDER_YEAR + timedelta(days=number - 1)).isoformat())
    return str(number)


def _events_of(scenario: Scenario) -> Iterator[tuple[str, Data]]:
    """Yield each event a Scenario's Given and Then name, with its data, in order."""
    for given in scenario.given:
        if isinstance(given, GivenEvent):
            yield given.event, given.data
    if isinstance(scenario.then, Recorded):
        for outcome in scenario.then.events:
            yield outcome.event, outcome.data


def _typed_values(model: CodeModel, slices: Sequence[Slice]) -> Iterator[tuple[str, Datum]]:
    """Yield each value the Scenarios' events give a field, with the field's type, in file order."""
    types = {
        event.name: {f.field: f.type for f in event.fields}
        for aggregate in model.aggregates
        for event in aggregate.events
    }
    for slice_ in slices:
        for _rule, scenario in slice_.ruled_scenarios:
            for event, data in _events_of(scenario):
                fields = types.get(event, {})
                yield from ((fields[f], value) for f, value in data.items() if f in fields)


def scenario_values(model: CodeModel, slices: Sequence[Slice]) -> dict[str, list[Datum]]:
    """Return, per value type, every value the Scenarios' events give a field of it, once, in order.

    An id type is left out: it declares no constraint, so a placeholder serves.
    """
    values: dict[str, list[Datum]] = {}
    for type_name, value in _typed_values(model, slices):
        found = values.setdefault(type_name, [])
        if model.value_type(type_name) is not None and value not in found:
            found.append(value)
    return {type_name: found for type_name, found in values.items() if found}


def nth_value(given: Sequence[Datum], number: int) -> Datum | None:
    """Return example `number`'s value of those given, repeating them in turn; None if none."""
    return given[(number - 1) % len(given)] if given else None


def starting_event(root: CodeAggregate) -> CodeEvent:
    """Return the first event of `root` that starts an instance: its evolve sets the identity.

    Raises:
        UnrenderableContractError: no event of `root` starts an instance, so
            its repository can never hold one.
    """
    for event in root.events:
        if root.identity.field in event.evolve:
            return event
    msg = f"aggregate {root.name!r}: no event sets {root.identity.field!r}, so none starts one"
    raise UnrenderableContractError(msg)


class _Examples:
    """Spells one aggregate's example events, each field the example's value of its type."""

    def __init__(self, rendering: Rendering, root: CodeAggregate) -> None:
        self.model = rendering.model
        self.root = root
        self.values = scenario_values(self.model, rendering.inputs.generation.context_model.slices)

    def value(self, type_name: str, number: int) -> str:
        """Return the literal of value `number` of `type_name`: a Scenario's, else a placeholder."""
        chosen = nth_value(self.values.get(type_name, []), number)
        if chosen is None:
            return placeholder(self.model, type_name, number)
        return literal(self.model, type_name, chosen)

    def event(self, event: CodeEvent, number: int, kept: Mapping[str, int] | None = None) -> str:
        """Return `event` as a literal, each field value `number` unless `kept` names it."""
        numbers = kept or {}
        values = [
            (field.field, self.value(field.type, numbers.get(field.field, number)))
            for field in event.fields
        ]
        return ts_object([("type", json.dumps(pascal(event.name))), *values])

    def identity(self, number: int) -> str:
        """Return the identity of example `number`, as the raw string its id type is built from."""
        return self.value(self.root.identity.type, number)

    def actor(self) -> str:
        """Return the Input-record form of the first declared actor, every field the first example.

        Raises:
            UnrenderableContractError: the context declares no actor, so no
                persistence operation can be given one.
        """
        if not self.model.actors:
            msg = f"aggregate {self.root.name!r}: the context declares no actor to persist as"
            raise UnrenderableContractError(msg)
        actor = self.model.actors[0]
        fields = (actor.identity, *actor.acts_for)
        values = [(f.field, self.value(f.type, FIRST)) for f in fields]
        return ts_object([("actor", json.dumps(actor.name)), *values])

    def decision_model(self, command: str, read: DecisionEvent) -> dict[str, object]:
        """Return a conditional save on one event of `root` a Decision model reads.

        It holds the key, and two instances' events under it: `held` is the
        first instance's event; `contested` is another instance's, agreeing
        with it on every field the key reads.
        """
        event = next(e for e in self.root.events if e.name == read.event)
        identity = self.root.identity.field
        kept = dict.fromkeys(read.key, FIRST)
        return {
            "name": command,
            "title": conditional_title(command, read.event),
            "key": self.key(event, read),
            "held": self.event(event, FIRST),
            "contested": self.event(event, OTHER, {**kept, identity: OTHER}),
            "other": None,
        }

    def key(self, event: CodeEvent, read: DecisionEvent) -> str:
        """Return the key a read of `event` selects the first example's by, as a literal."""
        types = {f.field: f.type for f in event.fields}
        return ts_object(
            (command_field, self.value(types[f], FIRST)) for f, command_field in read.key.items()
        )

    def landed(self, command: str, read: DecisionEvent) -> dict[str, object]:
        """Return a conditional save on one event of this other aggregate a Decision model reads.

        `landed` is the event, the first example's, saved through this
        aggregate's repository between the read and the save; `started` is the
        event that started its instance before the read, None when `landed`
        starts it itself.
        """
        event = next(e for e in self.root.events if e.name == read.event)
        started = None
        if event.name not in self.root.starting_events:
            started = self.event(starting_event(self.root), FIRST)
        evolve = f"evolve{pascal(self.root.name)}"
        started_state = f"{evolve}(undefined, started)"
        before = "undefined" if started is None else started_state
        return {
            "name": command,
            "title": conditional_title(command, read.event),
            "key": self.key(event, read),
            "other": {
                "repository": repository(self.root.name),
                "event": f"{pascal(self.root.name)}Event",
                "started": started,
                "started_state": started_state,
                "landed": self.event(event, FIRST),
                "state": f"{evolve}({before}, landed)",
                "version": 0 if started is None else 1,
            },
        }


def repository_contract(element: str, rendering: Rendering) -> View:
    """The cases every half of an aggregate's repository Contract runs, and the failed save.

    `others` are the aggregates whose events a Decision model of it reads: the
    Contract is opened with each one's repository too, on the same store.
    """
    root = rendering.aggregate(element)
    examples = _Examples(rendering, root)
    others = read_aggregates(rendering.model, root)
    owners = {event.name: other for other in others.values() for event in other.events}
    start = starting_event(root)
    identity = root.identity.field
    return {
        "root": root,
        "title": contract_title(root.name),
        "cases": {case.name.lower(): case_title(case) for case in ContractCase},
        "actor": examples.actor(),
        "first": examples.event(start, FIRST),
        "rival": examples.event(start, OTHER, {identity: FIRST}),
        "second": examples.event(start, OTHER),
        "first_id": examples.identity(FIRST),
        "second_id": examples.identity(OTHER),
        "decision_models": [
            _Examples(rendering, owners[read.event]).landed(command.name, read)
            if read.event in owners
            else examples.decision_model(command.name, read)
            for command, read in decision_events(root)
        ],
        "others": [
            {
                "repository": repository(name),
                "port": f"{pascal(name)}Repository",
                "evolve": f"evolve{pascal(name)}",
                "event": f"{pascal(name)}Event",
                "imports": {
                    "aggregate": rendering.imports(FileKind.AGGREGATE, name),
                    "repository_port": rendering.imports(FileKind.REPOSITORY_PORT, name),
                },
            }
            for name in others
        ],
        "imports": {
            "actor_input": rendering.imports(FileKind.ACTOR_INPUT),
            "aggregate": rendering.imports(FileKind.AGGREGATE, element),
            "repository_port": rendering.imports(FileKind.REPOSITORY_PORT, element),
            "value_types": rendering.imports(FileKind.VALUE_TYPES),
        },
    }


def fake_contract_tests(element: str, rendering: Rendering) -> View:
    """The fake's half of a repository's Contract: every shared case, over fresh fakes.

    The fakes of the aggregates its Decision models read share its event log.
    """
    root = rendering.aggregate(element)
    return {
        "root": root,
        "others": [
            {
                "repository": repository(name),
                "fake": f"InMemory{pascal(name)}Repository",
                "path": rendering.imports(FileKind.REPOSITORY_FAKE, name),
            }
            for name in read_aggregates(rendering.model, root)
        ],
        "imports": {
            "contract": rendering.imports(FileKind.REPOSITORY_CONTRACT, element),
            "event_log": rendering.imports(FileKind.EVENT_LOG_FAKE, rendering.model.context),
            "fake": rendering.imports(FileKind.REPOSITORY_FAKE, element),
        },
    }
