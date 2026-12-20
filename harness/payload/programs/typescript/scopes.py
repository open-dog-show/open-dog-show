"""Whether a name a TypeScript file reads is one it binds itself, found in its syntax tree.

A reference is bound when a scope enclosing it declares the name: a block or
the file by a `const`, `let`, `var`, function, class, abstract class, enum,
namespace, module or import declared directly in it, `declare`d or not; a
function by its parameters, and a function expression by its own name; a
`for` loop by its initializer or its loop variable; a catch clause by its
parameter. A `var` is read as scoped to its block, not hoisted to its
function, and a `case` clause's declaration as unbound, so both read as
unbound outside their block and fail closed. A name no enclosing scope
declares is a global.
"""

from typing import TYPE_CHECKING

from payload.programs.typescript.syntax import text

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from tree_sitter import Node

BLOCKS = frozenset({"program", "statement_block"})
FUNCTIONS = frozenset(
    {
        "arrow_function",
        "function_declaration",
        "function_expression",
        "generator_function",
        "generator_function_declaration",
        "method_definition",
    }
)
DECLARATIONS = frozenset({"lexical_declaration", "variable_declaration"})
NAMED_DECLARATIONS = frozenset(
    {
        "abstract_class_declaration",
        "class_declaration",
        "enum_declaration",
        "function_declaration",
        "function_signature",
        "generator_function_declaration",
        "internal_module",
        "module",
    }
)
# Statements that wrap the declaration they hold: `export`, `declare`, and a namespace, which
# the grammar reads as an expression statement.
WRAPPERS = frozenset({"ambient_declaration", "export_statement", "expression_statement"})
NAMES = frozenset({"identifier", "shorthand_property_identifier_pattern"})


def is_bound(reference: Node) -> bool:
    """Whether a scope enclosing `reference` declares the name it reads."""
    name = text(reference)
    scope = reference.parent
    while scope is not None:
        if name in scope_names(scope):
            return True
        scope = scope.parent
    return False


def scope_names(scope: Node) -> frozenset[str]:
    """Return the names `scope` declares for the code inside it; none for a node no scope."""
    if scope.type in BLOCKS:
        return frozenset(name for child in scope.named_children for name in _declared(child))
    if scope.type in FUNCTIONS:
        return frozenset(_parameters(scope))
    fields = {"for_statement": "initializer", "for_in_statement": "left"}
    bound = scope.child_by_field_name(fields.get(scope.type, "parameter"))
    if bound is None or scope.type not in {*fields, "catch_clause"}:
        return frozenset()
    return frozenset(_declared(bound) if bound.type in DECLARATIONS else pattern_names(bound))


def pattern_names(pattern: Node) -> Iterator[str]:
    """Yield every name a binding pattern binds, defaults and keys left aside."""
    if pattern.type in NAMES:
        yield text(pattern)
        return
    parts: Sequence[Node | None]
    match pattern.type:
        case "array_pattern" | "object_pattern" | "rest_pattern":
            parts = pattern.named_children
        case "pair_pattern":
            parts = [pattern.child_by_field_name("value")]
        case "assignment_pattern" | "object_assignment_pattern":
            parts = [pattern.child_by_field_name("left")]
        case _:
            parts = []
    for part in parts:
        if part is not None:
            yield from pattern_names(part)


def _declared(statement: Node) -> Iterator[str]:
    """Yield the names a statement directly in a block declares there."""
    if statement.type in WRAPPERS:
        held = statement.child_by_field_name("declaration")
        if held is None and statement.named_children:
            held = statement.named_children[0]
        if held is not None:
            yield from _declared(held)
    elif statement.type in DECLARATIONS:
        for declarator in statement.named_children:
            name = declarator.child_by_field_name("name")
            if name is not None:
                yield from pattern_names(name)
    elif statement.type in NAMED_DECLARATIONS:
        # A dotted namespace, `namespace A.B {}`, binds its first name in the block.
        yield text(statement.child_by_field_name("name")).split(".")[0]
    elif statement.type == "import_statement":
        yield from _imported(statement)


def _imported(statement: Node) -> Iterator[str]:
    """Yield the names an import binds: its default, its namespace and each specifier's."""
    clauses = (clause for clause in statement.named_children if clause.type == "import_clause")
    for part in (part for clause in clauses for part in clause.named_children):
        if part.type == "identifier":
            yield text(part)
        elif part.type == "namespace_import":
            yield text(part.named_children[0])
        elif part.type == "named_imports":
            yield from (_specified(specifier) for specifier in part.named_children)


def _specified(specifier: Node) -> str:
    """Return the name an import specifier binds: its alias, or else the name it imports."""
    return text(specifier.child_by_field_name("alias") or specifier.child_by_field_name("name"))


def _parameters(function: Node) -> Iterator[str]:
    """Yield the names a function binds: each parameter's, and a function expression's own."""
    single = function.child_by_field_name("parameter")
    if single is not None:
        yield text(single)
    parameters = function.child_by_field_name("parameters")
    for parameter in parameters.named_children if parameters is not None else []:
        pattern = parameter.child_by_field_name("pattern")
        if pattern is not None:
            yield from pattern_names(pattern)
    if function.type in {"function_expression", "generator_function"}:
        name = function.child_by_field_name("name")
        if name is not None:
            yield text(name)
