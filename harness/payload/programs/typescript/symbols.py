"""The symbol enclosing a line of a TypeScript file, from its syntax tree (ADR-0032).

A review Finding's Failure identity names its file and the symbol that
encloses its line, so the identity survives the edit that fixes it: lines
move, the symbol stays. The symbol is every named declaration on the way
down to the line, outermost first, joined by dots: a class and its method,
`Room.changeCapacity`; a function by its own name. A `const` names one only
when it binds a function or a class, so a local value, which a fix may
rename, is never part of it. A line outside every declaration, an import or
a statement at the top, has none.
"""

from typing import TYPE_CHECKING

from payload.programs.typescript.syntax import parse, text

if TYPE_CHECKING:
    from tree_sitter import Node

NAMED = frozenset(
    {
        "abstract_class_declaration",
        "class_declaration",
        "enum_declaration",
        "function_declaration",
        "generator_function_declaration",
        "interface_declaration",
        "method_definition",
        "public_field_definition",
        "type_alias_declaration",
    }
)
# A `const` names a symbol only when it binds a function or a class, never a local value.
BINDINGS = frozenset({"arrow_function", "class", "function_expression", "generator_function"})


def enclosing_symbol(source: bytes, line: int) -> str:
    """Return the dotted names of the declarations enclosing `line`, numbered from 1; "" if none."""
    names: list[str] = []
    node: Node | None = parse(source)
    while node is not None:
        name = _name(node)
        if name:
            names.append(name)
        node = next((child for child in node.named_children if _spans(child, line)), None)
    return ".".join(names)


def _name(node: Node) -> str:
    """Return the name a declaration gives, "" for a node that names no symbol."""
    if node.type == "variable_declarator":
        value = node.child_by_field_name("value")
        named = value is not None and value.type in BINDINGS
        return text(node.child_by_field_name("name")) if named else ""
    return text(node.child_by_field_name("name")) if node.type in NAMED else ""


def _spans(node: Node, line: int) -> bool:
    return node.start_point.row + 1 <= line <= node.end_point.row + 1
