"""Names: every name the Code model cites is declared, and none is declared twice.

The Code model is a named graph (ADR-0024): every relationship is a reference
by name, to an element of the Code model or to a Slice or Rule of the Context
model. A name nothing declares would reach a generated file or fail late inside
a template; a name declared twice makes a reference ambiguous, so a command
names one aggregate. Each miss names the kind, the name and the element that
cites it, in the model's order.
"""

from collections import Counter
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.code_model import (
    CONTEXT_PATH,
    ID_GENERATOR_PORT,
    Add,
    IdentityStrategy,
    Literal,
    PortKind,
    TypedField,
    aggregate_path,
)
from payload.programs.model_constraints.violation import Violation

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Iterator, Mapping

    from payload.programs.code_model import (
        CodeAggregate,
        CodeCommand,
        CodeModel,
        DomainService,
        EvolveSource,
        Lifecycle,
        Policy,
        PolicyCondition,
        ReadModel,
        Rejection,
    )
    from payload.programs.model_constraints.models import Models

UNRESOLVED = "unresolved-name"
DUPLICATE = "duplicate-name"
RULES = (DUPLICATE, UNRESOLVED)
"""The tool rule of every names check."""


@dataclass(frozen=True)
class _Declared:
    """What the two models declare, by kind; what a policy may issue and a service take."""

    types: frozenset[str]
    actors: frozenset[str]
    ports: frozenset[str]
    services: Mapping[str, frozenset[str]]
    read_models: frozenset[str]
    events: Mapping[str, frozenset[str]]
    issuable: Mapping[str, frozenset[str]]
    rules_of: Mapping[str, frozenset[str]]
    lifecycle_aggregates: frozenset[str]

    @property
    def rules(self) -> frozenset[str]:
        """Every Rule of every Slice."""
        return frozenset(rule for rules in self.rules_of.values() for rule in rules)


def _declared(models: Models) -> _Declared:
    code = models.code
    commands = {c.name: _names_of(c.fields) for a in code.aggregates for c in a.commands}
    ports = {p.name: _names_of(p.input) for p in code.ports if p.kind is PortKind.RECORDING}
    return _Declared(
        types=frozenset({*code.id_types, *(v.name for v in code.value_types)}),
        actors=frozenset(a.name for a in code.actors),
        ports=frozenset(p.name for p in code.ports),
        services=MappingProxyType({s.name: _names_of(s.inputs) for s in code.domain_services}),
        read_models=frozenset(r.name for r in code.read_models),
        events=MappingProxyType(
            {e.name: _names_of(e.fields) for a in code.aggregates for e in a.events}
        ),
        issuable=MappingProxyType({**commands, **ports}),
        rules_of=MappingProxyType(
            {s.name: frozenset(r.name for r in s.rules) for s in models.context.slices}
        ),
        lifecycle_aggregates=frozenset(a.name for a in code.aggregates if a.lifecycle is not None),
    )


def _names_of(fields: Iterable[TypedField]) -> frozenset[str]:
    return frozenset(f.field for f in fields)


@dataclass(frozen=True)
class _Citer:
    """The element that cites names, and the file it is in."""

    path: str
    where: str

    def miss(self, kind: str, name: str) -> Violation:
        """Return the violation of citing `name` of `kind`, which nothing declares."""
        reason = f"the Code model names the {kind} {name!r} in {self.where}, which does not exist"
        return Violation(UNRESOLVED, self.path, reason)

    def check(
        self, kind: str, names: Iterable[str], declared: Collection[str]
    ) -> Iterator[Violation]:
        """Yield a miss for each of `names` not among `declared`, in order."""
        return (self.miss(kind, name) for name in names if name not in declared)


def unresolved(models: Models) -> list[Violation]:
    """Return a violation per name the Code model cites that nothing declares, in model order."""
    declared = _declared(models)
    code = models.code
    return [
        *_undeclared_types(code, declared),
        *_undeclared_actors_ports_and_services(code, declared),
        *_unknown_slices_and_rules(code, declared),
        *_unmapped_evolve_fields(code),
        *_context_elements(code, declared),
        *_aggregate_elements(code, declared),
    ]


