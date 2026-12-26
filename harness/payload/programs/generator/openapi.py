"""The OpenAPI wire declaration (ADR-0024, ADR-0048): computed by the core, read-only.

Stack-neutral: the Code model supplies every body, constraint, rejection and
event shape and marks what is exposed; the Wire mapping adds the verb, the path
and the status of each rejection and of the conflict (ADR-0064). The rest is
fixed by the Fetch-standard adapter every Emitter renders, and this module holds
it for the Emitter to read: an accepted command is 201 when it creates and 200
otherwise, an answered query 200, a missing target 404, an unfilled region 501
(ADR-0033), and three refusals before any handler runs: a request that names no
Actor 401, a path that does not end as the route's 404, and a body that is no
JSON object of the Input record's primitives 400. An accepted command's body is
its outcome and, when it creates, the identity it drew; its events stay inside
the context, and an event schema reaches the wire declaration only for an
event published beyond it, through AsyncAPI (ADR-0066). Every other outcome's
body is the handler's outcome as plain data, so a rejection is declared by the
tag it carries, `rejection`, under its name in PascalCase; a refusal's body
names its error.

A message inbound adapter's AsyncAPI declaration joins with the first channel a
context's Wire mapping can hold; until a context publishes or consumes an
event, there is none to declare.
"""

from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from payload.programs.code_model import Primitive
from payload.programs.context_model import INVALID_INPUT, NOT_AUTHORISED
from payload.programs.generator.checks import DATE_PATTERN
from payload.programs.generator.wire import read_model_route, shared_statuses, wire_command
from payload.programs.names import camel, pascal

if TYPE_CHECKING:
    from collections.abc import Iterable

    from payload.programs.code_model import (
        CodeCommand,
        CodeModel,
        Constraints,
        ReadModel,
        TypedField,
        ValueType,
    )
    from payload.programs.generator.core import GenerationInput
    from payload.programs.generator.wire import WireCommand
    from payload.programs.wire_mapping import Statuses

type Schema = dict[str, Any]
# One outcome a status may give: the status, its description and the shape of its body.
type Response = tuple[int, str, Schema]

OPENAPI = "wire-declaration/openapi.yml"
WIRE_ERROR = "WireError"
ANSWERED, NOT_FOUND, NOT_IMPLEMENTED = 200, 404, 501
_TYPES = MappingProxyType(
    {
        Primitive.TEXT: "string",
        Primitive.INTEGER: "integer",
        Primitive.DECIMAL: "number",
        Primitive.BOOLEAN: "boolean",
        Primitive.DATE: "string",
    }
)


@dataclass(frozen=True)
class Refusal:
    """A request the adapter refuses before any handler runs: its status and the error it names."""

    status: int
    error: str


UNIDENTIFIED = Refusal(401, "the request names no Actor")
UNROUTED = Refusal(404, "the request's path is not the route's")
MALFORMED = Refusal(400, "the body is no JSON object of the Input record")


def accepted_status(command: CodeCommand) -> int:
    """The status an accepted command is answered at: 201 when it creates, else 200."""
    return 201 if command.creates else 200


def wire_declaration(generation: GenerationInput) -> dict[str, Schema]:
    """Return the wire declaration's documents, keyed by path; none when nothing is exposed."""
    if not generation.code_model.exposes:
        return {}
    return {OPENAPI: openapi_document(generation)}


def openapi_document(generation: GenerationInput) -> Schema:
    """Return the OpenAPI document of every exposed command and read model, routed by the mapping.

    The core refuses an unroutable mapping first (`wire.py`), so every exposed
    element has its route, and the mapping its statuses, here.
    """
    model = generation.code_model
    wire = generation.wire_mapping
    statuses = shared_statuses(wire)
    operations = []
    for element in model.exposed_commands():
        exposed = wire_command(model, wire, element)
        route = exposed.route
        operations.append((route.path, route.verb.lower(), _command_operation(exposed)))
    for read_model in model.exposed_read_models():
        path = read_model_route(wire, read_model.name).path
        operations.append((path, "get", _query_operation(read_model, statuses)))
    return {
        "openapi": "3.1.0",
        "info": {"title": model.context, "version": "1"},
        "paths": _paths(operations),
        "components": {"schemas": _schemas(model)},
    }


