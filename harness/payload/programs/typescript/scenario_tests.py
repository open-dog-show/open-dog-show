"""The views of a Slice's Scenario tests: one Vitest test per Scenario, through the real shell.

Each test reports itself skipped while, and only while, the Fill file of any
region serving its Slice still equals the generator's scaffold, checked against
the scaffold hash the Region manifest records (ADR-0033, ADR-0043), so a signed
but unfilled Slice leaves the suite green and a filler cannot skip a Scenario
by throwing. Before the run that finds which regions serve the Slice, the list
is empty and the tests never skip, which is what lets that run execute them. A
Slice no region serves is generated in full, and its tests never skip.

A Scenario's Given is the oracle's input, written as plain data and never built
through a Fill, and its Then is compared structurally with what the shell
returns (HAR-GEN-PLAINEVT). Each Slice kind has its shape (ADR-0025):
- a command's Given events reach the repository fake, applied by the generated
  evolve, each an Existence check reads reaching the fake of the aggregate the
  check loads (ADR-0078), and each of another aggregate its Decision model reads
  reaching that aggregate's fake, which the handler is not given: every fake is
  on the test's one event log, as the context's repositories are on its one log
  (ADR-0081), the command's aggregate's Given first and then each other's, so
  a Decision model folds each aggregate's events in the Given's order, not the
  order between two aggregates' events; the id generator's fake answers the next ids its
  Given fixes, or, where it fixes none, one id its Then never shows (#369); its
  When is the Input record in its primitives; its Then is the events recorded,
  or the rejection named by its reason, with its data, the not-authorised one
  naming the When's actor;
- a domain service's Given is its inputs and its Then its result;
- a policy's Given events are fed to the policy in order, and its Then is what
  the recording fake of its outgoing port was asked to fulfil, or nothing;
- a read model's Given events reach its store through the generated
  projection, its reader queries it, and its Then is the rows.

The repository fake and the read model's store record the Actor each
persistence operation received, and every command and read-model test expects
the operations the shell calls on the way to its Then, each given the When's
actor or the reader unchanged: the Actor's opaque trip to persistence (ADR-0042).
"""

import itertools
import json
from dataclasses import replace
from typing import TYPE_CHECKING

from payload.programs.context_model import (
    CommandWhen,
    GivenEvent,
    Inputs,
    Issued,
    Recorded,
    Rejected,
    Result,
    Rows,
)
from payload.programs.generator.plan import FileKind
from payload.programs.names import camel, pascal
from payload.programs.typescript.application import repository
from payload.programs.typescript.domain import command_fields, read_aggregates
from payload.programs.typescript.layout import fill_path, relative_path
from payload.programs.typescript.primitives import literal, raw_type, ts_object

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

    from payload.programs.code_model import (
        CodeAggregate,
        CodeCommand,
        CodeModel,
        DomainService,
        ReadModel,
        TypedField,
    )
    from payload.programs.context_model import Data, Issuer, Scenario, Slice
    from payload.programs.typescript.rendering import Rendering, View


# The Input gate's two rejections: a Then that names one reaches no persistence.
INVALID_INPUT = "InvalidInput"
NOT_AUTHORISED = "NotAuthorised"
# A Scenario test's Actor, declared once and passed in the Input record by shorthand.
ACTOR = "actor"
# The id a Scenario whose Given fixes none is handed, numbered on while its Then shows it.
UNFIXED_ID = "unfixed-id"


class UnrenderableScenarioError(Exception):
    """A Scenario the Emitter cannot write as a test yet; names the Scenario and why."""