def _typed_fields(code: CodeModel) -> Iterator[tuple[_Citer, TypedField]]:
    """Yield every typed field of the model with the element it belongs to."""
    context = _context_citers(code)
    for citer, fields in context:
        yield from ((citer, f) for f in fields)
    for aggregate in code.aggregates:
        yield from _aggregate_typed_fields(aggregate)


def _context_citers(code: CodeModel) -> Iterator[tuple[_Citer, tuple[TypedField, ...]]]:
    for actor in code.actors:
        yield _Citer(CONTEXT_PATH, f"actor {actor.name!r}"), (actor.identity, *actor.acts_for)
    for value_type in code.value_types:
        yield _Citer(CONTEXT_PATH, f"value type {value_type.name!r}"), value_type.attributes
    for port in code.ports:
        yield _Citer(CONTEXT_PATH, f"port {port.name!r}"), port.input
    for service in code.domain_services:
        citer = _Citer(CONTEXT_PATH, f"domain service {service.name!r}")
        yield citer, (*service.inputs, *service.result)
    for read_model in code.read_models:
        yield _Citer(CONTEXT_PATH, f"read model {read_model.name!r}"), read_model.fields


def _aggregate_typed_fields(aggregate: CodeAggregate) -> Iterator[tuple[_Citer, TypedField]]:
    path = aggregate_path(aggregate.name)
    citer = _Citer(path, f"aggregate {aggregate.name!r}")
    identity = aggregate.identity
    yield citer, TypedField(identity.field, identity.type)
    yield from ((citer, f) for f in aggregate.state)
    for member in aggregate.members:
        yield from ((_Citer(path, f"member entity {member.name!r}"), f) for f in member.fields)
    for command in aggregate.commands:
        command_citer = _Citer(path, f"command {command.name!r}")
        yield from ((command_citer, f) for f in command.fields)
        yield from ((command_citer, f) for r in command.rejections for f in r.fields)
        if command.decision_model is not None:
            yield from ((command_citer, f) for f in command.decision_model.state)
    for event in aggregate.events:
        yield from ((_Citer(path, f"event {event.name!r}"), f) for f in event.fields)


def _undeclared_types(code: CodeModel, declared: _Declared) -> Iterator[Violation]:
    for citer, field in _typed_fields(code):
        if field.type not in declared.types:
            yield citer.miss("type", field.type)


def _undeclared_actors_ports_and_services(
    code: CodeModel, declared: _Declared
) -> Iterator[Violation]:
    for aggregate in code.aggregates:
        path = aggregate_path(aggregate.name)
        generated = aggregate.identity.strategy is IdentityStrategy.ID_GENERATOR
        if generated and ID_GENERATOR_PORT not in declared.ports:
            yield _Citer(path, f"the identity of aggregate {aggregate.name!r}").miss(
                "port", ID_GENERATOR_PORT
            )
        for command in aggregate.commands:
            citer = _Citer(path, f"command {command.name!r}")
            yield from citer.check("actor", command.actors, declared.actors)
            yield from citer.check("port", command.ports, declared.ports)
            yield from citer.check("domain service", command.services, declared.services)


def _slicings(code: CodeModel) -> Iterator[tuple[_Citer, str | None, tuple[str, ...]]]:
    """Yield every element that names a Slice and the Rules it owns there."""
    for aggregate in code.aggregates:
        path = aggregate_path(aggregate.name)
        for command in aggregate.commands:
            yield _Citer(path, f"command {command.name!r}"), command.slice, command.rules
    elements: Iterable[tuple[str, DomainService | ReadModel | Policy]] = (
        *(("domain service", s) for s in code.domain_services),
        *(("read model", r) for r in code.read_models),
        *(("policy", p) for p in code.policies),
    )
    for kind, element in elements:
        yield _Citer(CONTEXT_PATH, f"{kind} {element.name!r}"), element.slice, element.rules


def _unknown_slices_and_rules(code: CodeModel, declared: _Declared) -> Iterator[Violation]:
    for citer, slice_, rules in _slicings(code):
        if slice_ is None:
            yield from citer.check("Rule", rules, declared.rules)
        elif slice_ not in declared.rules_of:
            yield citer.miss("Slice", slice_)
        else:
            yield from citer.check("Rule", rules, declared.rules_of[slice_])