def _paths(operations: Iterable[tuple[str, str, Schema]]) -> Schema:
    """Every operation under its path and verb, both in sorted order."""
    paths: Schema = {}
    for path, verb, operation in sorted(operations, key=lambda o: (o[0], o[1])):
        paths.setdefault(path, {})[verb] = operation
    return paths


def _command_operation(exposed: WireCommand) -> Schema:
    """An exposed command's operation: its path parameters, its body and its responses."""
    command = exposed.command
    operation: Schema = {"operationId": camel(command.name), "summary": command.name}
    if exposed.parameters:
        operation["parameters"] = [_parameter(f) for f in exposed.parameters]
    if exposed.body:
        operation["requestBody"] = {"required": True, "content": _json(_record(exposed.body))}
    operation["responses"] = _responses(_command_responses(exposed))
    return operation


def _command_responses(exposed: WireCommand) -> list[Response]:
    """Every outcome of an exposed command and the adapter's refusals, in a fixed order."""
    root, command, statuses = exposed.root, exposed.command, exposed.statuses
    drawn = {root.identity.field: _ref(root.identity.type)} if command.creates else {}
    accepted = _outcome("accepted", **drawn)
    responses = [(accepted_status(command), "accepted", accepted), _refused(UNIDENTIFIED)]
    if exposed.parameters:
        responses.append(_refused(UNROUTED))
    if exposed.body:
        responses.append(_refused(MALFORMED))
    responses += [
        (exposed.route.rejections[name], f"rejected: {name}", _rejected(pascal(name)))
        for name in exposed.returnable
    ]
    if exposed.model.validated_fields(command):
        invalid = _rejected(f"{pascal(command.name)}Invalid")
        responses.append((statuses.invalid_input, "rejected: invalid input", invalid))
    responses.append((statuses.not_authorised, "rejected: not authorised", _not_authorised()))
    if not command.creates:
        missing = _outcome("not found", **{root.identity.field: {"type": "string"}})
        responses.append((NOT_FOUND, f"no {root.name} has the identity given", missing))
    responses.append((statuses.conflict, "a save that lost a race", _outcome("conflict")))
    unfilled = _outcome("not implemented", region={"type": "string"})
    responses.append((NOT_IMPLEMENTED, "a Fill file still at its scaffold", unfilled))
    return responses


def _query_operation(read_model: ReadModel, statuses: Statuses) -> Schema:
    """An exposed read model's operation: answered with its rows, to its readers alone."""
    rows = {"type": "array", "items": _ref(f"{pascal(read_model.name)}Row")}
    responses: list[Response] = [
        (ANSWERED, "answered", _outcome("answered", rows=rows)),
        _refused(UNIDENTIFIED),
        (statuses.not_authorised, "rejected: not authorised", _not_authorised()),
    ]
    return {
        "operationId": camel(read_model.name),
        "summary": read_model.name,
        "responses": _responses(responses),
    }


def _responses(responses: Iterable[Response]) -> Schema:
    """The responses by status, in status order; outcomes sharing a status are one of its shapes."""
    by_status: dict[int, list[tuple[str, Schema]]] = {}
    for status, description, schema in responses:
        by_status.setdefault(status, []).append((description, schema))
    declared: Schema = {}
    for status, outcomes in sorted(by_status.items()):
        shapes = [schema for _description, schema in outcomes]
        schema = shapes[0] if len(shapes) == 1 else {"oneOf": shapes}
        description = "; ".join(description for description, _schema in outcomes)
        declared[str(status)] = {"description": description, "content": _json(schema)}
    return declared


def _schemas(model: CodeModel) -> Schema:
    """Every shape the operations name, under its name: types, rejections, rows."""
    return {
        **_type_schemas(model),
        **_rejection_schemas(model),
        **{f"{pascal(r.name)}Row": _record(r.fields) for r in model.exposed_read_models()},
        WIRE_ERROR: _object({"error": {"type": "string"}}),
    }


def _type_schemas(model: CodeModel) -> Schema:
    """Each id type as a string, and each value type with its declared constraints."""
    schemas: Schema = {name: {"type": "string"} for name in model.id_types}
    return schemas | {v.name: _value_type(v) for v in model.value_types}


