"""The views of the domain layer's templates: value types, actors, aggregates, ports, scaffolds.

State, events, commands and rejections are readonly types and plain data
(HAR-GEN-PLAINEVT). A value type's constructor is its validating type: it
makes its base's checks and its declared constraints, a gated check only when
every one before it holds, and then calls its validate Fill. A date is held as
its ISO text, which sorts as the calendar does and compares by `===` like
every branded primitive; JS `Date` is an instant, not a day, and `Temporal` is
not on the Stack profile's pinned Node. A value type with
attributes is a readonly record built through each attribute's own
constructor, every violation named by its attribute, with a generated equality
function beside it; a member entity is a readonly record in its root's state
with no equality function (ADR-0058). A list value type is a readonly array
of its item type, built through the item's own constructor, its item count
checked first and every violation named by the item's place, with a generated
equality function that holds equal items in the same order (ADR-0087). Evolve
is generated in full from the
declared mapping, with the lifecycle's moves, the members an event adds, and an
assertion that an event starts, or applies to, an instance as it should. A
decide Fill receives only the deep-readonly state and command, and a validate
Fill only the raw value, so neither has a port to call (ADR-0046). A command
that calls domain services also hands its decide Fill one record of them, each
the generated function that calls the service's Fill inside the crash wrapper
(ADR-0063): a service has no port, so decide stays pure. The allowed-in guard
runs before the decide Fill, which never sees its rejection, and so does an
Existence check (ADR-0078): its rejection is declared, but left out of the
union decide returns.

A command's Decision model is rendered in its aggregate's module, beside the
decide type it is passed into (ADR-0024): its state, a record whose every
field is unset until an event it reads sets it; its key, taken from the
command's fields; which events it reads under that key; and its evolve, all
generated from the declared mapping. The decide Fill receives the folded
state deep-readonly, as data, never a query to call (ADR-0058). It may read
another aggregate's events, whose types it imports from that aggregate's
module, and that aggregate's lifecycle: a field typed by its stages, which each
event read sets to the stage it moves to, or to the initial one when it starts
the aggregate and moves it nowhere (ADR-0081).
"""

import json
from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.code_model import Add, Literal, TypedField
from payload.programs.generator.checks import VIOLATION_SEPARATOR, CheckKind, declared_checks
from payload.programs.generator.crash_marker import MARKER
from payload.programs.generator.plan import FileKind, PlannedRegion, RegionHome, service_region
from payload.programs.generator.unemitted import UnemittedConstructError
from payload.programs.names import camel, pascal
from payload.programs.typescript.layout import fill_path, import_path, path_of
from payload.programs.typescript.primitives import number, raw_type, ts_object

if TYPE_CHECKING:
    from collections.abc import Mapping

    from payload.programs.code_model import (
        CodeActor,
        CodeAggregate,
        CodeCommand,
        CodeEvent,
        CodeModel,
        DecisionEvent,
        DecisionModel,
        EvolveSource,
        Lifecycle,
        Rejection,
        ValueType,
    )
    from payload.programs.generator.checks import DeclaredCheck
    from payload.programs.typescript.rendering import Rendering, View


# The parameter a command's decide receives the domain services it calls by (ADR-0063).
SERVICES = "services"

# The condition under which `raw` breaks a pattern, the date's written form or a declared one.
_MISMATCHED = '!new RegExp({pattern}, "u").test(raw)'
# The condition under which `raw` breaks each kind of declared check.
VIOLATED: Mapping[CheckKind, str] = MappingProxyType(
    {
        CheckKind.WHOLE: "!Number.isInteger(raw)",
        CheckKind.FINITE: "!Number.isFinite(raw)",
        CheckKind.DATE_FORM: _MISMATCHED,
        CheckKind.CALENDAR_DATE: "!isCalendarDate(raw)",
        CheckKind.MIN_LENGTH: "raw.length < {bound}",
        CheckKind.MAX_LENGTH: "raw.length > {bound}",
        CheckKind.PATTERN: _MISMATCHED,
        CheckKind.MINIMUM: "raw < {bound}",
        CheckKind.MAXIMUM: "raw > {bound}",
        CheckKind.ONE_OF: "!{options}.includes(raw)",
    }
)


