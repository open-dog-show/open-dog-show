"""The views of the application layer's templates: actor input, controlling ports, handlers.

A handler is glue only (ADR-0024). Its Input gate converts the Input record by
each value type's validating constructor and collects every violation into one
validation rejection, then checks the Actor against the command's allowed
actors (ADR-0042). It draws a creating command's new identity early from the
id generator, and each other field the command draws from it, such as a
member's identity, which decide reads on the typed command (ADR-0084); takes a
bound field from the Actor, loads a target command's
aggregate, runs each Existence check, which loads the aggregate a field names
through that aggregate's repository port and refuses with the check's
rejection when there is none (ADR-0078), reads its Decision model by the key
the command gives and folds it through the generated evolve, and calls the
decide wrapper inside the crash wrapper, handing it the domain services the
command calls (ADR-0063): each the generated function, so a crash inside a
service is logged once as the service's, and a service still at its scaffold
is the not-implemented outcome naming the service's region. A rejection no
Rule of the command owns is a crash. It maps the scaffold's RegionUnfilled
to the not-implemented outcome, evolves the state and saves it, on the
condition that the Decision model it decided over is unchanged (ADR-0024). A
save that lost a race is the conflict outcome, never a crash, and the handler
does not retry it (ADR-0064).
"""

import json
from typing import TYPE_CHECKING

from payload.programs.code_model import ID_GENERATOR_PORT, TypedField
from payload.programs.generator.plan import FileKind
from payload.programs.names import camel, pascal
from payload.programs.typescript.domain import (
    SERVICES,
    actor_fields,
    command_fields,
    decide_inputs,
    decision_key_fields,
    guard_rejection,
    value_type_names,
)
from payload.programs.typescript.primitives import raw_type, ts_object

if TYPE_CHECKING:
    from payload.programs.code_model import CodeAggregate, CodeCommand, CodeModel, ExistenceCheck
    from payload.programs.typescript.rendering import Rendering, View


def actor_input(_element: str, rendering: Rendering) -> View:
    """The actor as the Input record carries it, and its conversion to the Actor."""
    model = rendering.model
    return {
        "actors": [{"name": a.name, "fields": actor_fields(a)} for a in model.actors],
        "converters": sorted({f"to{f.type}" for a in model.actors for f in actor_fields(a)}),
        "imports": {
            "actors": rendering.imports(FileKind.ACTORS),
            "value_types": rendering.imports(FileKind.VALUE_TYPES),
        },
    }


def controlling_port(element: str, _rendering: Rendering) -> View:
    """A controlling port; the id generator's one operation returns the next id."""
    return {"element": element}


def recording_port(element: str, rendering: Rendering) -> View:
    """The outgoing port to the external system that fulfils a command (ADR-0028).

    Its one operation takes the command's fields and returns nothing.
    """
    port = rendering.port(element)
    return {
        "port": port,
        "value_types": sorted({f.type for f in port.input}),
        "imports": {"value_types": rendering.imports(FileKind.VALUE_TYPES)},
    }


def command_handler(element: str, rendering: Rendering) -> View:
    """A command's Input record, its gate, outcomes, ports and handler."""
    root, command = rendering.command(element)
    model = rendering.model
    validating = _validating(model, command)
    typed = _typed_command(model, root, command)
    return {
        "root": root,
        "command": command,
        "input": [{"field": f.field, "raw": raw_type(model, f.type)} for f in command.input_fields],
        "validating": validating,
        "converters": sorted(
            {f"to{f['type']}" for f in validating} | {c for f in typed if (c := f["converter"])}
        ),
        "typed_command": typed,
        "not_allowed": " && ".join(f"actor.actor !== {json.dumps(a)}" for a in command.actors),
        "region": f"{command.name} decide",
        "decided": ", ".join(
            _decided(command, name) for name, _type in decide_inputs(root, command)
        ),
        "key": _key(root, command),
        "existence_checks": [
            _existence_check(command, check) for check in command.existence_checks
        ],
        "referenced": [
            {
                "name": repository(aggregate),
                "type": f"{pascal(aggregate)}Repository",
                "path": rendering.imports(FileKind.REPOSITORY_PORT, aggregate),
            }
            for aggregate in command.referenced_aggregates
        ],
        **_rejections(root, command, validating=bool(validating)),
        "imports": {
            "actor_input": rendering.imports(FileKind.ACTOR_INPUT),
            "aggregate": rendering.imports(FileKind.AGGREGATE, root.name),
            "repository_port": rendering.imports(FileKind.REPOSITORY_PORT, root.name),
            "value_types": rendering.imports(FileKind.VALUE_TYPES),
            "crash": rendering.imports(FileKind.CRASH),
            "region_unfilled": rendering.imports(FileKind.REGION_UNFILLED),
        },
        "ports": [
            {"name": port, "path": rendering.imports(FileKind.CONTROLLING_PORT, port)}
            for port in command.ports
        ],
        "services": [
            {
                "function": camel(service),
                "path": rendering.imports(FileKind.DOMAIN_SERVICE, service),
            }
            for service in command.services
        ],
    }


