"""Untranslated Context Crossing's candidates (ADR-0030, DDD-BC-02): a foreign model in the domain.

Crossing contexts goes through a translation; a domain that imports another
model's types, a package's or another context's, speaks that model's
language. A domain import of another context's domain is HAR-GATE-XCTX's;
what is left is the foreign type the Gate cannot tell from a plain one. The
candidate is each import the change writes in a `domain/` file from a
package, or from a path whose context is not the file's; the rule-compliance
reviewer judges whether a foreign type entered untranslated.
"""

import posixpath
from typing import TYPE_CHECKING

from payload.programs.candidates.changed import shape_hits
from payload.programs.gates.hit import Rule
from payload.programs.typescript.places import Layer, place_of
from payload.programs.typescript.syntax import string_value

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tree_sitter import Node

    from payload.programs.candidates.changed import Changes
    from payload.programs.gates.hit import Hit

ROW = "DDD-BC-02"
FOREIGN_IMPORT = Rule(ROW, "foreign-import", ROW)
RELATIVE = (".", "/")


def judge(changes: Changes) -> list[Hit]:
    """Return a candidate per import of a package or another context the change writes in domain."""
    return shape_hits(changes, FOREIGN_IMPORT, _foreign)


def _foreign(path: str, root: Node) -> Iterator[tuple[Node, str]]:
    place = place_of(path)
    if place is None or place.layer is not Layer.DOMAIN:
        return
    for node in root.named_children:
        source = (
            string_value(node.child_by_field_name("source"))
            if node.type == "import_statement"
            else None
        )
        if source is None:
            continue
        if not source.startswith(RELATIVE):
            yield node, f"the domain imports from the package `{source}`: a foreign model?"
            continue
        imported = place_of(posixpath.normpath(posixpath.join(posixpath.dirname(path), source)))
        if imported is not None and imported.context != place.context:
            yield node, f"the domain imports from another context, `{source}`: translated?"