def actor_fields(actor: CodeActor) -> tuple[TypedField, ...]:
    """Return what an Actor carries: its identity, then each name it acts for (ADR-0042)."""
    return (actor.identity, *actor.acts_for)


def value_type_names(model: CodeModel) -> frozenset[str]:
    """Return the names of the value types, whose constructors validate; an id type does not."""
    return frozenset(value.name for value in model.value_types)


def guard_rejection(root: CodeAggregate, command: CodeCommand) -> str | None:
    """Return the allowed-in guard's rejection type when the command's decide starts with one.

    A creating command has no stage to be refused in, so only a target command
    of an aggregate with a lifecycle is guarded.
    """
    if root.lifecycle is None or command.creates:
        return None
    return pascal(root.lifecycle.rejection)


def command_fields(aggregate: CodeAggregate, command: CodeCommand) -> tuple[TypedField, ...]:
    """Return the typed command's fields: a creating command also carries the new identity."""
    if command.creates:
        identity = aggregate.identity
        return (TypedField(identity.field, identity.type), *command.fields)
    return command.fields


def value_types(_element: str, rendering: Rendering) -> View:
    """Every id type, a branded string, and every value type with its validating constructor."""
    model = rendering.model
    regions = _validate_regions(rendering)
    values = sorted(model.value_types, key=lambda value: value.name)
    return {
        "id_types": sorted(model.id_types),
        "values": [_value(model, value, regions.get(value.name)) for value in values],
        "fills": [
            {"element": region.element, "path": import_path(rendering.path, fill_path(region))}
            for region in regions.values()
        ],
        "separator": VIOLATION_SEPARATOR,
        "calendar_date": _checks_a_calendar_date(values),
        "imports": {"crash": rendering.imports(FileKind.CRASH)},
    }


def _checks_a_calendar_date(values: list[ValueType]) -> bool:
    """Whether any value type's constructor asks the calendar, so `isCalendarDate` is written."""
    kinds = (check.kind for value in values for check in declared_checks(value))
    return CheckKind.CALENDAR_DATE in kinds


def _validate_regions(rendering: Rendering) -> dict[str, PlannedRegion]:
    return {
        region.element: region
        for region in rendering.inputs.plan.regions
        if region.home is RegionHome.VALIDATE
    }


def _value(model: CodeModel, value: ValueType, region: PlannedRegion | None) -> dict[str, object]:
    if value.list_of is not None:
        return _list(model, value, value.list_of)
    if value.attributes:
        return _value_with_attributes(model, value)
    return {
        "name": value.name,
        "list": False,
        "attributes": (),
        "raw": raw_type(model, value.name),
        "checks": [
            {"condition": violated(check), "violation": check.violation}
            for check in declared_checks(value)
        ],
        "region": None if region is None else region.name,
    }


def _value_with_attributes(model: CodeModel, value: ValueType) -> dict[str, object]:
    """A value type with attributes: its record, its constructor's steps, its equality.

    An attribute of a value type is built by that type's validating
    constructor, and a violation is reported under the attribute's name; an
    attribute of an id type is branded and admits any value.
    """
    validating = value_type_names(model)
    checked = [a for a in value.attributes if a.type in validating]
    return {
        "name": value.name,
        "list": False,
        "raw": raw_type(model, value.name),
        "attributes": value.attributes,
        "checked": [
            {
                "field": a.field,
                "type": a.type,
                "reported": f"`{a.field}: ${{{a.field}Checked.violation}}`",
            }
            for a in checked
        ],
        "built": ", ".join(f"{a.field}: {_built(a, checked)}" for a in value.attributes),
        "equal": " && ".join(_equal(model, a) for a in value.attributes),
    }


def _list(model: CodeModel, value: ValueType, item: str) -> dict[str, object]:
    """A list value type: its array type, its item-count checks, how it builds and compares items.

    An item of a value type is built by that type's validating constructor, a
    violation reported under the item's place, counted from one; an item of an
    id type is branded and admits any value.
    """
    return {
        "name": value.name,
        "list": True,
        "item": item,
        "raw": raw_type(model, value.name),
        "checks": [
            {"condition": violated(check), "violation": check.violation}
            for check in declared_checks(value)
        ],
        "checked": item in value_type_names(model),
        "equal": equality(model, item, ("item", "other")),
    }