def _rejection_schemas(model: CodeModel) -> Schema:
    """Every rejection an exposed command may return: its own, its guard's and the Input gate's."""
    schemas: Schema = {}
    for root, command in model.exposed_commands():
        schemas |= {
            pascal(r.name): _tagged("rejection", r.name, r.fields) for r in command.rejections
        }
        if root.lifecycle is not None and not command.creates:
            guard = root.lifecycle.rejection
            schemas[pascal(guard)] = _tagged("rejection", guard, ())
        validated = model.validated_fields(command)
        if validated:
            schemas[f"{pascal(command.name)}Invalid"] = _invalid(validated)
    not_authorised = {"rejection": {"const": NOT_AUTHORISED}, "actor": {"type": "string"}}
    return schemas | {NOT_AUTHORISED: _object(not_authorised)}


def _value_type(value_type: ValueType) -> Schema:
    """A value type: a record of its attributes, an array of its items, or its constrained base.

    A list's declared item count bounds the array (ADR-0087).
    """
    if value_type.list_of is not None:
        return _array(value_type.list_of, value_type.constraints)
    if value_type.attributes:
        return _record(value_type.attributes)
    base = value_type.base or Primitive.TEXT
    schema: Schema = {"type": _TYPES[base]}
    if base is Primitive.DATE:
        # A calendar day, which `format: date` names; the pattern holds its form where a
        # validator only annotates a format.
        schema |= {"format": "date", "pattern": DATE_PATTERN}
    if value_type.constraints is not None:
        schema |= _constraints(value_type.constraints, base)
    return schema


def _array(item: str, constraints: Constraints | None) -> Schema:
    """A list's items, each its item type, bounded by the item count it declares."""
    schema: Schema = {"type": "array", "items": _ref(item)}
    if constraints is not None:
        counts = {"minItems": constraints.min_length, "maxItems": constraints.max_length}
        schema |= {keyword: count for keyword, count in counts.items() if count is not None}
    return schema


def _constraints(constraints: Constraints, base: Primitive) -> Schema:
    """The JSON Schema keywords of a value type's declared constraints, in a fixed order."""
    keywords = {
        "minLength": constraints.min_length,
        "maxLength": constraints.max_length,
        "pattern": constraints.pattern,
        "minimum": _number(constraints.minimum, base),
        "maximum": _number(constraints.maximum, base),
        "enum": list(constraints.one_of) if constraints.one_of is not None else None,
    }
    return {keyword: value for keyword, value in keywords.items() if value is not None}


def _number(text: str | None, base: Primitive) -> int | float | None:
    """A declared bound, written as text, as the number it bounds."""
    if text is None:
        return None
    return int(text) if base is Primitive.INTEGER else float(text)


def _invalid(validated: Iterable[TypedField]) -> Schema:
    """The Input gate's one validation rejection: a violation text for each failing field."""
    properties: Schema = {"rejection": {"const": INVALID_INPUT}}
    properties |= {f.field: {"type": "string"} for f in validated}
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["rejection"],
        "properties": properties,
    }


def _tagged(tag: str, name: str, fields: Iterable[TypedField]) -> Schema:
    """A rejection as plain data: its tag, its name in PascalCase, then its fields."""
    return _object({tag: {"const": pascal(name)}, **{f.field: _ref(f.type) for f in fields}})


def _record(fields: Iterable[TypedField]) -> Schema:
    """A record of typed fields, every one required."""
    return _object({f.field: _ref(f.type) for f in fields})


def _object(properties: Schema) -> Schema:
    """A closed object with every property required, in the order given."""
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(properties),
        "properties": properties,
    }


def _outcome(outcome: str, **fields: Schema) -> Schema:
    """A handler outcome as its body carries it: the outcome's name, then its fields."""
    return _object({"outcome": {"const": outcome}, **fields})


def _rejected(rejection: str) -> Schema:
    """The rejected outcome carrying the rejection named `rejection`."""
    return _outcome("rejected", rejection=_ref(rejection))


def _not_authorised() -> Schema:
    """The rejected outcome of an Actor the element does not allow."""
    return _rejected(NOT_AUTHORISED)


def _refused(refusal: Refusal) -> Response:
    """A refusal as a response: its status, its error, and the body naming the error."""
    return (refusal.status, refusal.error, _ref(WIRE_ERROR))


def _parameter(field: TypedField) -> Schema:
    """A path parameter, required, typed by its field's type."""
    return {"name": field.field, "in": "path", "required": True, "schema": _ref(field.type)}


def _json(schema: Schema) -> Schema:
    """A JSON body of `schema`."""
    return {"application/json": {"schema": schema}}


def _ref(name: str) -> Schema:
    """A reference to the component schema named `name`."""
    return {"$ref": f"#/components/schemas/{name}"}