def repository(aggregate: str) -> str:
    """Return the name a handler's ports, and a Scenario test, hold an aggregate's repository by."""
    return f"{camel(aggregate)}Repository"


def _existence_check(command: CodeCommand, check: ExistenceCheck) -> dict[str, str]:
    """An Existence check: the repository it loads through, the field, the rejection it builds.

    The model check holds the rejection to one of the command's, carrying only
    fields the command carries (HAR-GATE-MODEL), and the Generator core holds
    it to carry at most the field the check loads by, so it is built from the
    typed command alone.
    """
    rejection = next(r for r in command.rejections if r.name == check.rejection)
    built = [("rejection", json.dumps(pascal(rejection.name)))]
    built += [(f.field, f"command.{check.field}") for f in rejection.fields]
    return {
        "aggregate": check.aggregate,
        "repository": repository(check.aggregate),
        "field": check.field,
        "rejection": ts_object(built),
    }


def _decided(command: CodeCommand, name: str) -> str:
    """Return the argument the handler passes decide for its input `name`.

    It holds a target command's state as it loaded it, and passes each service
    the command calls as the generated function that calls its Fill.
    """
    if name == "state":
        return "loaded.state"
    if name == SERVICES:
        return f"{{ {', '.join(camel(service) for service in command.services)} }}"
    return name


def _key(root: CodeAggregate, command: CodeCommand) -> str | None:
    """The Decision model's key as the handler builds it from the typed command, or None."""
    if command.decision_model is None:
        return None
    fields = decision_key_fields(root, command)
    return ts_object((f.field, f"command.{f.field}") for f in fields)


def _validating(model: CodeModel, command: CodeCommand) -> list[dict[str, str]]:
    """The Input fields a value type's constructor validates; an id type admits any string."""
    values = value_type_names(model)
    return [{"field": f.field, "type": f.type} for f in command.input_fields if f.type in values]


def _rejections(
    root: CodeAggregate, command: CodeCommand, *, validating: bool
) -> dict[str, object]:
    """The rejections the decide wrapper may return, and every one the handler's outcome holds.

    An Existence check's rejection is the handler's own, never decide's (ADR-0078).
    """
    name = pascal(command.name)
    guard = guard_rejection(root, command)
    owned = [pascal(r.name) for r in command.decided_rejections] + ([guard] if guard else [])
    checked = [pascal(check.rejection) for check in command.existence_checks]
    gate = [f"{name}Invalid"] if validating else []
    return {
        "guard_rejection": guard,
        "checked_rejections": checked,
        "owned": owned,
        "not_owned": " && ".join(f"returned !== {json.dumps(owned_name)}" for owned_name in owned),
        "rejections": [
            f"{name}Rejection",
            *checked,
            *([guard] if guard else []),
            *gate,
            "NotAuthorised",
        ],
    }


def _typed_command(
    model: CodeModel, root: CodeAggregate, command: CodeCommand
) -> list[dict[str, str]]:
    """Each field of the typed command, the expression it is built by, and its converter."""
    values = value_type_names(model)
    identity = root.identity
    fields = []
    for field in command_fields(root, command):
        if command.creates and field.field == identity.field:
            fields.append(_drawn(TypedField(identity.field, identity.type)))
        elif field.field in command.from_id_generator:
            fields.append(_drawn(field))
        elif field.field in command.from_actor:
            source = f"actor.{command.from_actor[field.field]}"
            fields.append({"field": field.field, "source": source, "converter": ""})
        elif field.type in values:
            source = f"{field.field}Checked.value"
            fields.append({"field": field.field, "source": source, "converter": ""})
        else:
            converter = f"to{field.type}"
            source = f"{converter}(input.{field.field})"
            fields.append({"field": field.field, "source": source, "converter": converter})
    return fields


def _drawn(field: TypedField) -> dict[str, str]:
    """A field drawn early from the id generator, converted to its id type.

    It is a creating command's new identity (ADR-0027, row 2), which the
    Generator core refuses provided, or a field the command draws (ADR-0084),
    which the model constraints hold to an id type on a command with the port.
    """
    converter = f"to{field.type}"
    source = f"{converter}(ports.{camel(ID_GENERATOR_PORT)}.next())"
    return {"field": field.field, "source": source, "converter": converter}
