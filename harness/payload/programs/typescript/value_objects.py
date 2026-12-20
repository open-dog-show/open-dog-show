"""What a Legacy value-object file breaks (DDD-VO-01, DDD-VO-02), found in its syntax tree.

A value object is immutable and compared by value. So in a value-object file
every field is `readonly`: a class's field, a constructor's parameter
property, and an object type's or an interface's property; and every class
declares an `equals` method, since a class instance compares by reference. A
branded primitive or a record type compares by value already, so only a
class owes the method.
"""

from enum import StrEnum
from typing import TYPE_CHECKING

from payload.programs.typescript.syntax import finding, parse, text, walk

if TYPE_CHECKING:
    from tree_sitter import Node

    from payload.programs.typescript.syntax import Finding

CLASSES = frozenset({"class_declaration", "abstract_class_declaration"})
FIELDS = frozenset({"public_field_definition", "property_signature"})
EQUALITY = "equals"


class ValueObjectBreak(StrEnum):
    """What a value-object file breaks: a field left mutable, or a class with no equality."""

    MUTABLE_FIELD = "a field not marked readonly"
    NO_EQUALITY = "a class with no `equals` method"


def find_value_object_breaks(source: bytes) -> list[Finding[ValueObjectBreak]]:
    """Return every mutable field and every class without `equals` in a value-object file."""
    found = []
    for node in walk(parse(source)):
        if _mutable(node):
            found.append(finding(ValueObjectBreak.MUTABLE_FIELD, node, _name(node)))
        elif node.type in CLASSES and not _has_equality(node):
            name = text(node.child_by_field_name("name"))
            found.append(finding(ValueObjectBreak.NO_EQUALITY, node, name))
    return found


def _mutable(node: Node) -> bool:
    """Whether a node is a field, or a constructor's parameter property, not marked readonly."""
    if node.type in FIELDS:
        return not _readonly(node)
    if node.type in {"required_parameter", "optional_parameter"}:
        modifiers = {child.type for child in node.children}
        return "accessibility_modifier" in modifiers and not _readonly(node)
    return False


def _readonly(node: Node) -> bool:
    return any(child.type == "readonly" for child in node.children)


def _has_equality(declaration: Node) -> bool:
    body = declaration.child_by_field_name("body")
    methods = (m for m in (body.named_children if body else ()) if m.type == "method_definition")
    return any(text(method.child_by_field_name("name")) == EQUALITY for method in methods)


def _name(node: Node) -> str:
    named = node.child_by_field_name("name") or node.child_by_field_name("pattern")
    return text(named) or text(node)
