"""The Code model (ADR-0024, as amended) as typed values, and its `code-model/` files both ways.

One context file plus one file per aggregate, named by the aggregate's slug.
The schema holds the constructs the first slice's walking skeleton generates
and the member entities ADR-0058 renders; the cross-element constraints are
`model_constraints`', not checked here.
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, cast

from payload.programs.files import read_yaml, write_text, yaml_text
from payload.programs.names import kebab
from payload.programs.schemas import Definition, ModelInvalidError, findings, validate

if TYPE_CHECKING:
    from pathlib import Path

SCHEMA = "code-model.schema.json"
DIRECTORY = "code-model"
CONTEXT_FILE = "context.yml"
# The Translation ledger sits beside the Code model's files and is none of them (ADR-0027).
TRANSLATION_LEDGER = "translation.yml"
# The controlling port a creating command draws its new identity from (ADR-0021).
ID_GENERATOR_PORT = "Id generator"

# One document's raw mapping, as the schema has already shaped it.
type _Doc = Mapping[str, Any]


class Primitive(StrEnum):
    """The base primitive a single-primitive value type wraps."""

    TEXT = "text"
    INTEGER = "integer"
    DECIMAL = "decimal"
    BOOLEAN = "boolean"
    DATE = "date"
    TIMESTAMP = "timestamp"


class PortKind(StrEnum):
    """A port's kind (ADR-0021): controlling, fixed by a Given, or recording, asserted by a Then."""

    CONTROLLING = "controlling"
    RECORDING = "recording"


class IdentityTiming(StrEnum):
    """When a new identity is assigned (ADR-0027, row 2): early, before the aggregate is saved."""

    EARLY = "early"


class IdentityStrategy(StrEnum):
    """Where a new aggregate's identity comes from (ADR-0027, row 2)."""

    ID_GENERATOR = "id generator"
    PROVIDED = "provided"


@dataclass(frozen=True)
class TypedField:
    """A field name with the value type or id type that types it."""

    field: str
    type: str


@dataclass(frozen=True)
class Literal:
    """A literal an evolve mapping sets a state field to, written as text."""

    value: str


@dataclass(frozen=True)
class Add:
    """A member entity an evolve adds to its root's state: each member field from an event field."""

    fields: Mapping[str, str]


type EvolveSource = str | Literal | Add
"""What an evolve mapping sets a state field from: an event field, a literal, or a member added."""


@dataclass(frozen=True)
class CodeActor:
    """An actor with its typed identity field and what it acts for, each typed (ADR-0042)."""

    name: str
    identity: TypedField
    acts_for: tuple[TypedField, ...] = ()

    @property
    def carries(self) -> frozenset[str]:
        """The field names the Actor supplies: its identity and every acts-for name."""
        return frozenset({self.identity.field, *(f.field for f in self.acts_for)})


@dataclass(frozen=True)
class Constraints:
    """A value type's declared constraints; None where none is declared.

    A list value type declares only `min_length` and `max_length`, read as a count of items.
    """

    min_length: int | None = None
    max_length: int | None = None
    pattern: str | None = None
    minimum: str | None = None
    maximum: str | None = None
    one_of: tuple[str, ...] | None = None


@dataclass(frozen=True)
class ValueType:
    """A value type: a base primitive, attributes, or a list of one item type; its Filled Rules.

    A list value type (ADR-0087) names its item type in `list_of`, and its
    constraints declare only how many items it holds. `validate` is None when
    the value type has no Filled validate region.
    """

    name: str
    base: Primitive | None = None
    constraints: Constraints | None = None
    attributes: tuple[TypedField, ...] = ()
    validate: tuple[str, ...] | None = None
    list_of: str | None = None


@dataclass(frozen=True)
class Port:
    """A declared port: a controlling one by name, or the recording port a system fulfils."""

    name: str
    kind: PortKind
    system: str | None = None
    input: tuple[TypedField, ...] = ()