def scenario_tests(element: str, rendering: Rendering) -> View:
    """One command Slice's Scenarios by Rule, its handler and fakes, and its serving regions."""
    root, command = rendering.command(element)
    slice_ = rendering.slice(element)
    scenarios = _Scenarios(rendering.model, root, command)
    seeded = scenarios.seeded(slice_)
    return {
        "slice": slice_,
        "rules": _rules(slice_, scenarios.view),
        "root": root,
        "command": command,
        "givens": root.name in seeded,
        "others": [
            {
                "aggregate": aggregate,
                "name": repository(aggregate),
                "fake": f"InMemory{pascal(aggregate)}Repository",
                "event": f"{pascal(aggregate)}Event",
                "given_name": f"{camel(aggregate)}Given",
                "givens": aggregate in seeded,
                "loaded": aggregate in command.referenced_aggregates,
                "imports": {
                    "aggregate": rendering.imports(FileKind.AGGREGATE, aggregate),
                    "repository_fake": rendering.imports(FileKind.REPOSITORY_FAKE, aggregate),
                },
            }
            for aggregate in scenarios.others
        ],
        "imports": {
            "command_handler": rendering.imports(FileKind.COMMAND_HANDLER, command.name),
            "aggregate": rendering.imports(FileKind.AGGREGATE, root.name),
            "repository_fake": rendering.imports(FileKind.REPOSITORY_FAKE, root.name),
            "scaffold_check": rendering.imports(FileKind.SCAFFOLD_CHECK),
            "event_log": rendering.imports(FileKind.EVENT_LOG_FAKE, rendering.model.context),
        },
        "ports": [
            {"name": port, "path": rendering.imports(FileKind.CONTROLLING_FAKE, port)}
            for port in command.ports
        ],
        "serving": _serving(element, rendering),
    }


def service_scenario_tests(element: str, rendering: Rendering) -> View:
    """One domain service's Scenarios: its inputs given, its result expected."""
    service = rendering.domain_service(element)
    model = rendering.model

    def view(scenario: Scenario) -> dict[str, object]:
        then = scenario.then
        if not isinstance(then, Result):
            raise UnrenderableScenarioError(_misfit(scenario, "the service's result"))
        inputs = next((given.data for given in scenario.given if isinstance(given, Inputs)), {})
        return {
            "title": scenario.title,
            "inputs": ts_object(
                _lists_as_raw(model, _typed(model, service.inputs, inputs), service)
            ),
            "expected": ts_object(_typed(model, service.result, then.data)),
        }

    return {
        **_tests(element, rendering, view),
        "service": service,
        "imports": {
            "service": rendering.imports(FileKind.DOMAIN_SERVICE, service.name),
            "scaffold_check": rendering.imports(FileKind.SCAFFOLD_CHECK),
        },
    }


def policy_scenario_tests(element: str, rendering: Rendering) -> View:
    """One policy's Scenarios: its trigger events given, what its port was asked to fulfil."""
    policy = rendering.policy(element)
    port = rendering.port(policy.issues)
    events = _Events(rendering.model, policy.triggers)

    def view(scenario: Scenario) -> dict[str, object]:
        then = scenario.then
        if not isinstance(then, Issued):
            raise UnrenderableScenarioError(_misfit(scenario, "the command the policy issues"))
        issued = (
            [] if then.command is None else [ts_object(_typed(events.model, port.input, then.data))]
        )
        return {
            "title": scenario.title,
            "given": events.given(scenario),
            "expected": f"[{', '.join(issued)}]",
        }

    return {
        **_tests(element, rendering, view),
        "policy": policy,
        "imports": {
            "policy": rendering.imports(FileKind.POLICY, policy.name),
            "recording_fake": rendering.imports(FileKind.RECORDING_FAKE, port.name),
            "scaffold_check": rendering.imports(FileKind.SCAFFOLD_CHECK),
        },
    }


def read_model_scenario_tests(element: str, rendering: Rendering) -> View:
    """One read model's Scenarios: its source events given, its reader's query, its rows.

    A Given event that is no source and lacks a field of the read model's key
    names no row, so the Draft maps no source for it: it is left out of the
    Given and named in a comment. Any other Given event the read model is not
    projected from is refused. A non-source event has no mapping, so the key is
    read by field name, as the Draft maps a source's fields.
    """
    found = rendering.read_model(element)
    events = _Events(rendering.model, tuple(source.event for source in found.sources))
    keyless = _keyless(rendering.model, found)

    def view(scenario: Scenario) -> dict[str, object]:
        then, reader = scenario.then, scenario.reader
        if not isinstance(then, Rows) or reader is None:
            raise UnrenderableScenarioError(_misfit(scenario, "a reader's rows"))
        rows = [ts_object(_typed(events.model, found.fields, row)) for row in then.rows]
        left_out = [g for g in scenario.given if isinstance(g, GivenEvent) and g.event in keyless]
        given = tuple(g for g in scenario.given if g not in left_out)
        return {
            "title": scenario.title,
            "left_out": list(dict.fromkeys(g.event for g in left_out)),
            "given": events.given(replace(scenario, given=given)),
            "actor": _actor(reader),
            "input": _with_actor([]),
            "expected": ts_object([("outcome", '"answered"'), ("rows", f"[{', '.join(rows)}]")]),
            "received": _received(("query",)),
        }

    return {
        **_tests(element, rendering, view),
        "read_model": found,
        "imports": {
            "read_model": rendering.imports(FileKind.READ_MODEL, found.name),
            "read_model_fake": rendering.imports(FileKind.READ_MODEL_FAKE, found.name),
            "scaffold_check": rendering.imports(FileKind.SCAFFOLD_CHECK),
        },
    }


