"""Check-then-Act Race's candidates (ADR-0030, REV-CONC-01): a function that reads, then writes.

A read followed by a write on shared state loses an update when another
call writes in between, unless the two are atomic or the write is guarded by
a version. The candidate is each function the change writes in that calls
something that reads, its name's first word in `READS`, and later
something that writes, in `WRITES`; the definite-defect reviewer must name
both interleavings.
"""

from typing import TYPE_CHECKING

from payload.programs.candidates.changed import shape_hits
from payload.programs.gates.hit import Rule
from payload.programs.review.glossary import words
from payload.programs.typescript.scopes import FUNCTIONS
from payload.programs.typescript.syntax import text, walk

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tree_sitter import Node

    from payload.programs.candidates.changed import Changes
    from payload.programs.gates.hit import Hit

ROW = "REV-CONC-01"
READ_THEN_WRITE = Rule(ROW, "read-then-write", ROW)
READS = frozenset(
    {"get", "find", "load", "read", "fetch", "exists", "has", "count", "lookup", "select", "query"}
)
WRITES = frozenset(
    {
        "save",
        "insert",
        "update",
        "delete",
        "put",
        "set",
        "write",
        "create",
        "remove",
        "upsert",
        "store",
        "persist",
    }
)


def judge(changes: Changes) -> list[Hit]:
    """Return a candidate per function the change writes that reads and then writes."""
    return shape_hits(changes, READ_THEN_WRITE, _reading_then_writing)


def _reading_then_writing(_path: str, root: Node) -> Iterator[tuple[Node, str]]:
    for node in walk(root):
        if node.type not in FUNCTIONS:
            continue
        called = [_callee(call) for call in walk(node) if call.type == "call_expression"]
        read = next((index for index, name in enumerate(called) if _verb(name) in READS), None)
        if read is None:
            continue
        written = next((name for name in called[read + 1 :] if _verb(name) in WRITES), None)
        if written is not None:
            yield (
                node,
                (
                    f"reads with `{called[read]}`, then writes with `{written}`: "
                    "atomic, or guarded by a version?"
                ),
            )


def _callee(call: Node) -> str:
    """Return the name a call calls: the function's, or the method's after the last dot."""
    function = call.child_by_field_name("function")
    if function is not None and function.type == "member_expression":
        function = function.child_by_field_name("property")
    return text(function)


def _verb(name: str) -> str:
    spelled = words(name).split(" ")
    return spelled[0]