@dataclass(frozen=True)
class DomainService:
    """A stateless operation of the model: its signature over typed fields, and its Slice.

    It declares no port (ADR-0063): what it reads reaches it as an input.
    """

    name: str
    inputs: tuple[TypedField, ...]
    result: tuple[TypedField, ...]
    slice: str | None = None
    rules: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReadModelSource:
    """An event that feeds a read model, and its mapping, read-model field to event field."""

    event: str
    mapping: Mapping[str, str]


@dataclass(frozen=True)
class ReadModel:
    """A read model: key, fields, readers, sources, and the Rules of its Filled projection.

    `project` is None when the read model has no Filled projection.
    """

    name: str
    key: tuple[str, ...]
    fields: tuple[TypedField, ...]
    readers: tuple[str, ...]
    sources: tuple[ReadModelSource, ...]
    project: tuple[str, ...] | None = None
    slice: str | None = None
    rules: tuple[str, ...] = ()

    @property
    def exposed(self) -> bool:
        """Whether the read model is exposed: exactly when it has readers (ADR-0042)."""
        return bool(self.readers)


@dataclass(frozen=True)
class PolicyCondition:
    """The domain service whose one boolean result decides whether a policy issues (ADR-0062).

    `inputs` maps each of the service's inputs to the trigger field it takes.
    """

    service: str
    inputs: Mapping[str, str]


@dataclass(frozen=True)
class Policy:
    """Whenever its triggers, then its one command, each command field taken from the trigger.

    `condition` is None when the policy always issues its command.
    """

    name: str
    triggers: tuple[str, ...]
    issues: str
    mapping: Mapping[str, str]
    consults: str | None = None
    condition: PolicyCondition | None = None
    slice: str | None = None
    rules: tuple[str, ...] = ()


@dataclass(frozen=True)
class Identity:
    """An aggregate's root identity: field, id type, and how and when it is generated."""

    field: str
    type: str
    strategy: IdentityStrategy
    timing: IdentityTiming


@dataclass(frozen=True)
class MemberEntity:
    """A member entity (ADR-0058): a record with a local identity, held in its root's state.

    `field` is the root's state field that holds the members, which an event
    adds to through evolve. No equality function is generated for a member.
    """

    name: str
    field: str
    identity: TypedField
    attributes: tuple[TypedField, ...]

    @property
    def fields(self) -> tuple[TypedField, ...]:
        """Every field of the member: its identity, then its attributes."""
        return (self.identity, *self.attributes)


@dataclass(frozen=True)
class Lifecycle:
    """An aggregate's states: its field, initial state, guard rejection, and transitions."""

    field: str
    states: tuple[str, ...]
    initial: str
    rejection: str
    allowed_in: Mapping[str, tuple[str, ...]]
    moves_to: Mapping[str, str]
    only_in: Mapping[str, tuple[str, ...]]


@dataclass(frozen=True)
class Rejection:
    """A returned rejection: its name, the Rule it belongs to, and its payload."""

    name: str
    rule: str
    fields: tuple[TypedField, ...] = ()


@dataclass(frozen=True)
class DecisionEvent:
    """An event a Decision model reads: its key, event field to command field, and its evolve."""

    event: str
    key: Mapping[str, str]
    evolve: Mapping[str, EvolveSource]


@dataclass(frozen=True)
class DecisionLifecycle:
    """Another aggregate's lifecycle a Decision model reads, held in `field` (ADR-0081).

    Each event the Decision model reads sets `field` to the state that
    `aggregate`'s lifecycle moves to on it, or to its initial state when the
    event starts the aggregate and moves it nowhere.
    """

    aggregate: str
    field: str


@dataclass(frozen=True)
class DecisionModel:
    """The state a spanning Rule is decided over, built from keyed events (ADR-0024).

    `lifecycles` holds each other aggregate's lifecycle the state also reads (ADR-0081).
    """

    state: tuple[TypedField, ...]
    events: tuple[DecisionEvent, ...]
    lifecycles: tuple[DecisionLifecycle, ...] = ()


