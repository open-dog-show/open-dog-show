"""Every `switch` statement in a TypeScript file, found in its syntax tree (HAR-GATE-EXHAUST).

Whether a switch is over a union, and whether its cases exhaust it, is the
type checker's to say (`exhaustiveness.py`); the syntax gives what it is
asked about: the discriminant, each case's label, whether a `default` clause
is present, and where each part sits, so a probe can be spliced in. A switch
inside another's discriminant is left out, since its probe would sit in the
other's.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.typescript.syntax import parse, span_of, text, walk

if TYPE_CHECKING:
    from tree_sitter import Node

    from payload.programs.gates.hunk import Span


@dataclass(frozen=True)
class Switch:
    """One switch: its lines, discriminant, case labels and default, and its byte offsets.

    `value` is the parenthesised discriminant's offsets, and `opening` the
    offset just inside the body's opening brace.
    """

    span: Span
    discriminant: str
    labels: tuple[str, ...]
    default: bool
    start: int
    value: tuple[int, int]
    opening: int
    end: int


def find_switches(source: bytes) -> list[Switch]:
    """Return every switch statement in `source`, in source order, none inside a discriminant."""
    found = [_switch(node) for node in walk(parse(source)) if node.type == "switch_statement"]
    return [switch for switch in found if not any(_inside_value(switch, other) for other in found)]


def _switch(node: Node) -> Switch:
    value = _field(node, "value")
    body = _field(node, "body")
    clauses = body.named_children
    return Switch(
        span=span_of(node),
        discriminant=text(value)[1:-1],
        labels=tuple(text(clause.child_by_field_name("value")) for clause in _cases(clauses)),
        default=any(clause.type == "switch_default" for clause in clauses),
        start=node.start_byte,
        value=(value.start_byte, value.end_byte),
        opening=body.start_byte + 1,
        end=node.end_byte,
    )


def _cases(clauses: list[Node]) -> list[Node]:
    return [clause for clause in clauses if clause.type == "switch_case"]


def _field(node: Node, name: str) -> Node:
    """Return a switch's field; a switch the parser built has both its value and its body."""
    child = node.child_by_field_name(name)
    if child is None:
        msg = f"a switch at line {node.start_point.row + 1} has no {name}"
        raise ValueError(msg)
    return child


def _inside_value(switch: Switch, other: Switch) -> bool:
    """Whether `switch` sits inside `other`'s discriminant."""
    return other.value[0] <= switch.start and switch.end <= other.value[1]
