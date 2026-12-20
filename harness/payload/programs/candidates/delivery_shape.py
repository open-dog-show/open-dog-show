"""Delivery-Aware Use Case's candidates (ADR-0030, CA-DEP-02): a wire format named inside.

Outer names and formats stay out of the inner circles. A framework or a
driver imported inward is HAR-GATE-DEP's; what is left is the shape of the
delivery, a request, a response, a header or a JSON body, handed to domain or
application code by name. The candidate is each line the change writes in a
`domain/` or `application/` file holding a name whose words hold one of
`DELIVERY`, once per line; the rule-compliance reviewer judges it.
"""

from typing import TYPE_CHECKING

from payload.programs.candidates.changed import shape_hits
from payload.programs.gates.hit import Rule
from payload.programs.review.glossary import words
from payload.programs.typescript.places import place_of
from payload.programs.typescript.syntax import text, walk

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tree_sitter import Node

    from payload.programs.candidates.changed import Changes
    from payload.programs.gates.hit import Hit

ROW = "CA-DEP-02"
DELIVERY_NAME = Rule(ROW, "delivery-name", ROW)
DELIVERY = frozenset(
    {
        "request",
        "response",
        "req",
        "res",
        "http",
        "https",
        "header",
        "headers",
        "json",
        "dto",
        "xml",
        "csv",
        "cookie",
        "cookies",
        "querystring",
    }
)
NAMES = frozenset({"identifier", "property_identifier", "type_identifier"})


def judge(changes: Changes) -> list[Hit]:
    """Return a candidate per line the change writes in an inner layer that names the delivery."""
    return shape_hits(changes, DELIVERY_NAME, _delivery)


def _delivery(path: str, root: Node) -> Iterator[tuple[Node, str]]:
    place = place_of(path)
    if place is None or not place.layer.inner:
        return
    lines: set[int] = set()
    for node in walk(root):
        if node.type not in NAMES or node.start_point.row in lines:
            continue
        said = set(words(text(node)).split(" ")) & DELIVERY
        if said:
            lines.add(node.start_point.row)
            yield node, f"`{text(node)}` names the delivery ({', '.join(sorted(said))}) inside"