@dataclass(frozen=True)
class ExistenceCheck:
    """A handler step for the generator (ADR-0078): load `aggregate` by `field`, else refuse.

    The command's `field` holds the aggregate's identity; when no aggregate has
    it, the handler refuses with `rejection`, one of the command's, before
    decide, which therefore never returns that rejection.
    """

    field: str
    aggregate: str
    rejection: str


@dataclass(frozen=True)
class CodeCommand:
    """A use-case command: its Slice, fields, actors and their bindings, ports, Rules, rejections.

    `from_actor` maps a bound field to the Actor's identity or acts-for name it
    takes; a bound field stays out of the Input record (ADR-0042).
    `from_id_generator` names each field the handler draws from the id
    generator, such as a member's identity an event of the command carries,
    but never a creating command's own identity; a drawn field stays out of
    the Input record too (ADR-0084).
    """

    name: str
    slice: str
    creates: bool
    actors: tuple[str, ...]
    fields: tuple[TypedField, ...]
    ports: tuple[str, ...]
    rules: tuple[str, ...]
    exposed: bool = True
    from_actor: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    from_id_generator: tuple[str, ...] = ()
    services: tuple[str, ...] = ()
    decision_model: DecisionModel | None = None
    rejections: tuple[Rejection, ...] = ()
    existence_checks: tuple[ExistenceCheck, ...] = ()

    @property
    def input_fields(self) -> tuple[TypedField, ...]:
        """The fields the Input record carries: neither bound (ADR-0042) nor drawn (ADR-0084)."""
        return tuple(
            f
            for f in self.fields
            if f.field not in self.from_actor and f.field not in self.from_id_generator
        )

    @property
    def decided_rejections(self) -> tuple[Rejection, ...]:
        """The rejections its decide may return: all but those an Existence check refuses with."""
        checked = {check.rejection for check in self.existence_checks}
        return tuple(r for r in self.rejections if r.name not in checked)

    @property
    def referenced_aggregates(self) -> tuple[str, ...]:
        """Each aggregate an Existence check of the command loads, once, in check order."""
        return tuple(dict.fromkeys(check.aggregate for check in self.existence_checks))


@dataclass(frozen=True)
class CodeEvent:
    """A domain event: its typed fields and its evolve mapping, state field to its source."""

    name: str
    fields: tuple[TypedField, ...]
    evolve: Mapping[str, EvolveSource]


@dataclass(frozen=True)
class CodeAggregate:
    """A state-stored aggregate: identity, state fields, members, lifecycle, commands, events."""

    name: str
    identity: Identity
    state: tuple[TypedField, ...]
    commands: tuple[CodeCommand, ...]
    events: tuple[CodeEvent, ...]
    lifecycle: Lifecycle | None = None
    members: tuple[MemberEntity, ...] = ()

    @property
    def starting_events(self) -> frozenset[str]:
        """The events that start an instance: the only ones whose evolve sets the identity."""
        return frozenset(e.name for e in self.events if self.identity.field in e.evolve)

    @property
    def decision_models(self) -> tuple[str, ...]:
        """The commands that declare a Decision model, by name, in order."""
        return tuple(c.name for c in self.commands if c.decision_model is not None)


@dataclass(frozen=True)
class ElementFields:
    """One element's typed fields, its name as a report gives it, and the aggregate holding it.

    `aggregate` is None for an element of the context file.
    """

    kind: str
    name: str
    fields: tuple[TypedField, ...]
    aggregate: str | None = None

    @property
    def where(self) -> str:
        """The element as a report names it: its kind and its name."""
        return f"{self.kind} {self.name!r}"


def _aggregate_fields(aggregate: CodeAggregate) -> Iterator[ElementFields]:
    """Yield an aggregate's typed fields; a command's join its rejections' and Decision model's."""
    name = aggregate.name
    identity = TypedField(aggregate.identity.field, aggregate.identity.type)
    yield ElementFields("aggregate", name, (identity, *aggregate.state), name)
    for member in aggregate.members:
        yield ElementFields("member entity", member.name, member.fields, name)
    for command in aggregate.commands:
        decided = () if command.decision_model is None else command.decision_model.state
        rejected = tuple(f for rejection in command.rejections for f in rejection.fields)
        yield ElementFields("command", command.name, (*command.fields, *rejected, *decided), name)
    for event in aggregate.events:
        yield ElementFields("event", event.name, event.fields, name)


