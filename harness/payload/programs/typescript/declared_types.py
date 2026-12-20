"""The types a TypeScript file declares at its top level (HAR-SIG-CONFORM): each name and lines.

A type alias, an interface, a class or an enum, exported or not, is a type
the file declares; a type inside a function is the function's own, never the
module's design, and is not read.
"""

from dataclasses import dataclass

from payload.programs.gates.hunk import Span
from payload.programs.typescript.syntax import parse, text

TYPE_DECLARATIONS = frozenset(
    {
        "abstract_class_declaration",
        "class_declaration",
        "enum_declaration",
        "interface_declaration",
        "type_alias_declaration",
    }
)
EXPORT = "export_statement"


@dataclass(frozen=True)
class DeclaredType:
    """One type a file declares: its name, and the lines its statement spans."""

    name: str
    span: Span


def declared_types(source: bytes) -> tuple[DeclaredType, ...]:
    """Return every type `source` declares at its top level, in source order."""
    found = []
    for statement in parse(source).named_children:
        declaration = (
            statement.child_by_field_name("declaration") if statement.type == EXPORT else statement
        )
        if declaration is not None and declaration.type in TYPE_DECLARATIONS:
            span = Span(statement.start_point[0] + 1, statement.end_point[0] + 1)
            found.append(DeclaredType(text(declaration.child_by_field_name("name")), span))
    return tuple(found)