@dataclass(frozen=True)
class _Evolved:
    """What an evolve may set and read: state fields, event fields, and members' fields by field."""

    state: Collection[str]
    fields: Collection[str]
    members: Mapping[str, frozenset[str]] = MappingProxyType({})


def _unmapped_evolve_fields(code: CodeModel) -> Iterator[Violation]:
    for aggregate in code.aggregates:
        path = aggregate_path(aggregate.name)
        state = _names_of(aggregate.state)
        members = {m.field: _names_of(m.fields) for m in aggregate.members}
        for event in aggregate.events:
            citer = _Citer(path, f"the evolve of event {event.name!r}")
            evolved = _Evolved(state, _names_of(event.fields), MappingProxyType(members))
            yield from _evolve_misses(citer, event.evolve, evolved)


def _evolve_misses(
    citer: _Citer, evolve: Mapping[str, EvolveSource], evolved: _Evolved
) -> Iterator[Violation]:
    """Yield a miss for each field `evolve` sets and each event field it reads that lack.

    A member is added only to a field that holds member entities, and every
    other source sets a state field.
    """
    for state_field, source in evolve.items():
        if isinstance(source, Add):
            yield from _add_misses(citer, (state_field, source), evolved)
            continue
        if state_field not in evolved.state:
            yield citer.miss("state field", state_field)
        if not isinstance(source, Literal) and source not in evolved.fields:
            yield citer.miss("event field", source)


def _add_misses(citer: _Citer, added: tuple[str, Add], evolved: _Evolved) -> Iterator[Violation]:
    """Yield a miss for a field that holds no member, a member field or an event field lacking."""
    field, add = added
    members = evolved.members.get(field)
    if members is None:
        yield citer.miss("member entities' field", field)
    else:
        yield from citer.check("member field", add.fields.keys(), members)
    yield from citer.check("event field", add.fields.values(), evolved.fields)


def _context_elements(code: CodeModel, declared: _Declared) -> Iterator[Violation]:
    for value_type in code.value_types:
        citer = _Citer(CONTEXT_PATH, f"value type {value_type.name!r}")
        yield from citer.check("Rule", value_type.validate or (), declared.rules)
    for read_model in code.read_models:
        yield from _read_model_names(read_model, declared)
    for policy in code.policies:
        yield from _policy_names(policy, declared)


def _read_model_names(read_model: ReadModel, declared: _Declared) -> Iterator[Violation]:
    citer = _Citer(CONTEXT_PATH, f"read model {read_model.name!r}")
    fields = _names_of(read_model.fields)
    yield from citer.check("field", read_model.key, fields)
    yield from citer.check("actor", read_model.readers, declared.actors)
    yield from citer.check("Rule", read_model.project or (), declared.rules)
    for source in read_model.sources:
        if source.event not in declared.events:
            yield citer.miss("event", source.event)
            continue
        yield from citer.check("field", source.mapping.keys(), fields)
        yield from citer.check(
            "event field", source.mapping.values(), declared.events[source.event]
        )


def _policy_names(policy: Policy, declared: _Declared) -> Iterator[Violation]:
    citer = _Citer(CONTEXT_PATH, f"policy {policy.name!r}")
    yield from citer.check("event", policy.triggers, declared.events)
    if policy.consults is not None:
        yield from citer.check("read model", (policy.consults,), declared.read_models)
    if policy.issues not in declared.issuable:
        yield citer.miss("command", policy.issues)
    else:
        yield from citer.check(
            "command field", policy.mapping.keys(), declared.issuable[policy.issues]
        )
    yield from _from_triggers(citer, policy.mapping.values(), _triggers(policy, declared))
    if policy.condition is not None:
        yield from _condition_names(policy, policy.condition, declared)


def _condition_names(
    policy: Policy, condition: PolicyCondition, declared: _Declared
) -> Iterator[Violation]:
    """Yield a miss for the condition's service, each input it lacks, each trigger field lacking."""
    citer = _Citer(CONTEXT_PATH, f"the condition of policy {policy.name!r}")
    service = condition.service
    if service not in declared.services:
        yield citer.miss("domain service", service)
    else:
        kind = f"input of {service!r}"
        yield from citer.check(kind, condition.inputs.keys(), declared.services[service])
    yield from _from_triggers(citer, condition.inputs.values(), _triggers(policy, declared))