@dataclass(frozen=True)
class CodeModel:
    """One bounded context's Code model."""

    context: str
    actors: tuple[CodeActor, ...]
    id_types: tuple[str, ...]
    value_types: tuple[ValueType, ...]
    ports: tuple[Port, ...]
    aggregates: tuple[CodeAggregate, ...]
    domain_services: tuple[DomainService, ...] = ()
    read_models: tuple[ReadModel, ...] = ()
    policies: tuple[Policy, ...] = ()

    def value_type(self, name: str) -> ValueType | None:
        """Return the value type named `name`, or None when no value type is: an id type."""
        return next((v for v in self.value_types if v.name == name), None)

    def typed_fields(self) -> Iterator[ElementFields]:
        """Yield every element that types fields, with its fields, once each, in model order.

        Every place a field is typed is walked here alone, so a check that reads
        each typed field cannot miss a place another check reads.
        """
        context = (
            *(ElementFields("actor", a.name, (a.identity, *a.acts_for)) for a in self.actors),
            *(ElementFields("value type", v.name, v.attributes) for v in self.value_types),
            *(ElementFields("port", p.name, p.input) for p in self.ports),
            *(
                ElementFields("domain service", s.name, (*s.inputs, *s.result))
                for s in self.domain_services
            ),
            *(ElementFields("read model", r.name, r.fields) for r in self.read_models),
        )
        yield from context
        for aggregate in self.aggregates:
            yield from _aggregate_fields(aggregate)

    def holding_lists(self) -> frozenset[str]:
        """Return every list value type and every value type holding one in an attribute, deep."""
        holding = {value.name for value in self.value_types if value.list_of is not None}
        grown = True
        while grown:
            found = {
                value.name
                for value in self.value_types
                if any(attribute.type in holding for attribute in value.attributes)
            }
            grown = not found <= holding
            holding |= found
        return frozenset(holding)

    def validated_fields(self, command: CodeCommand) -> tuple[TypedField, ...]:
        """Return the command's Input-record fields a value type's constructor validates.

        An id type admits any text, so the Input gate has a validation rejection
        exactly when one such field exists.
        """
        values = {v.name for v in self.value_types}
        return tuple(f for f in command.input_fields if f.type in values)

    def exposed_commands(self) -> list[tuple[CodeAggregate, CodeCommand]]:
        """Return every exposed command with its aggregate, in the model's order."""
        return [(a, c) for a in self.aggregates for c in a.commands if c.exposed]

    def exposed_read_models(self) -> list[ReadModel]:
        """Return every exposed read model, in the model's order."""
        return [r for r in self.read_models if r.exposed]

    @property
    def exposes(self) -> bool:
        """Whether the context exposes any command or read model, so it has a wire at all."""
        return bool(self.exposed_commands() or self.exposed_read_models())


def aggregate_file(aggregate: str) -> str:
    """Return the file name of an aggregate's Code-model file."""
    return f"{kebab(aggregate)}.yml"


def aggregate_path(aggregate: str) -> str:
    """Return an aggregate's Code-model file, relative to the context's home."""
    return f"{DIRECTORY}/{aggregate_file(aggregate)}"


CONTEXT_PATH = f"{DIRECTORY}/{CONTEXT_FILE}"


def code_model_documents(model: CodeModel) -> dict[str, object]:
    """Return every `code-model/` document of `model`, keyed by file name."""
    documents: dict[str, object] = {CONTEXT_FILE: _context_document(model)}
    for aggregate in model.aggregates:
        documents[aggregate_file(aggregate.name)] = _aggregate_document(aggregate)
    return documents