def _built(attribute: TypedField, checked: list[TypedField]) -> str:
    """Return the attribute's typed value: its checked constructor's, or its branded id."""
    if attribute in checked:
        return f"{attribute.field}Checked.value"
    return f"to{attribute.type}(raw.{attribute.field})"


def _equal(model: CodeModel, attribute: TypedField) -> str:
    """Return the test that two values agree on `attribute`: by its equality function, or `===`."""
    field = attribute.field
    return equality(model, attribute.type, (f"a.{field}", f"b.{field}"))


def equality(model: CodeModel, type_name: str, sides: tuple[str, str]) -> str:
    """Return the test that the two sides, values of `type_name`, are equal (ADR-0058).

    A value type with attributes or a list is compared by its generated
    equality function; a branded primitive by `===`.
    """
    left, right = sides
    function = equality_function(model, type_name)
    return f"{left} === {right}" if function is None else f"{function}({left}, {right})"


def equality_function(model: CodeModel, type_name: str) -> str | None:
    """Return the equality function of a value type with attributes or a list; None otherwise."""
    value_type = model.value_type(type_name)
    composite = value_type is not None and (value_type.attributes or value_type.list_of)
    return f"equals{type_name}" if composite else None


def violated(check: DeclaredCheck) -> str:
    """Return the TypeScript condition that holds when `raw` breaks the check.

    A gated check's condition also asks that no check before it found a violation.
    """
    template = VIOLATED[check.kind]
    condition = template.format(
        bound=number(check.bound) if "{bound}" in template else "",
        pattern=json.dumps(check.bound),
        options=json.dumps(list(check.options)),
    )
    return f"violations.length === 0 && {condition}" if check.gated else condition


def actors(_element: str, rendering: Rendering) -> View:
    """Each actor, carrying its name, its identity and what it acts for, and their id types."""
    model = rendering.model
    return {
        "actors": [{"name": a.name, "fields": actor_fields(a)} for a in model.actors],
        "id_types": sorted({f.type for a in model.actors for f in actor_fields(a)}),
    }


def static(_element: str, _rendering: Rendering) -> View:
    """No view: the template's text is the same for every model."""
    return {}


def crash(_element: str, _rendering: Rendering) -> View:
    """The crash wrapper's marker: the Generator core's, so the core's parser reads it back."""
    return {"marker": MARKER}


def aggregate(element: str, rendering: Rendering) -> View:
    """An aggregate's state, events, rejections, typed commands with their guards, and evolve."""
    root = rendering.aggregate(element)
    lifecycle = root.lifecycle
    commands = [_command(rendering, root, command) for command in root.commands]
    return {
        "root": root,
        "lifecycle": lifecycle,
        "members": root.members,
        "state": _state(root),
        "imports": {
            "crash": rendering.imports(FileKind.CRASH),
            "deep_readonly": rendering.imports(FileKind.DEEP_READONLY),
            "decision": rendering.imports(FileKind.DECISION),
            "value_types": rendering.imports(FileKind.VALUE_TYPES),
        },
        "value_types": _used_types(root),
        "services": [
            {"type": pascal(service), "path": rendering.imports(FileKind.DOMAIN_SERVICE, service)}
            for service in sorted({s for c in root.commands for s in c.services})
        ],
        "equalities": sorted(
            {name for c in root.commands for name in _key_equalities(rendering.model, root, c)}
        ),
        "commands": commands,
        "read": [
            {"types": _read_types(root, other), "path": rendering.imports(FileKind.AGGREGATE, name)}
            for name, other in read_aggregates(rendering.model, root).items()
        ],
        "cases": [_evolve_case(root, event) for event in root.events],
        "where": f"{root.name} evolve",
    }


def _first_declared(root: CodeAggregate, command: CodeCommand) -> tuple[Rejection, ...]:
    """The command's rejections no earlier command of `root` declares: each type is declared once.

    Two commands may refuse with one rejection; the model check holds its fields the same.
    """
    earlier = root.commands[: root.commands.index(command)]
    seen = {rejection.name for other in earlier for rejection in other.rejections}
    return tuple(r for r in command.rejections if r.name not in seen)


