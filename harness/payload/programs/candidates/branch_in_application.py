"""Domain Logic in the Application Layer's candidates (ADR-0030, DDD-LAY-01): a branch on state.

Application code coordinates; a decision on what an object holds is a
business rule, and belongs in the domain. The candidate is each `if`,
`switch` or conditional expression the change writes in an `application/`
file whose condition reads a property; the rule-compliance reviewer makes
the rule-versus-coordination call.
"""

from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.candidates.changed import shape_hits
from payload.programs.gates.hit import Rule
from payload.programs.typescript.places import in_application
from payload.programs.typescript.syntax import text, walk

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tree_sitter import Node

    from payload.programs.candidates.changed import Changes
    from payload.programs.gates.hit import Hit

ROW = "DDD-LAY-01"
BRANCH_ON_STATE = Rule(ROW, "branch-on-state", ROW)
# Each branching node, and the field that holds what it branches on.
BRANCHES = MappingProxyType(
    {
        "if_statement": "condition",
        "switch_statement": "value",
        "ternary_expression": "condition",
    }
)


def judge(changes: Changes) -> list[Hit]:
    """Return a candidate per branch on a property the change writes in application code."""
    return shape_hits(changes, BRANCH_ON_STATE, _branches)


def _branches(path: str, root: Node) -> Iterator[tuple[Node, str]]:
    if not in_application(path):
        return
    for node in walk(root):
        read = _property_read(node)
        if read is not None:
            yield node, f"branches on `{text(read)}` in application code: a business rule?"


def _property_read(node: Node) -> Node | None:
    """Return the first property a branching node's condition reads; None for any other node."""
    field = BRANCHES.get(node.type)
    condition = node.child_by_field_name(field) if field is not None else None
    if condition is None:
        return None
    return next((found for found in walk(condition) if found.type == "member_expression"), None)