def schema_findings(model: CodeModel) -> tuple[str, ...]:
    """Return every place `model`'s documents misfit the schema, each naming its `code-model/` file.

    A model built in memory, as the Translation builds one, is held to the schema
    only when written and read back; this is the same check before it is written.
    """
    documents = code_model_documents(model)
    return tuple(
        finding
        for name, document in documents.items()
        for finding in findings(
            document,
            Definition(SCHEMA, "context" if name == CONTEXT_FILE else "aggregate"),
            f"{DIRECTORY}/{name}",
        )
    )


def parse_code_model(documents: Mapping[str, object]) -> CodeModel:
    """Validate every document against the schema and return the typed model.

    Raises:
        ModelInvalidError: a document does not match the schema, or an aggregate's
            file is not named by its aggregate; names its file.
    """
    validate(documents.get(CONTEXT_FILE), Definition(SCHEMA, "context"), CONTEXT_FILE)
    aggregate_files = sorted(name for name in documents if name != CONTEXT_FILE)
    for name in aggregate_files:
        validate(documents[name], Definition(SCHEMA, "aggregate"), name)
        _refuse_misnamed(name, cast("_Doc", documents[name]))
    context = cast("_Doc", documents[CONTEXT_FILE])
    return CodeModel(
        context=context["context"],
        actors=tuple(_actor(a) for a in context["actors"]),
        id_types=tuple(context["id_types"]),
        value_types=tuple(_value_type(v) for v in context["value_types"]),
        ports=tuple(_port(p) for p in context["ports"]),
        aggregates=tuple(_aggregate(cast("_Doc", documents[name])) for name in aggregate_files),
        domain_services=tuple(_domain_service(s) for s in context["domain_services"]),
        read_models=tuple(_read_model(r) for r in context["read_models"]),
        policies=tuple(_policy(p) for p in context["policies"]),
    )


def _refuse_misnamed(name: str, document: _Doc) -> None:
    expected = aggregate_file(document["aggregate"])
    if name != expected:
        msg = f"{name}: holds aggregate {document['aggregate']!r}, whose file is {expected}"
        raise ModelInvalidError(msg)


def load_code_model(home: Path) -> CodeModel:
    """Read and parse the `code-model/` directory at the context's home, past its ledger."""
    directory = home / DIRECTORY
    paths = (path for path in sorted(directory.glob("*.yml")) if path.name != TRANSLATION_LEDGER)
    return parse_code_model({path.name: read_yaml(path) for path in paths})


def write_code_model(home: Path, model: CodeModel) -> None:
    """Write `model` as the `code-model/` directory at the context's home."""
    for name, document in code_model_documents(model).items():
        write_text(home / DIRECTORY / name, yaml_text(document))


# Writing: each value back to the document the schema shapes, optional keys only when set.


def _fields(fields: tuple[TypedField, ...]) -> list[dict[str, str]]:
    return [{"field": f.field, "type": f.type} for f in fields]


def _evolve_document(evolve: Mapping[str, EvolveSource]) -> dict[str, object]:
    return {state: _source_document(source) for state, source in evolve.items()}


def _source_document(source: EvolveSource) -> object:
    if isinstance(source, Literal):
        return {"literal": source.value}
    if isinstance(source, Add):
        return {"add": dict(source.fields)}
    return source


def _optional(document: dict[str, object], key: str, value: object) -> None:
    if value is not None:
        document[key] = value


def _slicing(document: dict[str, object], slice_: str | None, rules: tuple[str, ...]) -> None:
    _optional(document, "slice", slice_)
    if rules:
        document["rules"] = list(rules)


def _context_document(model: CodeModel) -> dict[str, object]:
    return {
        "context": model.context,
        "actors": [_actor_document(a) for a in model.actors],
        "id_types": list(model.id_types),
        "value_types": [_value_type_document(v) for v in model.value_types],
        "ports": [_port_document(p) for p in model.ports],
        "domain_services": [_domain_service_document(s) for s in model.domain_services],
        "read_models": [_read_model_document(r) for r in model.read_models],
        "policies": [_policy_document(p) for p in model.policies],
    }