def _triggers(policy: Policy, declared: _Declared) -> tuple[frozenset[str], ...]:
    """Return the fields of each trigger of `policy` the model declares, in trigger order."""
    return tuple(declared.events[t] for t in policy.triggers if t in declared.events)


def _from_triggers(
    citer: _Citer, fields: Iterable[str], triggers: tuple[frozenset[str], ...]
) -> Iterator[Violation]:
    """Yield a miss for each of `fields` a trigger lacks, trigger by trigger."""
    names = tuple(fields)
    for trigger_fields in triggers:
        yield from citer.check("event field", names, trigger_fields)


def _aggregate_elements(code: CodeModel, declared: _Declared) -> Iterator[Violation]:
    for aggregate in code.aggregates:
        if aggregate.lifecycle is not None:
            yield from _lifecycle_names(aggregate, aggregate.lifecycle)
        for command in aggregate.commands:
            yield from _command_names(aggregate, command, declared)


def _lifecycle_names(aggregate: CodeAggregate, lifecycle: Lifecycle) -> Iterator[Violation]:
    citer = _Citer(aggregate_path(aggregate.name), f"the lifecycle of aggregate {aggregate.name!r}")
    states = frozenset(lifecycle.states)
    yield from citer.check("state", (lifecycle.initial,), states)
    yield from citer.check(
        "command", lifecycle.allowed_in.keys(), {c.name for c in aggregate.commands}
    )
    yield from citer.check("state", (s for ss in lifecycle.allowed_in.values() for s in ss), states)
    yield from citer.check("event", lifecycle.moves_to.keys(), {e.name for e in aggregate.events})
    yield from citer.check("state", lifecycle.moves_to.values(), states)
    yield from citer.check("state", lifecycle.only_in.keys(), states)
    only_in = (f for fields in lifecycle.only_in.values() for f in fields)
    yield from citer.check("state field", only_in, _names_of(aggregate.state))


def _command_names(
    aggregate: CodeAggregate, command: CodeCommand, declared: _Declared
) -> Iterator[Violation]:
    citer = _Citer(aggregate_path(aggregate.name), f"command {command.name!r}")
    yield from citer.check("field", command.from_actor.keys(), _names_of(command.fields))
    yield from citer.check("field", command.from_id_generator, _names_of(command.fields))
    yield from citer.check("Rule", (r.rule for r in command.rejections), command.rules)
    yield from _decision_model_names(citer, command, declared)


def _decision_model_names(
    citer: _Citer, command: CodeCommand, declared: _Declared
) -> Iterator[Violation]:
    model = command.decision_model
    if model is None:
        return
    stages_of = (lifecycle.aggregate for lifecycle in model.lifecycles)
    yield from citer.check("aggregate with a lifecycle", stages_of, declared.lifecycle_aggregates)
    state = _names_of(model.state)
    for read in model.events:
        if read.event not in declared.events:
            yield citer.miss("event", read.event)
            continue
        fields = declared.events[read.event]
        yield from citer.check("event field", read.key.keys(), fields)
        yield from citer.check("command field", read.key.values(), _names_of(command.fields))
        yield from _evolve_misses(citer, read.evolve, _Evolved(state, fields))


def duplicates(code: CodeModel) -> list[Violation]:
    """Return a violation per name declared twice where a reference must find one element."""
    return [
        *_twice(CONTEXT_PATH, "type", [*code.id_types, *(v.name for v in code.value_types)]),
        *_member_names(code),
        *_twice(CONTEXT_PATH, "actor", [a.name for a in code.actors]),
        *_twice(CONTEXT_PATH, "port", [p.name for p in code.ports]),
        *_twice(CONTEXT_PATH, "domain service", [s.name for s in code.domain_services]),
        *_twice(CONTEXT_PATH, "read model", [r.name for r in code.read_models]),
        *_twice(CONTEXT_PATH, "policy", [p.name for p in code.policies]),
        *_duplicate_commands(code),
        *_duplicate_events(code),
        *_lifecycle_fields(code),
        *_decision_lifecycle_fields(code),
        *_rejections_apart(code),
    ]


