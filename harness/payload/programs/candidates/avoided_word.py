"""Ubiquitous Language Violation's candidates (ADR-0030, DDD-UL-01): a name with an avoided word.

The glossary names, for each term, the words it avoids for it; a name in
code that uses one breaks the ubiquitous language. The candidate is each
name the change writes whose words hold an avoided word, `roomSize` for
`size`; the rule-compliance reviewer quotes the glossary entry. The glossary
terms a Diff uses already reach that reviewer (`review/glossary.py`); this
script points at the lines.
"""

import re
from typing import TYPE_CHECKING

from payload.programs.candidates.changed import shape_hits
from payload.programs.gates.hit import Rule
from payload.programs.review.glossary import GLOSSARY_ROW, words
from payload.programs.typescript.syntax import text, walk

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tree_sitter import Node

    from payload.programs.candidates.changed import Changes, Shapes
    from payload.programs.gates.hit import Hit
    from payload.programs.review.glossary import Term

ROW = GLOSSARY_ROW
AVOIDED_WORD = Rule(ROW, "avoided-word", ROW)
NAMES = frozenset(
    {
        "identifier",
        "property_identifier",
        "type_identifier",
        "shorthand_property_identifier",
        "shorthand_property_identifier_pattern",
    }
)


def judge(changes: Changes) -> list[Hit]:
    """Return a candidate per name the change writes that uses a word the glossary avoids."""
    if not changes.glossary:
        return []
    return shape_hits(changes, AVOIDED_WORD, _avoiding(changes.glossary))


def _avoiding(glossary: tuple[Term, ...]) -> Shapes:
    avoided = [(term, words(word)) for term in glossary for word in term.avoid if words(word)]

    def shapes(_path: str, root: Node) -> Iterator[tuple[Node, str]]:
        for node in walk(root):
            if node.type not in NAMES:
                continue
            said = f" {words(text(node))} "
            found = next(
                ((t, w) for t, w in avoided if re.search(rf" {re.escape(w)} ", said)), None
            )
            if found is not None:
                term, word = found
                yield (
                    node,
                    f"`{text(node)}` uses {word!r}, which the glossary avoids for **{term.name}**",
                )

    return shapes