def _actor_document(actor: CodeActor) -> dict[str, object]:
    return {
        "name": actor.name,
        "identity": _fields((actor.identity,))[0],
        "acts_for": _fields(actor.acts_for),
    }


def _value_type_document(value_type: ValueType) -> dict[str, object]:
    document: dict[str, object] = {"name": value_type.name}
    if value_type.list_of is not None:
        document["list_of"] = value_type.list_of
    elif value_type.base is None:
        document["attributes"] = _fields(value_type.attributes)
    else:
        document["base"] = value_type.base.value
    if value_type.constraints is not None:
        document["constraints"] = _constraints_document(value_type.constraints)
    if value_type.validate is not None:
        document["validate"] = list(value_type.validate)
    return document


def _constraints_document(constraints: Constraints) -> dict[str, object]:
    document: dict[str, object] = {}
    _optional(document, "min_length", constraints.min_length)
    _optional(document, "max_length", constraints.max_length)
    _optional(document, "pattern", constraints.pattern)
    _optional(document, "minimum", constraints.minimum)
    _optional(document, "maximum", constraints.maximum)
    if constraints.one_of is not None:
        document["one_of"] = list(constraints.one_of)
    return document


def _port_document(port: Port) -> dict[str, object]:
    document: dict[str, object] = {"name": port.name, "kind": port.kind.value}
    if port.kind is PortKind.RECORDING:
        document["system"] = port.system
        document["input"] = _fields(port.input)
    return document


def _domain_service_document(service: DomainService) -> dict[str, object]:
    document: dict[str, object] = {"name": service.name}
    _slicing(document, service.slice, service.rules)
    document["inputs"] = _fields(service.inputs)
    document["result"] = _fields(service.result)
    return document


def _read_model_document(read_model: ReadModel) -> dict[str, object]:
    document: dict[str, object] = {"name": read_model.name}
    _slicing(document, read_model.slice, read_model.rules)
    document["key"] = list(read_model.key)
    document["fields"] = _fields(read_model.fields)
    document["readers"] = list(read_model.readers)
    document["sources"] = [
        {"event": s.event, "mapping": dict(s.mapping)} for s in read_model.sources
    ]
    if read_model.project is not None:
        document["project"] = list(read_model.project)
    return document


def _policy_document(policy: Policy) -> dict[str, object]:
    document: dict[str, object] = {"name": policy.name}
    _slicing(document, policy.slice, policy.rules)
    document["triggers"] = list(policy.triggers)
    document["issues"] = policy.issues
    _optional(document, "consults", policy.consults)
    if policy.condition is not None:
        condition = policy.condition
        document["condition"] = {"service": condition.service, "inputs": dict(condition.inputs)}
    document["mapping"] = dict(policy.mapping)
    return document


def _aggregate_document(aggregate: CodeAggregate) -> dict[str, object]:
    identity = aggregate.identity
    document: dict[str, object] = {
        "aggregate": aggregate.name,
        "identity": {
            "field": identity.field,
            "type": identity.type,
            "strategy": identity.strategy.value,
            "timing": identity.timing.value,
        },
        "state": _fields(aggregate.state),
    }
    if aggregate.members:
        document["members"] = [_member_document(m) for m in aggregate.members]
    if aggregate.lifecycle is not None:
        document["lifecycle"] = _lifecycle_document(aggregate.lifecycle)
    document["commands"] = [_command_document(c) for c in aggregate.commands]
    document["events"] = [
        {"name": e.name, "fields": _fields(e.fields), "evolve": _evolve_document(e.evolve)}
        for e in aggregate.events
    ]
    return document


def _member_document(member: MemberEntity) -> dict[str, object]:
    return {
        "name": member.name,
        "field": member.field,
        "identity": _fields((member.identity,))[0],
        "attributes": _fields(member.attributes),
    }


