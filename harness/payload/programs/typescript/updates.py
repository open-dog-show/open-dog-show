"""An aggregate update with no version predicate (DDD-AGG-10), found in a persistence file's syntax.

A Legacy repository writes its aggregate through SQL it holds as a string. An
`UPDATE ... SET` that names no `version` overwrites whatever another
transaction committed since the aggregate was loaded. The immutable-aggregate
filter needs no list: an aggregate that no command mutates is never updated,
so its repository holds no `UPDATE` to judge. A statement built from parts
the syntax cannot join is not read.
"""

import re
from typing import TYPE_CHECKING

from payload.programs.typescript.syntax import finding, parse, text, walk

if TYPE_CHECKING:
    from payload.programs.typescript.syntax import Finding

STRINGS = frozenset({"string", "template_string"})
UPDATE = re.compile(r"\bUPDATE\s+\S+\s+SET\b", re.IGNORECASE)
VERSION = re.compile(r"\bversion\b", re.IGNORECASE)
UNVERSIONED = "an UPDATE with no version predicate"
QUOTES = "`'\""


def find_unversioned_updates(source: bytes) -> list[Finding[str]]:
    """Return every SQL `UPDATE ... SET` string in `source` that names no `version`."""
    return [
        finding(UNVERSIONED, node, " ".join(text(node).strip(QUOTES).split())[:80])
        for node in walk(parse(source))
        if node.type in STRINGS and UPDATE.search(text(node)) and not VERSION.search(text(node))
    ]
