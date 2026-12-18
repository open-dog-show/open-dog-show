"""Validate a model document against one definition of a JSON Schema the harness ships.

The schema files sit in `payload/schemas/`; each model's definitions live under
`$defs`, so one file validates every document kind of that model. A schema may
mark what only the strict mode demands with `strictRequired`, `strictMinItems`
and `strictMaxItems`: the draft mode, which a model mid-storm must pass, reads
them as annotations, and the strict mode, at the storm's close, enforces them
as `required`, `minItems` and `maxItems` (ADR-0041). A `$ref` may name a
definition in a sibling file, such as `context-model.schema.json#/$defs/hotSpot`,
so one format is defined once whichever model holds it.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any, cast

from jsonschema import Draft202012Validator, ValidationError, validators
from jsonschema.exceptions import best_match
from referencing import Registry, Resource
from referencing.exceptions import NoSuchResource

from payload.programs.files import PAYLOAD, read_json

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from jsonschema.protocols import Validator

SCHEMAS = PAYLOAD / "schemas"
# Every shipped schema's `$id` is this base and its file name.
BASE_ID = "https://github.com/pslits/ddd-clean-architecture-harness/harness/payload/schemas/"


class ModelInvalidError(Exception):
    """A model document does not match its schema; the message names the document and the path.

    Every message starts with the document's name and `: `, as `findings` writes it.
    """

    @property
    def source(self) -> str:
        """The name of the document the message names, such as `room.yml`."""
        return str(self).split(": ", 1)[0]


class Mode(StrEnum):
    """How much of a model a check demands: mid-storm, or at the storm's close."""

    DRAFT = "draft"
    STRICT = "strict"


@dataclass(frozen=True)
class Definition:
    """One `$defs` entry of a schema file in `payload/schemas/`, read in one mode."""

    schema: str
    name: str
    mode: Mode = Mode.STRICT

    def load(self) -> dict[str, Any]:
        """Return the schema file with its root pointed at this definition."""
        loaded = cast("dict[str, Any]", read_json(SCHEMAS / self.schema))
        return {**loaded, "$ref": f"#/$defs/{self.name}"}


def _strict_required(
    _validator: Validator, required: list[str], instance: object, _schema: object
) -> Iterator[ValidationError]:
    if isinstance(instance, dict):
        for key in required:
            if key not in instance:
                yield ValidationError(f"{key!r} is a required property at the close")


def _strict_min_items(
    _validator: Validator, least: int, instance: object, _schema: object
) -> Iterator[ValidationError]:
    if isinstance(instance, list) and len(instance) < least:
        yield ValidationError(f"needs at least {least} item(s) at the close")


def _strict_max_items(
    _validator: Validator, most: int, instance: object, _schema: object
) -> Iterator[ValidationError]:
    if isinstance(instance, list) and len(instance) > most:
        yield ValidationError(f"holds {len(instance)}, at most {most} at the close")


# jsonschema's stubs leave `extend` unannotated; it returns a validator class.
_STRICT: type[Draft202012Validator] = validators.extend(  # type: ignore[no-untyped-call]
    Draft202012Validator,
    {
        "strictRequired": _strict_required,
        "strictMinItems": _strict_min_items,
        "strictMaxItems": _strict_max_items,
    },
)


def shipped_schema(uri: str) -> Resource[Any]:
    """Return the shipped schema a `$ref` names by its `$id`, read from its file each time.

    Raises:
        NoSuchResource: `uri` names no schema the Payload ships.
    """
    name = uri.removeprefix(BASE_ID)
    if name == uri or "/" in name or not (SCHEMAS / name).is_file():
        raise NoSuchResource(uri)
    return Resource.from_contents(read_json(SCHEMAS / name))


# referencing builds `__init__` with attrs, whose keyword arguments mypy cannot see.
_SIBLINGS: Registry[Any] = Registry(retrieve=shipped_schema)  # type: ignore[call-arg]


def findings(document: object, definition: Definition, source: str) -> tuple[str, ...]:
    """Return every place `document` misfits its definition, each naming `source` and the path.

    A misfit under a choice of shapes (`oneOf`) is reported at the shape it came
    closest to, so the message names the missing key rather than the choice.
    """
    validator_class = _STRICT if definition.mode is Mode.STRICT else Draft202012Validator
    errors = sorted(
        validator_class(definition.load(), registry=_SIBLINGS).iter_errors(document),
        key=lambda e: e.json_path,
    )
    return tuple(_message(error, source) for error in errors)


def _message(error: ValidationError, source: str) -> str:
    closest = best_match([error]) or error
    return f"{source}: {closest.json_path}: {closest.message}"


def inlined(node: object, definitions: Mapping[str, Any]) -> object:
    """Return `node` with each `$ref` into `$defs` replaced by its definition, its siblings kept.

    The definitions must not refer to themselves, which none of the shipped schemas does.
    """
    if isinstance(node, list):
        return [inlined(item, definitions) for item in node]
    if not isinstance(node, dict):
        return node
    found = {key: inlined(value, definitions) for key, value in node.items() if key != "$ref"}
    if "$ref" not in node:
        return found
    referenced = inlined(definitions[node["$ref"].removeprefix("#/$defs/")], definitions)
    return cast("dict[str, Any]", referenced) | found


def validate(document: object, definition: Definition, source: str) -> None:
    """Raise ModelInvalidError naming `source` and the first failing path unless `document` fits."""
    found = findings(document, definition, source)
    if found:
        raise ModelInvalidError(found[0])
