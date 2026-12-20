"""Every way a TypeScript file asserts a type, found in its syntax tree (HAR-GATE-FILLCAST).

A type assertion, `x as T` or `<T>x`, lets a Fill treat deep-readonly state as
mutable or a value as a type it is not, a branded value type built without its
constructor among them; a non-null assertion, `x!`, drops the `undefined`
strict null checks keep, as a definite-assignment assertion, `let x!: T` or a
field's `x!: T`, drops the check that it was assigned. A type guard, `v is T`
or `asserts v`, is an assertion by another route: its body decides what the
compiler believes. A const
assertion, `as const` or `<const>`, only narrows a literal and makes it
readonly, so it loosens no promise and is not one; nor is `satisfies`, which
checks a type without asserting it.
"""

from enum import StrEnum
from typing import TYPE_CHECKING

from payload.programs.typescript.syntax import brief, finding, parse, text, walk

if TYPE_CHECKING:
    from tree_sitter import Node

    from payload.programs.typescript.syntax import Finding

ASSERTIONS = frozenset({"as_expression", "type_assertion"})
GUARDS = frozenset({"type_predicate_annotation", "asserts_annotation"})
DEFINITE = frozenset({"variable_declarator", "public_field_definition"})


class Cast(StrEnum):
    """The kinds of type assertion a Fill file can hold."""

    TYPE_ASSERTION = "type assertion"
    NON_NULL = "non-null assertion"
    TYPE_GUARD = "type guard"


def find_casts(source: bytes) -> list[Finding[Cast]]:
    """Return every type assertion, non-null assertion and type guard in `source`, in order."""
    found: list[Finding[Cast]] = []
    for node in walk(parse(source)):
        if node.type in ASSERTIONS and not _const(node):
            found.append(finding(Cast.TYPE_ASSERTION, node, _asserted(node)))
        elif node.type == "non_null_expression":
            found.append(finding(Cast.NON_NULL, node, brief(node)))
        elif node.type in DEFINITE and any(child.type == "!" for child in node.children):
            found.append(finding(Cast.NON_NULL, node, f"{text(node.named_children[0])}!"))
        elif node.type in GUARDS:
            guard = node.named_children[0]
            found.append(finding(Cast.TYPE_GUARD, node, text(guard)))
    return found


def _const(assertion: Node) -> bool:
    """Whether an assertion is a const assertion: `as const`, or `<const>`."""
    if assertion.type == "as_expression":
        return any(child.type == "const" for child in assertion.children)
    return text(assertion.named_children[0]) == "<const>"


def _asserted(assertion: Node) -> str:
    """Return how an assertion names its type: `as T`, or `<T>`."""
    if assertion.type == "as_expression":
        return f"as {text(assertion.named_children[-1])}"
    return text(assertion.named_children[0])
