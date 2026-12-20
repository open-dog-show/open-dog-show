"""A TypeScript file's syntax tree, and what a Fill-file Gate finds in it (ADR-0054).

A Python TypeScript parser gives the tree, so a Gate reads TypeScript without
a TypeScript program of the harness's own. A finder walks the tree and
returns each `Finding`: what kind of shape it found, the lines it spans and
the source of the node, which the Gate turns into a hit and its hunk.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

import tree_sitter_typescript
from tree_sitter import Language, Node, Parser

from payload.programs.gates.hunk import Span, lines_of

if TYPE_CHECKING:
    from collections.abc import Iterator

TYPESCRIPT = Language(tree_sitter_typescript.language_typescript())
# The single-character escapes of a TypeScript string; any other escaped
# character, a quote or a backslash among them, stands for itself.
SINGLE_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}


@dataclass(frozen=True)
class Finding[K]:
    """One shape a finder found: its kind, the lines it spans, and what names it."""

    kind: K
    span: Span
    detail: str


def parse(source: bytes) -> Node:
    """Return the root of `source`'s syntax tree."""
    return Parser(TYPESCRIPT).parse(source).root_node


def walk(node: Node) -> Iterator[Node]:
    """Yield `node` and every named node under it, in source order."""
    yield node
    for child in node.named_children:
        yield from walk(child)


def text(node: Node | None) -> str:
    """Return a node's source text; empty for no node."""
    if node is None or node.text is None:
        return ""
    return node.text.decode("utf-8")


def string_value(node: Node | None) -> str | None:
    """Return the value a plain string literal stands for; None for any other node.

    A template string is no plain literal, so a name held in one is never read.
    """
    if node is None or node.type != "string":
        return None
    return "".join(_string_part(part) for part in node.named_children)


def _string_part(part: Node) -> str:
    source = text(part)
    return _unescaped(source[1:]) if part.type == "escape_sequence" else source


def _unescaped(escape: str) -> str:
    """Return what an escape stands for, given what follows its backslash."""
    if escape[0] in {"x", "u"}:
        return chr(int(escape[1:].strip("{}"), 16))
    if escape[0] in {"\n", "\r"}:
        return ""  # a line continuation adds nothing to the string
    return SINGLE_ESCAPES.get(escape, escape)


def brief(node: Node) -> str:
    """Return a node's source as one line: its first, marked when more follow."""
    lines = lines_of(text(node))
    return lines[0] if len(lines) == 1 else f"{lines[0]} ..."


def span_of(node: Node) -> Span:
    """Return the lines a node spans, numbered from 1."""
    return Span(node.start_point.row + 1, node.end_point.row + 1)


def finding[K](kind: K, node: Node, detail: str) -> Finding[K]:
    """Return a finding of `kind` on `node`, named by `detail`."""
    return Finding(kind, span_of(node), detail)