def _lifecycle_document(lifecycle: Lifecycle) -> dict[str, object]:
    document: dict[str, object] = {
        "field": lifecycle.field,
        "states": list(lifecycle.states),
        "initial": lifecycle.initial,
        "rejection": lifecycle.rejection,
        "allowed_in": {command: list(states) for command, states in lifecycle.allowed_in.items()},
        "moves_to": dict(lifecycle.moves_to),
    }
    if lifecycle.only_in:
        document["only_in"] = {state: list(fields) for state, fields in lifecycle.only_in.items()}
    return document


def _command_document(command: CodeCommand) -> dict[str, object]:
    document: dict[str, object] = {
        "name": command.name,
        "slice": command.slice,
        "creates": command.creates,
        "actors": list(command.actors),
        "fields": _fields(command.fields),
    }
    if command.from_actor:
        document["from_actor"] = dict(command.from_actor)
    if command.from_id_generator:
        document["from_id_generator"] = list(command.from_id_generator)
    document["ports"] = list(command.ports)
    document["services"] = list(command.services)
    if command.existence_checks:
        document["existence_checks"] = [
            {"field": c.field, "aggregate": c.aggregate, "rejection": c.rejection}
            for c in command.existence_checks
        ]
    if command.decision_model is not None:
        document["decision_model"] = _decision_model_document(command.decision_model)
    document["rules"] = list(command.rules)
    document["rejections"] = [
        {"name": r.name, "rule": r.rule, "fields": _fields(r.fields)} for r in command.rejections
    ]
    document["exposed"] = command.exposed
    return document


def _decision_model_document(model: DecisionModel) -> dict[str, object]:
    document: dict[str, object] = {"state": _fields(model.state)}
    if model.lifecycles:
        document["lifecycles"] = [
            {"aggregate": lifecycle.aggregate, "field": lifecycle.field}
            for lifecycle in model.lifecycles
        ]
    return {
        **document,
        "events": [
            {"event": e.event, "key": dict(e.key), "evolve": _evolve_document(e.evolve)}
            for e in model.events
        ],
    }


# Parsing: each document the schema has shaped into its typed value.


def _typed(fields: list[dict[str, str]]) -> tuple[TypedField, ...]:
    return tuple(TypedField(f["field"], f["type"]) for f in fields)


def _mapping(document: Mapping[str, str]) -> Mapping[str, str]:
    return MappingProxyType(dict(document))


def _names(document: _Doc, key: str) -> tuple[str, ...] | None:
    return tuple(document[key]) if key in document else None


def _evolve(document: _Doc) -> Mapping[str, EvolveSource]:
    return MappingProxyType({state: _source(source) for state, source in document.items()})


def _source(document: str | _Doc) -> EvolveSource:
    if isinstance(document, str):
        return document
    if "add" in document:
        return Add(_mapping(document["add"]))
    return Literal(document["literal"])


def _actor(document: _Doc) -> CodeActor:
    identity = document["identity"]
    return CodeActor(
        document["name"],
        TypedField(identity["field"], identity["type"]),
        _typed(document["acts_for"]),
    )


def _value_type(document: _Doc) -> ValueType:
    validate = _names(document, "validate")
    if "attributes" in document:
        return ValueType(
            document["name"], attributes=_typed(document["attributes"]), validate=validate
        )
    constraints = document.get("constraints")
    if "list_of" in document:
        return ValueType(
            document["name"],
            constraints=None if constraints is None else _constraints(constraints),
            validate=validate,
            list_of=document["list_of"],
        )
    return ValueType(
        document["name"],
        base=Primitive(document["base"]),
        constraints=None if constraints is None else _constraints(constraints),
        validate=validate,
    )


def _constraints(document: _Doc) -> Constraints:
    return Constraints(
        min_length=document.get("min_length"),
        max_length=document.get("max_length"),
        pattern=document.get("pattern"),
        minimum=document.get("minimum"),
        maximum=document.get("maximum"),
        one_of=_names(document, "one_of"),
    )


def _port(document: _Doc) -> Port:
    kind = PortKind(document["kind"])
    if kind is PortKind.CONTROLLING:
        return Port(document["name"], kind)
    return Port(document["name"], kind, document["system"], _typed(document["input"]))


