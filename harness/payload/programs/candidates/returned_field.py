"""Mutable Data's residual (ADR-0030, CC-CON-01): a method that hands out its mutable collection.

Module-level state is HAR-GATE-MODSTATE's (RF-GLOB-01); what is left is data
one module shares with another by reference. A class that returns its own
array, map or set lets its caller change it behind its back. The candidate
is each `return this.<field>` the change writes where the class declares the
field holding a collection not typed readonly; the definite-defect reviewer
must name the caller that changes it.
"""

import re
from typing import TYPE_CHECKING

from payload.programs.candidates.changed import shape_hits
from payload.programs.gates.hit import Rule
from payload.programs.typescript.syntax import text, walk

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tree_sitter import Node

    from payload.programs.candidates.changed import Changes
    from payload.programs.gates.hit import Hit

ROW = "CC-CON-01"
RETURNED_FIELD = Rule(ROW, "returned-collection", ROW)
COLLECTION_TYPE = re.compile(r"^:\s*(\S.*\[\]|(Array|Map|Set|Record)\s*<)")
READONLY_TYPE = re.compile(r"^:\s*(readonly\s|Readonly|ReadonlyArray|ReadonlyMap|ReadonlySet)")
COLLECTION_VALUE = re.compile(r"^(\[|\{|new\s+(Array|Map|Set)\b)")


def judge(changes: Changes) -> list[Hit]:
    """Return a candidate per `return this.<field>` of a field holding a mutable collection."""
    return shape_hits(changes, RETURNED_FIELD, _returned)


def _returned(_path: str, root: Node) -> Iterator[tuple[Node, str]]:
    for body in walk(root):
        if body.type != "class_body":
            continue
        fields = _collections(body)
        for node in walk(body):
            name = _returned_field(node)
            if name in fields:
                yield node, f"returns its field `{name}`, a mutable collection, by reference"


def _collections(body: Node) -> frozenset[str]:
    """Return each field of a class body that holds a collection its type does not make readonly."""
    found = set()
    for field in body.named_children:
        if field.type != "public_field_definition":
            continue
        typed = text(field.child_by_field_name("type"))
        value = text(field.child_by_field_name("value"))
        if READONLY_TYPE.match(typed):
            continue
        if COLLECTION_TYPE.match(typed) or COLLECTION_VALUE.match(value):
            found.add(text(field.child_by_field_name("name")))
    return frozenset(found)


def _returned_field(node: Node) -> str:
    """Return the field a `return this.<field>;` returns; empty for any other node."""
    if node.type != "return_statement" or not node.named_children:
        return ""
    value = node.named_children[0]
    target = value.child_by_field_name("object")
    if value.type != "member_expression" or target is None or target.type != "this":
        return ""
    return text(value.child_by_field_name("property"))
