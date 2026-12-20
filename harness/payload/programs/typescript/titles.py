"""Read a TypeScript test file's test titles from its syntax tree, never by matching text.

A Python TypeScript parser gives the tree (ADR-0054). A `describe` call nests
its title over the tests in its callback, and an `it` or `test` call names one
test, through any modifier: `it.skipIf(unfilled)("title", ...)` and
`describe.skip("title", ...)` read the same as their plain calls. A title that
is not a plain string literal is not read, and nothing under a `describe` the
program cannot name is read either, so a test the program cannot name is
missing, never misnamed.
"""

from typing import TYPE_CHECKING

from payload.programs.typescript.syntax import parse, string_value

if TYPE_CHECKING:
    from tree_sitter import Node

SUITES = frozenset({"describe", "suite"})
TESTS = frozenset({"it", "test"})


def declared_tests(source: bytes) -> tuple[tuple[str, ...], ...]:
    """Return each test's titles, outermost `describe` first, in the file's order."""
    return tuple(_titles(parse(source), ()))


def _titles(node: Node, outer: tuple[str, ...]) -> list[tuple[str, ...]]:
    if node.type == "call_expression":
        callee = _callee(node)
        title = _first_string(node)
        if title is not None and callee in TESTS:
            return [(*outer, title)]
        if callee in SUITES:
            arguments = node.child_by_field_name("arguments")
            return _children(arguments, (*outer, title)) if arguments and title is not None else []
    return _children(node, outer)


def _children(node: Node, outer: tuple[str, ...]) -> list[tuple[str, ...]]:
    return [titles for child in node.named_children for titles in _titles(child, outer)]


def _callee(call: Node) -> str | None:
    """Return the name a call's function starts from: `it` for `it.skipIf(x)(...)`."""
    function = call.child_by_field_name("function")
    while function is not None and function.type in {"member_expression", "call_expression"}:
        field = "object" if function.type == "member_expression" else "function"
        function = function.child_by_field_name(field)
    if function is None or function.type != "identifier" or function.text is None:
        return None
    return function.text.decode("utf-8")


def _first_string(call: Node) -> str | None:
    arguments = call.child_by_field_name("arguments")
    first = arguments.named_children[0] if arguments and arguments.named_children else None
    return string_value(first)
