"""Non-Atomic Factory's candidates (ADR-0030, DDD-FAC-01): an object built, then completed.

Creating an aggregate is one atomic step that yields an object whose
invariants hold; one built with `new` and completed by an assignment or a
setter is inconsistent in between. The candidate is each statement the
change writes that assigns a property of, or calls a `set` method on, a
name an earlier statement of the same block bound to a `new` instance; the
definite-defect reviewer names the invariant left open.
"""

from typing import TYPE_CHECKING

from payload.programs.candidates.changed import shape_hits
from payload.programs.gates.hit import Rule
from payload.programs.review.glossary import words
from payload.programs.typescript.syntax import text, walk

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tree_sitter import Node

    from payload.programs.candidates.changed import Changes
    from payload.programs.gates.hit import Hit

ROW = "DDD-FAC-01"
COMPLETED_AFTER = Rule(ROW, "completed-after-new", ROW)
BLOCKS = frozenset({"program", "statement_block"})
SETTER = "set"


def judge(changes: Changes) -> list[Hit]:
    """Return a candidate per statement that completes an object an earlier one built."""
    return shape_hits(changes, COMPLETED_AFTER, _completions)


def _completions(_path: str, root: Node) -> Iterator[tuple[Node, str]]:
    for block in walk(root):
        if block.type not in BLOCKS:
            continue
        built: set[str] = set()
        for statement in block.named_children:
            completed = _completed(statement)
            if completed in built:
                yield statement, f"completes `{completed}` after it is built with `new`"
            built |= _built(statement)


def _built(statement: Node) -> set[str]:
    """Return each name a `const` or `let` statement binds to a `new` instance."""
    if statement.type != "lexical_declaration":
        return set()
    return {
        text(d.child_by_field_name("name"))
        for d in statement.named_children
        if d.type == "variable_declarator" and _new(d.child_by_field_name("value"))
    }


def _new(value: Node | None) -> bool:
    return value is not None and value.type == "new_expression"


def _completed(statement: Node) -> str:
    """Return the name a statement sets a property of, or calls a setter on; empty otherwise."""
    if statement.type != "expression_statement" or not statement.named_children:
        return ""
    expression = statement.named_children[0]
    if expression.type == "assignment_expression":
        return _receiver(expression.child_by_field_name("left"))
    if expression.type == "call_expression":
        member = expression.child_by_field_name("function")
        method = text(member.child_by_field_name("property")) if member is not None else ""
        if words(method).split(" ")[0] == SETTER:
            return _receiver(member)
    return ""


def _receiver(member: Node | None) -> str:
    """Return the name a member expression reads from, when it is a plain name; empty otherwise."""
    if member is None or member.type != "member_expression":
        return ""
    target = member.child_by_field_name("object")
    return text(target) if target is not None and target.type == "identifier" else ""
