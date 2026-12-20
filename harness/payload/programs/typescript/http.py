"""The views of the HTTP inbound adapter: a Fetch-standard controller per exposed element.

Each controller exports one `(request: Request) => Promise<Response>` function
and the route the Wire mapping gives it, and imports no framework (ADR-0048):
the hand-written composition root mounts it. It asks the hand-written
`identify` for the request's Actor, since a credential's mapping to an Actor
stays outside both models (ADR-0042); reads its path parameters from
`request.url` against the route's template, tolerating a mount prefix; builds
the Input record from them and the JSON body, checking only that each field is
the primitive the record carries, since the handler's Input gate validates the
rest; and answers with the handler's outcome as the body, at the status the
Wire mapping gives each rejection and the conflict, except that an accepted
command answers with its outcome and the identity it created, never its
events, which stay inside the context (ADR-0066). The statuses and refusals
the mapping does not give are read from the wire declaration's module
(`generator/openapi.py`), and the command on the wire from the core's
(`generator/wire.py`), so the controller and the declaration share one source.
"""

import json
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.context_model import INVALID_INPUT, NOT_AUTHORISED
from payload.programs.generator.openapi import (
    ANSWERED,
    MALFORMED,
    NOT_FOUND,
    NOT_IMPLEMENTED,
    UNIDENTIFIED,
    UNROUTED,
    accepted_status,
)
from payload.programs.generator.plan import FileKind
from payload.programs.generator.wire import read_model_route, shared_statuses, wire_command
from payload.programs.names import pascal
from payload.programs.typescript.primitives import RAW_TYPES, base_of

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.code_model import CodeModel, TypedField
    from payload.programs.generator.wire import WireCommand
    from payload.programs.typescript.rendering import Rendering, View

# The refusals a controller answers before its handler runs, by the name its template uses.
REFUSALS = MappingProxyType(
    {"unidentified": UNIDENTIFIED, "unrouted": UNROUTED, "malformed": MALFORMED}
)
# The wire helpers every controller imports; a type among them is imported as one.
SHARED_HELPERS = ("Identify", "Route", "refuse", "respond")
HELPER_TYPES = frozenset({"Identify", "Route"})


@dataclass(frozen=True)
class _Place:
    """Where a field is read from: the record holding it, and the stem naming its variable."""

    holder: str
    stem: str


@dataclass(frozen=True)
class _Read:
    """How the controller reads one Input-record field: its statements and the value they leave."""

    statements: tuple[str, ...]
    value: str
    record: bool


def http_wire(_element: str, rendering: Rendering) -> View:
    """The helpers every controller shares: identify, the route, the response, the reads."""
    return {"imports": {"actor_input": rendering.imports(FileKind.ACTOR_INPUT)}}


def command_controller(element: str, rendering: Rendering) -> View:
    """An exposed command's controller: its route, its Input record and its outcome's status."""
    exposed = wire_command(rendering.model, rendering.wire_mapping, rendering.command(element))
    command = exposed.command
    reads = {
        f.field: _read(rendering.model, f, _Place(_source(exposed, f), f.field))
        for f in command.input_fields
    }
    helpers = list(SHARED_HELPERS)
    if exposed.parameters:
        helpers.append("pathParameters")
    if exposed.body:
        helpers.append("readBody")
    if any(read.record for read in reads.values()):
        helpers.append("isRecord")
    return {
        "command": command,
        "route": exposed.route,
        "reads": reads,
        "parameters": bool(exposed.parameters),
        "body": bool(exposed.body),
        "refusals": REFUSALS,
        "accepted": accepted_status(command),
        "identity": exposed.root.identity.field if command.creates else None,
        "not_found": None if command.creates else NOT_FOUND,
        "not_implemented": NOT_IMPLEMENTED,
        "conflict": exposed.statuses.conflict,
        "rejected": _rejected(exposed),
        "imports": _imports(rendering, (FileKind.COMMAND_HANDLER, command.name), helpers),
    }


def read_model_controller(element: str, rendering: Rendering) -> View:
    """An exposed read model's controller: its route, answered to its readers alone."""
    read_model = rendering.read_model(element)
    return {
        "read_model": read_model,
        "route": read_model_route(rendering.wire_mapping, read_model.name),
        "refusals": REFUSALS,
        "answered": ANSWERED,
        "not_authorised": shared_statuses(rendering.wire_mapping).not_authorised,
        "imports": _imports(rendering, (FileKind.READ_MODEL, read_model.name), SHARED_HELPERS),
    }


def _imports(rendering: Rendering, use_case: tuple[FileKind, str], helpers: Sequence[str]) -> View:
    """The controller's imports: the Actor's input, its use case, and the wire helpers it uses."""
    return {
        "actor_input": rendering.imports(FileKind.ACTOR_INPUT),
        "use_case": rendering.imports(*use_case),
        "wire": rendering.imports(FileKind.HTTP_WIRE),
        "wire_names": [f"type {n}" if n in HELPER_TYPES else n for n in sorted(helpers)],
    }


def _source(exposed: WireCommand, field: TypedField) -> str:
    """Where the request carries an Input-record field: the path or the body."""
    return "parameters" if field in exposed.parameters else "body"


def _read(model: CodeModel, field: TypedField, place: _Place) -> _Read:
    """Read `field` from its place's record into a variable named by the place's stem.

    A primitive is checked by its `typeof`; a value with attributes is a record
    whose every attribute is read the same way, so a nested record is checked
    whole before the Input gate sees it.
    """
    variable = f"{place.stem}Raw"
    read = f"const {variable} = {place.holder}[{json.dumps(field.field)}];"
    value_type = model.value_type(field.type)
    if value_type is None or not value_type.attributes:
        kind = json.dumps(RAW_TYPES[base_of(model, field.type)])
        check = f"if (typeof {variable} !== {kind}) {{ return undefined; }}"
        return _Read((read, check), variable, record=False)
    statements = [read, f"if (!isRecord({variable})) {{ return undefined; }}"]
    members = []
    for attribute in value_type.attributes:
        inner = _read(model, attribute, _Place(variable, f"{place.stem}{pascal(attribute.field)}"))
        statements += inner.statements
        members.append(f"{attribute.field}: {inner.value}")
    return _Read(tuple(statements), f"{{ {', '.join(members)} }}", record=True)


def _rejected(exposed: WireCommand) -> list[dict[str, object]]:
    """Each rejection the command's handler may return, by the tag it carries, with its status."""
    statuses = exposed.statuses
    rejected: list[dict[str, object]] = [
        {"tag": pascal(name), "status": exposed.route.rejections[name]}
        for name in exposed.returnable
    ]
    if exposed.model.validated_fields(exposed.command):
        rejected.append({"tag": INVALID_INPUT, "status": statuses.invalid_input})
    rejected.append({"tag": NOT_AUTHORISED, "status": statuses.not_authorised})
    return rejected