def _keyless(model: CodeModel, read_model: ReadModel) -> frozenset[str]:
    """Return each event of the model, no source of `read_model`, that lacks a field of its key."""
    sources = {source.event for source in read_model.sources}
    return frozenset(
        event.name
        for aggregate in model.aggregates
        for event in aggregate.events
        if event.name not in sources
        and not set(read_model.key) <= {field.field for field in event.fields}
    )


type _ScenarioView = Callable[[Scenario], dict[str, object]]


def _tests(element: str, rendering: Rendering, view: _ScenarioView) -> dict[str, object]:
    """What every Slice's tests share: its Scenarios by Rule, and the regions it waits on."""
    slice_ = rendering.slice(element)
    return {
        "slice": slice_,
        "rules": _rules(slice_, view),
        "serving": _serving(element, rendering),
    }


def _rules(slice_: Slice, view: _ScenarioView) -> list[dict[str, object]]:
    return [
        {"name": rule.name, "scenarios": [view(scenario) for scenario in rule.scenarios]}
        for rule in slice_.rules
    ]


def _misfit(scenario: Scenario, then: str) -> str:
    return f"Scenario {scenario.title!r} has a Then other than {then}"


def _typed(model: CodeModel, fields: Iterable[TypedField], data: Data) -> list[tuple[str, str]]:
    """Return each datum as a literal of its field's type; a datum of no field is text."""
    types = {field.field: field.type for field in fields}
    return [
        (key, literal(model, types[key], value) if key in types else json.dumps(value))
        for key, value in data.items()
    ]


def _lists_as_raw(
    model: CodeModel, entries: list[tuple[str, str]], service: DomainService
) -> list[tuple[str, str]]:
    """Return the inputs, each one holding a list cast to its raw form, readonly as the list is.

    The test casts the inputs to the service's whole input type, which TypeScript
    allows only where one side is comparable to the other: a branded readonly
    list is to its readonly raw form, never to the mutable array a literal is.
    """
    types = {field.field: field.type for field in service.inputs}
    holding = model.holding_lists()
    return [
        (key, f"{value} as {raw_type(model, types[key])}" if types.get(key) in holding else value)
        for key, value in entries
    ]


def _with_actor(entries: Iterable[tuple[str, str]]) -> str:
    """An Input record whose actor is the test's own, then the other entries."""
    return f"{{ {', '.join([ACTOR, *(f'{key}: {value}' for key, value in entries)])} }}"


def _received(operations: Iterable[str]) -> str:
    """The operations a fake is expected to have received, in order, each with the Actor."""
    calls = [f"{{ operation: {json.dumps(o)}, {ACTOR} }}" for o in operations]
    return f"[{', '.join(calls)}]"


def _actor(issuer: Issuer) -> str:
    """The Input record's actor: its name, its identity and its acts-for values, as text."""
    return ts_object(
        [("actor", json.dumps(issuer.name))]
        + [(key, json.dumps(value)) for key, value in issuer.data.items()]
    )


