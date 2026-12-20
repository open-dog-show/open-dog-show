"""Misplaced Subject's candidates (ADR-0030, REV-STD-01): a file exporting nothing its name names.

A file is named for what it holds, so a target's file-naming rule is broken
where a file exports only names its own name does not name. The candidate
is each export the change writes in such a file; the rule-compliance
reviewer judges it against the target's quoted rule. A file's name names an
export when the words of one of its dotted parts, `change-capacity` or
`decide` of `change-capacity.decide.ts`, run inside the export's words or
hold them. A context's `index.ts` re-exports by design and is never one.
"""

from typing import TYPE_CHECKING

from payload.programs.candidates.changed import shape_hits
from payload.programs.gates.hit import Rule
from payload.programs.review.glossary import words
from payload.programs.typescript.places import INDEX
from payload.programs.typescript.syntax import text

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tree_sitter import Node

    from payload.programs.candidates.changed import Changes
    from payload.programs.gates.hit import Hit

ROW = "REV-STD-01"
MISPLACED = Rule(ROW, "misplaced-subject", ROW)
DECLARATOR = "variable_declarator"


def judge(changes: Changes) -> list[Hit]:
    """Return a candidate per export the change writes in a file whose name names no export."""
    return shape_hits(changes, MISPLACED, _misplaced)


def _misplaced(path: str, root: Node) -> Iterator[tuple[Node, str]]:
    name = path.rsplit("/", 1)[-1]
    if name == INDEX:
        return
    exported = [
        (node, _names(node)) for node in root.named_children if node.type == "export_statement"
    ]
    parts = [f" {words(part)} " for part in name.removesuffix(".ts").split(".") if words(part)]
    named = [names for _node, names in exported if names]
    if not named or any(_names_one(parts, names) for names in named):
        return
    for node, names in exported:
        if names:
            yield node, f"exports `{names[0]}`, which the file name `{name}` does not name"


def _names(export: Node) -> tuple[str, ...]:
    """Return the names an export statement declares; none for a re-export."""
    declared = export.child_by_field_name("declaration")
    if declared is None:
        return ()
    found = declared.child_by_field_name("name")
    if found is not None:
        return (text(found),)
    declarators = (child for child in declared.named_children if child.type == DECLARATOR)
    return tuple(text(d.child_by_field_name("name")) for d in declarators)


def _names_one(parts: list[str], names: tuple[str, ...]) -> bool:
    """Whether one dotted part of the file name runs inside one name's words, or holds them."""
    spelled = [f" {words(name)} " for name in names]
    return any(part in name or name in part for part in parts for name in spelled)
