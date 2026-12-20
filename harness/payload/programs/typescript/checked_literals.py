"""Every literal a TypeScript file checks a value against, from its syntax tree (HAR-SIG-LITERAL).

Special-casing checks for the exact case it faces and answers it apart, so a
literal counts here only where a value is checked against it: an operand of
`===`, `!==`, `==` or `!=`, a `switch` case, and an argument or the receiver
of an `.includes(...)` call. A literal used to compute, such as the `1` of
`count + 1`, checks nothing and is not one. A literal is a string, a template
with no substitution, or a number, negated or not; each is found by the value
it spells, a number as written. A check may name its literal instead: a name
a `const` of the same file binds to a literal or an array of literals, `as
const` or not, stands for those literals, one hop and by name; a value built
by computation or imported from another file is not followed.
"""

from typing import TYPE_CHECKING

from payload.programs.typescript.syntax import finding, parse, text, walk

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from tree_sitter import Node

    from payload.programs.typescript.syntax import Finding

EQUALITY = frozenset({"===", "!==", "==", "!="})
STRINGS = frozenset({"string", "template_string"})
WRAPPERS = frozenset({"as_expression", "satisfies_expression", "parenthesized_expression"})
CHECKED = "checked"
"""The one kind of finding: a literal a value is checked against."""

type Constants = Mapping[str, tuple[str, ...]]
"""Each name a `const` of the file binds to literals, with the values they spell."""


def find_checked_literals(source: bytes) -> list[Finding[str]]:
    """Return every literal `source` checks a value against, in order, by the value it spells.

    Each finding spans the check it sits in: the comparison, the case, or the call.
    """
    root = parse(source)
    constants = literal_constants(root)
    return [
        finding(CHECKED, check, value)
        for node in walk(root)
        for check, value in _checked(node, constants)
    ]


def literal_constants(root: Node) -> dict[str, tuple[str, ...]]:
    """Return each name a `const` under `root` binds to a literal or an array of literals.

    A name bound twice keeps its first binding's literals.
    """
    found: dict[str, tuple[str, ...]] = {}
    for node in walk(root):
        if node.type == "variable_declarator" and _constant(node):
            name, values = text(node.child_by_field_name("name")), _spelled(node)
            if values and name not in found:
                found[name] = values
    return found


def _constant(declarator: Node) -> bool:
    """Whether a declarator sits in a `const` declaration."""
    declaration = declarator.parent
    return declaration is not None and any(child.type == "const" for child in declaration.children)


def _spelled(declarator: Node) -> tuple[str, ...]:
    """Return the literals a declarator binds: one literal, or an array's; none otherwise."""
    value = _unwrapped(declarator.child_by_field_name("value"))
    if value is not None and value.type == "array":
        return tuple(found for found in map(_value, value.named_children) if found is not None)
    single = _value(value)
    return () if single is None else (single,)


def _unwrapped(node: Node | None) -> Node | None:
    """Return the expression an `as`, a `satisfies` or parentheses wrap; the node otherwise."""
    while node is not None and node.type in WRAPPERS:
        node = node.named_children[0] if node.named_children else None
    return node


def _checked(node: Node, constants: Constants) -> Iterator[tuple[Node, str]]:
    """Yield each literal `node` checks a value against, with the node that checks it."""
    if node.type == "binary_expression" and _operator(node) in EQUALITY:
        operands = (node.child_by_field_name("left"), node.child_by_field_name("right"))
        yield from ((node, value) for operand in operands for value in _named(operand, constants))
    elif node.type == "switch_case":
        yield from ((node, value) for value in _named(node.child_by_field_name("value"), constants))
    elif node.type == "call_expression" and _includes(node):
        yield from ((node, value) for value in _included(node, constants))


def _named(node: Node | None, constants: Constants) -> tuple[str, ...]:
    """Return the literals a checked node spells: itself, or the constant it names; none else."""
    node = _unwrapped(node)
    if node is not None and node.type == "identifier":
        return constants.get(text(node), ())
    value = _value(node)
    return () if value is None else (value,)


def _operator(node: Node) -> str:
    return text(node.child_by_field_name("operator"))


def _includes(call: Node) -> bool:
    """Whether a call is `<receiver>.includes(...)`."""
    callee = call.child_by_field_name("function")
    return (
        callee is not None
        and callee.type == "member_expression"
        and text(callee.child_by_field_name("property")) == "includes"
    )


def _included(call: Node, constants: Constants) -> Iterator[str]:
    """Yield the literals an `.includes` call checks: its arguments, and its receiver's."""
    callee = call.child_by_field_name("function")
    receiver = _unwrapped(callee.child_by_field_name("object") if callee is not None else None)
    arguments = call.child_by_field_name("arguments")
    if receiver is not None and receiver.type == "array":
        yield from (value for value in map(_value, receiver.named_children) if value is not None)
    else:
        yield from _named(receiver, constants)
    for argument in arguments.named_children if arguments is not None else []:
        yield from _named(argument, constants)


def _value(node: Node | None) -> str | None:
    """Return the value a literal node spells; None for a node that is no literal."""
    if node is None:
        return None
    if node.type in STRINGS:
        parts = node.named_children
        plain = all(part.type != "template_substitution" for part in parts)
        return "".join(text(part) for part in parts) if plain else None
    if node.type == "unary_expression" and _operator(node) == "-":
        number = _value(node.child_by_field_name("argument"))
        return None if number is None or number.startswith("-") else f"-{number}"
    return text(node) if node.type == "number" else None