def _domain_service(document: _Doc) -> DomainService:
    return DomainService(
        name=document["name"],
        inputs=_typed(document["inputs"]),
        result=_typed(document["result"]),
        slice=document.get("slice"),
        rules=tuple(document.get("rules", ())),
    )


def _read_model(document: _Doc) -> ReadModel:
    return ReadModel(
        name=document["name"],
        key=tuple(document["key"]),
        fields=_typed(document["fields"]),
        readers=tuple(document["readers"]),
        sources=tuple(
            ReadModelSource(s["event"], _mapping(s["mapping"])) for s in document["sources"]
        ),
        project=_names(document, "project"),
        slice=document.get("slice"),
        rules=tuple(document.get("rules", ())),
    )


def _policy(document: _Doc) -> Policy:
    condition = document.get("condition")
    return Policy(
        name=document["name"],
        triggers=tuple(document["triggers"]),
        issues=document["issues"],
        mapping=_mapping(document["mapping"]),
        consults=document.get("consults"),
        condition=None
        if condition is None
        else PolicyCondition(condition["service"], _mapping(condition["inputs"])),
        slice=document.get("slice"),
        rules=tuple(document.get("rules", ())),
    )


def _aggregate(document: _Doc) -> CodeAggregate:
    identity = document["identity"]
    lifecycle = document.get("lifecycle")
    return CodeAggregate(
        name=document["aggregate"],
        identity=Identity(
            identity["field"],
            identity["type"],
            IdentityStrategy(identity["strategy"]),
            IdentityTiming(identity["timing"]),
        ),
        state=_typed(document["state"]),
        commands=tuple(_command(c) for c in document["commands"]),
        events=tuple(
            CodeEvent(e["name"], _typed(e["fields"]), _evolve(e["evolve"]))
            for e in document["events"]
        ),
        lifecycle=None if lifecycle is None else _lifecycle(lifecycle),
        members=tuple(_member(m) for m in document.get("members", ())),
    )


def _member(document: _Doc) -> MemberEntity:
    identity = document["identity"]
    return MemberEntity(
        document["name"],
        document["field"],
        TypedField(identity["field"], identity["type"]),
        _typed(document["attributes"]),
    )


def _lifecycle(document: _Doc) -> Lifecycle:
    return Lifecycle(
        field=document["field"],
        states=tuple(document["states"]),
        initial=document["initial"],
        rejection=document["rejection"],
        allowed_in=MappingProxyType({c: tuple(s) for c, s in document["allowed_in"].items()}),
        moves_to=_mapping(document["moves_to"]),
        only_in=MappingProxyType({s: tuple(f) for s, f in document.get("only_in", {}).items()}),
    )


def _command(document: _Doc) -> CodeCommand:
    decision_model = document.get("decision_model")
    return CodeCommand(
        name=document["name"],
        slice=document["slice"],
        creates=document["creates"],
        actors=tuple(document["actors"]),
        fields=_typed(document["fields"]),
        ports=tuple(document["ports"]),
        rules=tuple(document["rules"]),
        exposed=document["exposed"],
        from_actor=_mapping(document.get("from_actor", {})),
        from_id_generator=tuple(document.get("from_id_generator", ())),
        services=tuple(document["services"]),
        decision_model=None if decision_model is None else _decision_model(decision_model),
        rejections=tuple(
            Rejection(r["name"], r["rule"], _typed(r["fields"])) for r in document["rejections"]
        ),
        existence_checks=tuple(
            ExistenceCheck(c["field"], c["aggregate"], c["rejection"])
            for c in document.get("existence_checks", ())
        ),
    )


def _decision_model(document: _Doc) -> DecisionModel:
    return DecisionModel(
        state=_typed(document["state"]),
        events=tuple(
            DecisionEvent(e["event"], _mapping(e["key"]), _evolve(e["evolve"]))
            for e in document["events"]
        ),
        lifecycles=tuple(
            DecisionLifecycle(lifecycle["aggregate"], lifecycle["field"])
            for lifecycle in document.get("lifecycles", ())
        ),
    )