def _lifecycle_fields(code: CodeModel) -> Iterator[Violation]:
    """Yield a lifecycle field that is also a state field of its aggregate."""
    for aggregate in code.aggregates:
        lifecycle = aggregate.lifecycle
        if lifecycle is not None and lifecycle.field in _names_of(aggregate.state):
            field = lifecycle.field
            reason = f"the lifecycle field {field!r} of {aggregate.name!r} is also a state field"
            yield Violation(DUPLICATE, aggregate_path(aggregate.name), reason)


def _rejections_apart(code: CodeModel) -> Iterator[Violation]:
    """Yield a rejection two commands of one aggregate declare with different fields.

    The aggregate declares each rejection once, for every command refusing with it.
    """
    for aggregate in code.aggregates:
        first: dict[str, Rejection] = {}
        for rejection in (r for command in aggregate.commands for r in command.rejections):
            if first.setdefault(rejection.name, rejection).fields != rejection.fields:
                reason = (
                    f"the rejection {rejection.name!r} of {aggregate.name!r}"
                    " is declared with different fields"
                )
                yield Violation(DUPLICATE, aggregate_path(aggregate.name), reason)


def _decision_lifecycle_fields(code: CodeModel) -> Iterator[Violation]:
    """Yield a Decision model's lifecycle field that is also a field of its state."""
    for aggregate in code.aggregates:
        path = aggregate_path(aggregate.name)
        for command in aggregate.commands:
            yield from _decision_fields_twice(path, command)


def _decision_fields_twice(path: str, command: CodeCommand) -> Iterator[Violation]:
    model = command.decision_model
    if model is None:
        return
    fields = [*(f.field for f in model.state), *(lc.field for lc in model.lifecycles)]
    for field, count in Counter(fields).items():
        if count > 1:
            reason = f"the Decision model of {command.name!r} holds {field!r} {count} times"
            yield Violation(DUPLICATE, path, reason)


def _member_names(code: CodeModel) -> Iterator[Violation]:
    """Yield a member entity named as a type is, or held in a field its aggregate already uses."""
    types = {*code.id_types, *(v.name for v in code.value_types)}
    for aggregate in code.aggregates:
        path = aggregate_path(aggregate.name)
        lifecycle = () if aggregate.lifecycle is None else (aggregate.lifecycle.field,)
        used = [*(f.field for f in aggregate.state), *lifecycle]
        for member in aggregate.members:
            if member.name in types:
                reason = f"the member entity {member.name!r} is also declared as a type"
                yield Violation(DUPLICATE, path, reason)
            if member.field in used:
                reason = f"the field {member.field!r} of {aggregate.name!r} holds two things"
                yield Violation(DUPLICATE, path, reason)
            used.append(member.field)


def _twice(path: str, kind: str, names: list[str]) -> Iterator[Violation]:
    for name, count in Counter(names).items():
        if count > 1:
            yield Violation(DUPLICATE, path, f"the {kind} {name!r} is declared {count} times")


def _duplicate_commands(code: CodeModel) -> Iterator[Violation]:
    """Yield a command declared under two aggregates, or under an aggregate and as a port."""
    seen: dict[str, str] = {
        p.name: CONTEXT_PATH for p in code.ports if p.kind is PortKind.RECORDING
    }
    for aggregate in code.aggregates:
        path = aggregate_path(aggregate.name)
        for command in aggregate.commands:
            if command.name in seen:
                reason = f"the command {command.name!r} is also declared in {seen[command.name]}"
                yield Violation(DUPLICATE, path, reason)
            seen.setdefault(command.name, path)


def _duplicate_events(code: CodeModel) -> Iterator[Violation]:
    seen: dict[str, str] = {}
    for aggregate in code.aggregates:
        path = aggregate_path(aggregate.name)
        for event in aggregate.events:
            if event.name in seen:
                reason = f"the event {event.name!r} is also declared in {seen[event.name]}"
                yield Violation(DUPLICATE, path, reason)
            seen.setdefault(event.name, path)