def read_aggregates(model: CodeModel, root: CodeAggregate) -> dict[str, CodeAggregate]:
    """Return each other aggregate whose events a Decision model of `root` reads, in model order."""
    read = {
        event.event
        for command in root.commands
        if command.decision_model is not None
        for event in command.decision_model.events
    }
    return {
        a.name: a
        for a in model.aggregates
        if a.name != root.name and any(e.name in read for e in a.events)
    }


def _read_types(root: CodeAggregate, other: CodeAggregate) -> list[str]:
    """The types `root`'s module imports from `other`'s: its events, those read, its stages."""
    models = [c.decision_model for c in root.commands if c.decision_model is not None]
    read = {event.event for model in models for event in model.events}
    stages = any(lc.aggregate == other.name for model in models for lc in model.lifecycles)
    types = [
        f"{pascal(other.name)}Event",
        *(pascal(e.name) for e in other.events if e.name in read),
    ]
    return sorted([*types, *([f"{pascal(other.name)}Status"] if stages else [])])


def _state(root: CodeAggregate) -> str:
    """The state's members: its fields, each member entities' field, then its lifecycle stage."""
    members = [f"readonly {f.field}: {f.type};" for f in root.state]
    members += [f"readonly {m.field}: readonly {m.name}[];" for m in root.members]
    if root.lifecycle is not None:
        members.append(f"readonly {root.lifecycle.field}: {pascal(root.name)}Status;")
    return " ".join(members)


def _used_types(root: CodeAggregate) -> list[str]:
    fields = [
        *root.state,
        *(f for m in root.members for f in m.fields),
        *(f for c in root.commands for f in command_fields(root, c)),
        *(f for c in root.commands for r in c.rejections for f in r.fields),
        *(f for c in root.commands if c.decision_model for f in c.decision_model.state),
        *(f for e in root.events for f in e.fields),
    ]
    return sorted({field.type for field in fields})


def _command(rendering: Rendering, root: CodeAggregate, command: CodeCommand) -> dict[str, object]:
    region = PlannedRegion(RegionHome.DECIDE, command.name, root.name)
    rejection = f"{pascal(command.name)}Rejection"
    guarded_by = guard_rejection(root, command)
    inputs = decide_inputs(root, command)
    return {
        "name": command.name,
        "fields": command_fields(root, command),
        "rejections": command.rejections,
        "declared_rejections": _first_declared(root, command),
        "decided_rejections": command.decided_rejections,
        "fill": import_path(rendering.path, fill_path(region)),
        "guard": _guard(root, command),
        "allowed": _allowed(root, command),
        "decided": rejection if guarded_by is None else f"{rejection} | {guarded_by}",
        "services": ", ".join(f"readonly {camel(s)}: {pascal(s)};" for s in command.services),
        "fill_parameters": ", ".join(_fill_parameter(name, type_) for name, type_ in inputs),
        "parameters": ", ".join(f"{name}: {type_}" for name, type_ in inputs),
        "arguments": ", ".join(name for name, _type in inputs),
        "decision_model": _decision_model(rendering.model, root, command),
    }


def _fill_parameter(name: str, type_: str) -> str:
    """Return one parameter of the decide Fill: its data deep-readonly, its services as they are."""
    return f"{name}: {type_}" if name == SERVICES else f"{name}: DeepReadonly<{type_}>"


def decide_inputs(root: CodeAggregate, command: CodeCommand) -> list[tuple[str, str]]:
    """Return what a command's decision is given, each name with its type, in order.

    A target command's state first, then the typed command, then the Decision
    model's state when the command declares one, then the domain services it
    calls when it calls any.
    """
    name = pascal(command.name)
    inputs = [] if command.creates else [("state", f"{pascal(root.name)}State")]
    inputs.append(("command", name))
    if command.decision_model is not None:
        inputs.append(("model", f"{name}DecisionModel"))
    if command.services:
        inputs.append((SERVICES, f"{name}Services"))
    return inputs


