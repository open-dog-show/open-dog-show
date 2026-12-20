"""Module-level mutable state in a TypeScript file, found in its syntax tree (HAR-GATE-MODSTATE).

A module is evaluated once, so anything it binds outside every function
outlives each call and can remember earlier ones. A `let` or `var` there is
mutable state, exported or not, at the top, in a block or in a namespace; a
`static` class field not marked `readonly` is too, since the class is
module-level. A `const` fixes the name, not the value, so it is state when
its value can still change and TypeScript does not forbid it: an initialiser
that constructs with `new`, a `Map` or a class instance, an array or object
literal neither `as const` nor typed readonly (`readonly T[]`,
`Readonly<...>`, `ReadonlyArray`, `ReadonlyMap`, `ReadonlySet`,
`DeepReadonly<...>`), or a call. What a call returns is not followed, so a
call such as `Object.create(null)` fails closed unless the `const` is typed
readonly or as a primitive (`number`, `string`, `boolean`, `bigint`,
`symbol`). Any other `const`, a primitive literal or a function, is taken as
fixed. A binding inside a function, a method, an arrow or a static block is
a call's own, or the class's initialisation's, and is no module state.
"""

import re
from enum import StrEnum
from typing import TYPE_CHECKING

from payload.programs.typescript.scopes import FUNCTIONS
from payload.programs.typescript.syntax import brief, finding, parse, text, walk

if TYPE_CHECKING:
    from tree_sitter import Node

    from payload.programs.typescript.syntax import Finding

# What runs per call or once per class, not once per module.
CALL_SCOPES = frozenset({*FUNCTIONS, "class_static_block"})
MUTABLE_KEYWORDS = frozenset({"let", "var"})
# A literal is built mutable, `new` constructs, and a call is not followed, so it fails closed.
MUTABLE_VALUES = frozenset({"array", "object", "new_expression", "call_expression"})
# What only re-types or brackets a value; `as const` among them fixes it.
WRAPPERS = frozenset(
    {"as_expression", "satisfies_expression", "parenthesized_expression", "non_null_expression"}
)
# A type annotation TypeScript keeps from being changed through the binding.
READONLY_TYPE = re.compile(
    r"^:\s*(readonly\s|(Readonly|ReadonlyArray|ReadonlyMap|ReadonlySet|DeepReadonly)\s*<)"
)
# A primitive's value cannot change, whatever built it.
PRIMITIVE_TYPE = re.compile(r"^:\s*(string|number|boolean|bigint|symbol|unique\s+symbol)\s*$")


class ModuleState(StrEnum):
    """The kinds of module-level mutable state a file can hold."""

    BINDING = "module-level binding"
    STATIC_FIELD = "mutable static field"
    MUTABLE_CONST = "module-level const holding a mutable value"


def find_module_state(source: bytes) -> list[Finding[ModuleState]]:
    """Return each module-level `let`, `var`, mutable static field and mutable `const`, in order."""
    found: list[Finding[ModuleState]] = []
    for node in walk(parse(source)):
        kind = _state_kind(node)
        if kind is not None and not _in_call_scope(node):
            found.append(finding(kind, node, _detail(kind, node)))
    return found


def _state_kind(node: Node) -> ModuleState | None:
    """Return the kind of state a node binds, if it binds any wherever it stands."""
    if node.type == "variable_declaration" or _declared_by(node, MUTABLE_KEYWORDS):
        return ModuleState.BINDING
    if _mutable_static(node):
        return ModuleState.STATIC_FIELD
    if node.type == "variable_declarator" and _declared_by(node.parent, {"const"}):
        return ModuleState.MUTABLE_CONST if _holds_mutable(node) else None
    return None


def _detail(kind: ModuleState, node: Node) -> str:
    if kind is ModuleState.STATIC_FIELD:
        return f"static {text(node.child_by_field_name('name'))}"
    return brief(node)


def _declared_by(node: Node | None, keywords: set[str] | frozenset[str]) -> bool:
    """Whether a node is a lexical declaration made by one of `keywords`."""
    return (
        node is not None
        and node.type == "lexical_declaration"
        and node.children[0].type in keywords
    )


def _mutable_static(node: Node) -> bool:
    """Whether a node is a class field marked `static` and not `readonly`."""
    keywords = {child.type for child in node.children}
    return (
        node.type == "public_field_definition"
        and "static" in keywords
        and ("readonly" not in keywords)
    )


def _holds_mutable(declarator: Node) -> bool:
    """Whether a `const` declarator's value can change and its type does not forbid it."""
    annotation = text(declarator.child_by_field_name("type"))
    if READONLY_TYPE.match(annotation) or PRIMITIVE_TYPE.match(annotation):
        return False
    value = declarator.child_by_field_name("value")
    while value is not None and value.type in WRAPPERS:
        if any(child.type == "const" for child in value.children):
            return False
        value = value.named_children[0]
    return value is not None and value.type in MUTABLE_VALUES


def _in_call_scope(node: Node) -> bool:
    """Whether a function, method, arrow or static block encloses the node."""
    scope = node.parent
    while scope is not None:
        if scope.type in CALL_SCOPES:
            return True
        scope = scope.parent
    return False
