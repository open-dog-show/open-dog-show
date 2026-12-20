"""Overstated Guarantee's candidates (ADR-0030, CC-CMT-01): a written comment that promises.

A comment or a doc that claims more than its code does is a definite
defect: a reader relies on the claim. The candidate is each comment the
change writes that promises something, a word of `PROMISES` in it; the
definite-defect reviewer judges whether the code it describes holds to it.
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

ROW = "CC-CMT-01"
PROMISE = Rule(ROW, "comment-promises", ROW)
PROMISES = re.compile(
    r"\b(always|never|guarantee[sd]?|ensures?|only|cannot|can't|must|atomic(ally)?|idempotent"
    r"|thread-safe|exactly|at most|at least|every|impossible)\b",
    re.IGNORECASE,
)


def judge(changes: Changes) -> list[Hit]:
    """Return a candidate per comment the change writes that promises something."""
    return shape_hits(changes, PROMISE, _promising)


def _promising(_path: str, root: Node) -> Iterator[tuple[Node, str]]:
    for node in walk(root):
        found = PROMISES.search(text(node)) if node.type == "comment" else None
        if found is not None:
            yield node, f"the comment promises {found[0]!r}: does the code it describes hold to it?"