def _decision_model(
    model: CodeModel, root: CodeAggregate, command: CodeCommand
) -> dict[str, object] | None:
    """A command's Decision model: its state, its key, the events it reads, and its evolve."""
    decision_model = command.decision_model
    if decision_model is None:
        return None
    key_types = {f.field: f.type for f in command_fields(root, command)}
    owners = {e.name: a for a in model.aggregates for e in a.events}
    stages = [
        f"readonly {lc.field}?: {pascal(lc.aggregate)}Status;" for lc in decision_model.lifecycles
    ]
    read = read_aggregates(model, root)
    return {
        "state": " ".join(
            [*(f"readonly {f.field}?: {f.type};" for f in decision_model.state), *stages]
        ),
        "key": decision_key_fields(root, command),
        "events": [pascal(event.event) for event in decision_model.events],
        "subject": " | ".join(f"{pascal(name)}Event" for name in (root.name, *read)),
        "reads": " || ".join(
            f"({_reads(model, key_types, event)})" for event in decision_model.events
        ),
        "cases": [
            {
                "type": pascal(event.event),
                "assignments": ", ".join(
                    [
                        *(
                            f"{state}: {_evolved(state, source, starts=False)}"
                            for state, source in event.evolve.items()
                        ),
                        *_stages_set(decision_model, owners[event.event], event),
                    ]
                ),
            }
            for event in decision_model.events
        ],
    }


def _stages_set(
    decision_model: DecisionModel, owner: CodeAggregate, read: DecisionEvent
) -> list[str]:
    """Each lifecycle field a read sets: to the stage its aggregate moves to on the event.

    Only a read under a key that holds the aggregate's identity sets it, as the Draft declares.
    """
    lifecycle = owner.lifecycle
    found = next((e for e in owner.events if e.name == read.event), None)
    if lifecycle is None or found is None or owner.identity.field not in read.key:
        return []
    stage = _moved_to(lifecycle, found, starts=read.event in owner.starting_events)
    return [
        f"{lc.field}: {json.dumps(stage)}"
        for lc in decision_model.lifecycles
        if lc.aggregate == owner.name and stage is not None
    ]


def decision_key_fields(root: CodeAggregate, command: CodeCommand) -> tuple[TypedField, ...]:
    """Return the command's fields its Decision model's key reads, in the command's order.

    A command with no Decision model has no key, so none.
    """
    model = command.decision_model
    keyed = set() if model is None else {f for event in model.events for f in event.key.values()}
    return tuple(f for f in command_fields(root, command) if f.field in keyed)


def _reads(model: CodeModel, key_types: Mapping[str, str], event: DecisionEvent) -> str:
    """The condition under which an event is one the Decision model reads under the key.

    `key_types` types each command field the key reads; the event's key maps
    each of its fields to the command's field it must equal.
    """
    matches = [
        equality(model, key_types[command_field], (f"event.{event_field}", f"key.{command_field}"))
        for event_field, command_field in event.key.items()
    ]
    return " && ".join([f"event.type === {json.dumps(pascal(event.event))}", *matches])


def _key_equalities(model: CodeModel, root: CodeAggregate, command: CodeCommand) -> list[str]:
    """The equality functions a command's Decision model compares its key fields by."""
    found = (equality_function(model, f.type) for f in decision_key_fields(root, command))
    return [name for name in found if name is not None]


def _allowed(root: CodeAggregate, command: CodeCommand) -> str | None:
    """Return the stages a guarded command's decide Fill is called in, as its comment says them."""
    lifecycle = root.lifecycle
    if lifecycle is None or guard_rejection(root, command) is None:
        return None
    allowed = lifecycle.allowed_in.get(command.name, ())
    stages = " or ".join(allowed) if allowed else "no stage"
    return f"the {root.name}'s {lifecycle.field} is {stages}"


def _guard(root: CodeAggregate, command: CodeCommand) -> str | None:
    """Return the condition that refuses a target command in a stage it is not allowed in."""
    lifecycle = root.lifecycle
    if lifecycle is None or guard_rejection(root, command) is None:
        return None
    allowed = lifecycle.allowed_in.get(command.name, ())
    field = f"state.{lifecycle.field}"
    return " && ".join(f"{field} !== {json.dumps(state)}" for state in allowed) or "true"


