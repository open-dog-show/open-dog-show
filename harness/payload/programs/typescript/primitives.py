"""A field's primitive in TypeScript: the raw type the Input record carries, and its literals.

An id type is a string. A single-primitive value type is its base's TypeScript
primitive: text a string, an integer or a decimal a number, a boolean a
boolean, a date a string, its ISO text. Any text is spelled as a date's
literal, since its constructor is what refuses one not written as a date or
naming a date the calendar lacks. A value type with attributes is a readonly
record of its attributes' raw types, the Input record's nested record
(ADR-0024). A list value type is a readonly array of its item type's raw
type (ADR-0087). A Scenario writes every value as text (ADR-0026), a value
with attributes as its attributes' values by name and a list as its items in
order, so a value is spelled as the literal of its field's type; one
that does not read as that type cannot be written in the Input record at all,
and is refused.
"""

import json
import re
from collections.abc import Mapping
from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.code_model import Primitive
from payload.programs.context_model import is_list

if TYPE_CHECKING:
    from collections.abc import Iterable

    from payload.programs.code_model import CodeModel, ValueType
    from payload.programs.context_model import Datum

RAW_TYPES: Mapping[Primitive, str] = MappingProxyType(
    {
        Primitive.TEXT: "string",
        Primitive.INTEGER: "number",
        Primitive.DECIMAL: "number",
        Primitive.BOOLEAN: "boolean",
        Primitive.DATE: "string",
    }
)
NUMBER = re.compile(r"^-?\d+(\.\d+)?$")
BOOLEANS = frozenset({"true", "false"})


class LiteralError(Exception):
    """A Scenario's value that does not read as its field's type; names the value and the type."""


def base_of(model: CodeModel, type_name: str) -> Primitive:
    """Return the primitive a single-valued field of `type_name` holds: an id type's is text.

    The Generator core resolves every type a field names before anything
    renders, so a name that is no value type here is an id type. A value type
    with attributes holds no one primitive; its callers read its attributes.
    """
    value_type = model.value_type(type_name)
    if value_type is None or value_type.base is None:
        return Primitive.TEXT
    return value_type.base


def raw_type(model: CodeModel, type_name: str) -> str:
    """Return the TypeScript type the Input record carries a field of `type_name` as."""
    value_type = model.value_type(type_name)
    if value_type is not None and value_type.list_of is not None:
        return f"readonly {raw_type(model, value_type.list_of)}[]"
    if value_type is not None and value_type.attributes:
        attributes = value_type.attributes
        members = "; ".join(f"readonly {a.field}: {raw_type(model, a.type)}" for a in attributes)
        return f"{{ {members} }}"
    return RAW_TYPES[base_of(model, type_name)]


def number(text: str) -> str:
    """Return `text` as a TypeScript number literal.

    Raises:
        LiteralError: `text` is no decimal number.
    """
    if not NUMBER.match(text):
        msg = f"{text!r} is not a number"
        raise LiteralError(msg)
    return text


def literal(model: CodeModel, type_name: str, value: Datum) -> str:
    """Return the TypeScript literal of a Scenario's value for a field of `type_name`.

    Raises:
        LiteralError: the value does not read as the field's primitive, does
            not give exactly the attributes of the field's value type, or is a
            list where the field's type is none, or the other way round.
    """
    value_type = model.value_type(type_name)
    if value_type is not None and value_type.list_of is not None:
        return _array(model, (type_name, value_type.list_of), value)
    if is_list(value):
        msg = f"{list(value)!r} is a list, which a field of {type_name} is not"
        raise LiteralError(msg)
    if value_type is not None and value_type.attributes:
        return _record(model, value_type, value)
    if not isinstance(value, str):
        msg = f"{dict(value)!r} gives attributes, which a field of {type_name} has none of"
        raise LiteralError(msg)
    return _primitive(model, type_name, value)


def _array(model: CodeModel, types: tuple[str, str], value: Datum) -> str:
    """Return a list as an array literal of its items' literals, in the order given.

    `types` is the list value type's name and its item type's.
    """
    list_type, item = types
    if not is_list(value):
        msg = f"{value!r} is no list, which a field of {list_type} holds"
        raise LiteralError(msg)
    return f"[{', '.join(literal(model, item, datum) for datum in value)}]"


def _record(model: CodeModel, value_type: ValueType, value: Datum) -> str:
    """Return a value with attributes as an object literal, its attributes in declared order."""
    if not isinstance(value, Mapping):
        msg = f"{value!r} gives no attributes, which a field of {value_type.name} holds"
        raise LiteralError(msg)
    attributes = value_type.attributes
    names = [attribute.field for attribute in attributes]
    if sorted(names) != sorted(value):
        msg = (
            f"{value_type.name} has the attributes {', '.join(names)};"
            f" the value gives {', '.join(sorted(value))}"
        )
        raise LiteralError(msg)
    return ts_object((a.field, literal(model, a.type, value[a.field])) for a in attributes)


def _primitive(model: CodeModel, type_name: str, text: str) -> str:
    base = base_of(model, type_name)
    if base in {Primitive.TEXT, Primitive.DATE}:
        return json.dumps(text)
    if base is Primitive.BOOLEAN:
        if text not in BOOLEANS:
            msg = f"{text!r} is not a boolean, which a field of {type_name} holds"
            raise LiteralError(msg)
        return text
    try:
        return number(text)
    except LiteralError as error:
        msg = f"{error}, which a field of {type_name} holds"
        raise LiteralError(msg) from error


def ts_object(entries: Iterable[tuple[str, str]]) -> str:
    """Return a TypeScript object literal of already-spelled values, keyed by field name."""
    members = ", ".join(f"{key}: {value}" for key, value in entries)
    return f"{{ {members} }}" if members else "{}"