class _Events:
    """Spells a Scenario's Given events, each of which must be one the element reacts to."""

    def __init__(self, model: CodeModel, accepted: Iterable[str]) -> None:
        self.model = model
        wanted = frozenset(accepted)
        self.fields: Mapping[str, tuple[TypedField, ...]] = {
            event.name: event.fields
            for aggregate in model.aggregates
            for event in aggregate.events
            if event.name in wanted
        }

    def given(self, scenario: Scenario) -> str:
        """The Given events as an array literal of plain data, in order."""
        events = [self.event(scenario, g) for g in scenario.given if isinstance(g, GivenEvent)]
        return f"[{', '.join(events)}]"

    def event(self, scenario: Scenario, given: GivenEvent) -> str:
        if given.event not in self.fields:
            msg = (
                f"Scenario {scenario.title!r} is given {given.event!r}, which it does not react to"
            )
            raise UnrenderableScenarioError(msg)
        typed = _typed(self.model, self.fields[given.event], given.data)
        return ts_object([("type", json.dumps(pascal(given.event))), *typed])


class _Scenarios:
    """Spells each Scenario of one command's Slice in TypeScript literals of its fields' types.

    A Given may also hold the events of `others`: each aggregate an Existence
    check of the command loads, and each other one a Decision model of its
    aggregate reads; `owners` names each event's aggregate.
    """

    def __init__(self, model: CodeModel, root: CodeAggregate, command: CodeCommand) -> None:
        self.model = model
        self.root = root
        self.command = command
        others = {*command.referenced_aggregates, *read_aggregates(model, root)}
        self.others = tuple(a.name for a in model.aggregates if a.name in others)
        held = (root, *(a for a in model.aggregates if a.name in others))
        self.events = {event.name: event.fields for a in held for event in a.events}
        self.owners = {event.name: a.name for a in held for event in a.events}

    def seeded(self, slice_: Slice) -> frozenset[str]:
        """Return each aggregate whose fake some Scenario of the Slice gives an event."""
        return frozenset(
            owner for _rule, scenario in slice_.ruled_scenarios for owner in self.given(scenario)
        )

    def view(self, scenario: Scenario) -> dict[str, object]:
        when = scenario.when
        if not isinstance(when, CommandWhen) or when.actor is None:
            msg = f"Scenario {scenario.title!r} issues no command with an actor"
            raise UnrenderableScenarioError(msg)
        given = self.given(scenario)
        expected = self.expected(scenario, when.actor)
        return {
            "title": scenario.title,
            "seeded": bool(given),
            "given": given.get(self.root.name, []),
            "others_given": {a: given.get(a, []) for a in self.others},
            "others_received": {a: _received(self.loads(scenario, a)) for a in self.others},
            "unfixed": not scenario.next_ids,
            "readings": scenario.next_ids or (_unshown(expected),),
            "actor": _actor(when.actor),
            "input": self.input(when.data),
            "expected": expected,
            "received": _received(self.operations(scenario)),
        }

    def given(self, scenario: Scenario) -> dict[str, list[str]]:
        """The Given events by the aggregate whose fake they seed, each in order."""
        given: dict[str, list[str]] = {}
        for event in (g for g in scenario.given if isinstance(g, GivenEvent)):
            owner = self.owners.get(event.event)
            if owner is None:
                msg = (
                    f"Scenario {scenario.title!r} is given {event.event!r}, which is no event"
                    f" of {self.root.name!r} nor of an aggregate its Existence checks load"
                    " or its Decision models read"
                )
                raise UnrenderableScenarioError(msg)
            given.setdefault(owner, []).append(self.event(event.event, event.data))
        return given

    def event(self, name: str, data: Data) -> str:
        typed = _typed(self.model, self.events[name], data)
        return ts_object([("type", json.dumps(pascal(name))), *typed])

    def input(self, data: Data) -> str:
        """The Input record: the test's actor, then the command's data."""
        fields = command_fields(self.root, self.command)
        return _with_actor(_typed(self.model, fields, data))

    def expected(self, scenario: Scenario, issuer: Issuer) -> str:
        then = scenario.then
        if isinstance(then, Recorded):
            events = ", ".join(self.event(o.event, o.data) for o in then.events)
            drawn = self.drawn(scenario)
            return ts_object([("outcome", '"accepted"'), *drawn, ("events", f"[{events}]")])
        if isinstance(then, Rejected):
            rejection = self.rejection(then, issuer)
            return ts_object([("outcome", '"rejected"'), ("rejection", rejection)])
        msg = f"Scenario {scenario.title!r} neither records events nor refuses the command"
        raise UnrenderableScenarioError(msg)

    def drawn(self, scenario: Scenario) -> list[tuple[str, str]]:
        """A creating command's new identity: the first id the Given fixes the generator to.

        The handler draws the identity before anything else (ADR-0027, row 2),
        so it is the first of the Scenario's next ids.
        """
        if not self.command.creates:
            return []
        if not scenario.next_ids:
            msg = f"Scenario {scenario.title!r} creates a {self.root.name} but fixes no next id"
            raise UnrenderableScenarioError(msg)
        return [(self.root.identity.field, json.dumps(scenario.next_ids[0]))]

    def rejection(self, then: Rejected, issuer: Issuer) -> str:
        """The rejection a reason names, its data typed by the declared rejection's fields.

        The not-authorised rejection names the actor the gate refused, the When's.
        """
        name = pascal(then.reason)
        declared = next((r for r in self.command.rejections if pascal(r.name) == name), None)
        fields = () if declared is None else declared.fields
        refused = [(ACTOR, json.dumps(issuer.name))] if name == NOT_AUTHORISED else []
        typed = _typed(self.model, fields, then.data)
        return ts_object([("rejection", json.dumps(name)), *refused, *typed])

    def operations(self, scenario: Scenario) -> tuple[str, ...]:
        """The repository operations the handler calls on the way to the Scenario's Then.

        A Then naming either of the Input gate's two rejections, invalid input or
        not authorised, expects none; past the gate, the handler loads the
        instance a command targets and reads its Decision model before it
        decides, and saves only what it accepts. A refusal by an Existence
        check, which runs between the two, reads no Decision model (ADR-0078),
        and `loads` holds what it asks of the other repository. The generated
        handler holds the order, and this oracle is what each Scenario test
        checks it by.
        """
        if _at_the_gate(scenario):
            return ()
        command = self.command
        loaded = () if command.creates else ("load",)
        if self.refusing_check(scenario) is not None:
            return loaded
        reads = (
            *loaded,
            *((f"read{pascal(command.name)}DecisionModel",) if command.decision_model else ()),
        )
        return (*reads, "save") if isinstance(scenario.then, Recorded) else reads

    def loads(self, scenario: Scenario, aggregate: str) -> tuple[str, ...]:
        """The loads the handler's Existence checks call on `aggregate`'s repository.

        Past the Input gate the checks run in order, each loading once, until
        the one whose rejection the Scenario's Then names refuses.
        """
        if _at_the_gate(scenario):
            return ()
        checks = self.command.existence_checks
        refused = self.refusing_check(scenario)
        run = checks if refused is None else checks[: refused + 1]
        return tuple("load" for check in run if check.aggregate == aggregate)

    def refusing_check(self, scenario: Scenario) -> int | None:
        """The place of the Existence check whose rejection the Scenario's Then names, if any."""
        then = scenario.then
        if not isinstance(then, Rejected):
            return None
        checks = self.command.existence_checks
        name = pascal(then.reason)
        return next((i for i, c in enumerate(checks) if pascal(c.rejection) == name), None)


def _unshown(expected: str) -> str:
    """The id a Scenario whose Given fixes none is handed: one its Then, `expected`, never shows.

    The handler draws the id whatever it then decides, so such a Scenario still
    gets one (#369): `unfixed-id`, or the first of `unfixed-id-2`, `unfixed-id-3`
    and on that the Then does not show, which keeps the drawn id out of what
    the Scenario checks.
    """
    numbered = (f"{UNFIXED_ID}-{n}" for n in itertools.count(2))
    candidates = itertools.chain((UNFIXED_ID,), numbered)
    return next(c for c in candidates if json.dumps(c) not in expected)


def _at_the_gate(scenario: Scenario) -> bool:
    """Whether the Scenario's Then names either of the Input gate's two rejections."""
    then = scenario.then
    return isinstance(then, Rejected) and pascal(then.reason) in {INVALID_INPUT, NOT_AUTHORISED}


def _serving(element: str, rendering: Rendering) -> list[dict[str, str]]:
    return [
        {
            "fill": relative_path(rendering.path, fill_path(region)),
            "scaffold_hash": rendering.inputs.scaffold_hashes[region.name],
        }
        for region in rendering.inputs.plan.regions
        if element in region.serves
    ]