def repository_port(element: str, rendering: Rendering) -> View:
    """An aggregate's repository port: load one, save state and new events in one transaction.

    Each Decision model of its commands adds a keyed read of the events it
    reads, and a save conditional on those events being unchanged (ADR-0024).
    """
    root = rendering.aggregate(element)
    return {
        "root": root,
        "decision_models": root.decision_models,
        "imports": {
            "actors": rendering.imports(FileKind.ACTORS),
            "aggregate": rendering.imports(FileKind.AGGREGATE, element),
            "value_types": rendering.imports(FileKind.VALUE_TYPES),
        },
    }


def domain_service(element: str, rendering: Rendering) -> View:
    """A domain service: its inputs and result as plain data, and its Fill called one way.

    The Fill is a function of the deep-readonly inputs alone, so it has no port
    and no state to keep (ADR-0058): the Code-model schema gives a domain
    service no ports (ADR-0063), so this view renders no port parameter.
    """
    service = rendering.domain_service(element)
    region = service_region(service.name)
    return {
        "service": service,
        "region": region.name,
        "fill": import_path(rendering.path, fill_path(region)),
        "value_types": sorted({f.type for f in (*service.inputs, *service.result)}),
        "imports": {
            "crash": rendering.imports(FileKind.CRASH),
            "deep_readonly": rendering.imports(FileKind.DEEP_READONLY),
            "value_types": rendering.imports(FileKind.VALUE_TYPES),
        },
    }


def scaffold(region: PlannedRegion) -> View:
    """A region's scaffold: it throws RegionUnfilled until it is filled."""
    fill = fill_path(region)
    # The file that declares the Fill's type: the value types, the service's, the aggregate's,
    # or the read model's.
    owners = {
        RegionHome.VALIDATE: path_of(FileKind.VALUE_TYPES, ""),
        RegionHome.SERVICE: path_of(FileKind.DOMAIN_SERVICE, region.element),
        RegionHome.DECIDE: path_of(FileKind.AGGREGATE, region.aggregate or ""),
        RegionHome.PROJECT: path_of(FileKind.READ_MODEL, region.element),
    }
    owner = owners[region.home]
    return {
        "region": region,
        "imports": {
            "owner": import_path(fill, owner),
            "region_unfilled": import_path(fill, path_of(FileKind.REGION_UNFILLED, "")),
        },
    }


def _evolve_case(root: CodeAggregate, event: CodeEvent) -> dict[str, object]:
    """One case of evolve: an event that sets the identity starts an instance, any other applies.

    A started instance holds no member but those its event adds, and a member
    is added as a copy of the root's members with the new one appended.
    """
    starts = root.identity.field in event.evolve
    assignments = [
        f"{state}: {_evolved(state, source, starts=starts)}"
        for state, source in event.evolve.items()
    ]
    if starts:
        assignments += [f"{m.field}: []" for m in root.members if m.field not in event.evolve]
    status = _moved_to(root.lifecycle, event, starts=starts)
    if status is not None and root.lifecycle is not None:
        assignments.append(f"{root.lifecycle.field}: {json.dumps(status)}")
    return {
        "type": pascal(event.name),
        "event": event.name,
        "starts": starts,
        "assignments": ", ".join(assignments),
    }


def _evolved(state: str, source: EvolveSource, *, starts: bool) -> str:
    """Return the expression evolve sets a state field to: an event field, or the members added.

    Raises:
        UnemittedConstructError: the source is a literal, which the Generator
            core refuses before anything renders.
    """
    if isinstance(source, Literal):
        msg = f"evolve sets {state!r} to a literal, which the generator does not emit yet"
        raise UnemittedConstructError(msg)
    if not isinstance(source, Add):
        return f"event.{source}"
    member = ts_object((field, f"event.{read}") for field, read in source.fields.items())
    return f"[{member}]" if starts else f"[...state.{state}, {member}]"


def _moved_to(lifecycle: Lifecycle | None, event: CodeEvent, *, starts: bool) -> str | None:
    """Return the stage the event moves to; an instance starts in the initial one by default."""
    if lifecycle is None:
        return None
    if event.name in lifecycle.moves_to:
        return lifecycle.moves_to[event.name]
    return lifecycle.initial if starts else None
