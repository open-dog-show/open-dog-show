"""Invariant Enforced Outside the Root's candidates (ADR-0030, DDD-AGG-05): an application throw.

The aggregate's root checks its invariants; a check that throws from
application code is one a path around that code skips. The candidate is each
`if` the change writes in an `application/` file whose branch throws; the
definite-defect reviewer must show the path that bypasses the root.
"""

from typing import TYPE_CHECKING

from payload.programs.candidates.changed import shape_hits
from payload.programs.gates.hit import Rule
from payload.programs.typescript.places import in_application
from payload.programs.typescript.syntax import brief, walk

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tree_sitter import Node

    from payload.programs.candidates.changed import Changes
    from payload.programs.gates.hit import Hit

ROW = "DDD-AGG-05"
GUARD_OUTSIDE_ROOT = Rule(ROW, "guard-outside-root", ROW)
THROW = "throw_statement"


def judge(changes: Changes) -> list[Hit]:
    """Return a candidate per if-then-throw the change writes in application code."""
    return shape_hits(changes, GUARD_OUTSIDE_ROOT, _guards)


def _guards(path: str, root: Node) -> Iterator[tuple[Node, str]]:
    if not in_application(path):
        return
    for node in walk(root):
        branch = node.child_by_field_name("consequence") if node.type == "if_statement" else None
        if branch is not None and _throws(branch):
            yield node, f"`{brief(node)}` throws from application code: an invariant of a root?"


def _throws(branch: Node) -> bool:
    """Whether a branch is a throw, or a block one of whose statements is."""
    return branch.type == THROW or any(child.type == THROW for child in branch.named_children)
