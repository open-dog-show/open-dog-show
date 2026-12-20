"""The Wire mapping (ADR-0024, ADR-0033) as typed values: the HTTP inbound adapter's routes.

One hand-written file per inbound adapter, `wire-mapping/http.yml` at the
context's home, outside both models: it adds the verb, the path and a status
per rejection to what the Code model exposes, and the generator emits the
Fetch-standard handlers and the OpenAPI declaration from the two. The
Translation PR writes it and the read-only Gate keeps every implement diff off
it. A context without the file has the empty mapping, which is all a context
exposing nothing needs; one that exposes an element without a route is the
generator's to refuse (`generator/wire.py`).
"""

import re
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, cast

from payload.programs.files import read_yaml
from payload.programs.schemas import Definition, validate

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

DIRECTORY = "wire-mapping"
HTTP_FILE = "http.yml"
HTTP_MAPPING = f"{DIRECTORY}/{HTTP_FILE}"
SCHEMA = Definition("wire-mapping.schema.json", "http")
_PARAMETER = re.compile(r"\{([^}]+)\}")


@dataclass(frozen=True)
class Statuses:
    """The status of each outcome every exposed element shares."""

    invalid_input: int
    not_authorised: int
    conflict: int


@dataclass(frozen=True)
class CommandRoute:
    """An exposed command's route, and the status of each rejection it may return, by name."""

    element: str
    verb: str
    path: str
    rejections: Mapping[str, int]

    @property
    def parameters(self) -> tuple[str, ...]:
        """The parameter names of the path template, in the order they appear."""
        return path_parameters(self.path)


@dataclass(frozen=True)
class ReadModelRoute:
    """An exposed read model's route, always a GET."""

    element: str
    path: str

    @property
    def parameters(self) -> tuple[str, ...]:
        """The fields the path template carries, in the order they appear."""
        return path_parameters(self.path)


@dataclass(frozen=True)
class WireMapping:
    """The HTTP inbound adapter's routes, in name order, and the statuses they share.

    The empty mapping, a context's with no file, has no statuses.
    """

    statuses: Statuses | None = None
    commands: tuple[CommandRoute, ...] = ()
    read_models: tuple[ReadModelRoute, ...] = ()

    def command(self, name: str) -> CommandRoute | None:
        """Return the route of the command named `name`, or None when the mapping has none."""
        return next((route for route in self.commands if route.element == name), None)

    def read_model(self, name: str) -> ReadModelRoute | None:
        """Return the route of the read model named `name`, or None when the mapping has none."""
        return next((route for route in self.read_models if route.element == name), None)


def path_parameters(path: str) -> tuple[str, ...]:
    """Return the parameter names of a path template, in the order they appear."""
    return tuple(_PARAMETER.findall(path))


def parse_wire_mapping(document: object) -> WireMapping:
    """Validate a parsed `http.yml` against the schema and return the typed mapping.

    Raises:
        ModelInvalidError: the document misfits the schema; names `http.yml`.
    """
    validate(document, SCHEMA, HTTP_FILE)
    mapping = cast("dict[str, Any]", document)
    statuses = mapping["statuses"]
    return WireMapping(
        statuses=Statuses(
            statuses["invalid input"], statuses["not authorised"], statuses["conflict"]
        ),
        commands=tuple(
            CommandRoute(
                name,
                route["verb"],
                route["path"],
                MappingProxyType(dict(sorted(route.get("rejections", {}).items()))),
            )
            for name, route in sorted(mapping["commands"].items())
        ),
        read_models=tuple(
            ReadModelRoute(name, route["path"])
            for name, route in sorted(mapping["read_models"].items())
        ),
    )


def load_wire_mapping(home: Path) -> WireMapping:
    """Read and parse the Wire mapping at the context's home; the empty one when it has none."""
    path = home / HTTP_MAPPING
    if not path.exists():
        return WireMapping()
    return parse_wire_mapping(read_yaml(path))
