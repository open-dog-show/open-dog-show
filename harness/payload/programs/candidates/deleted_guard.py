"""Overridden Safeties' residual (ADR-0030, REV-BUG-01): a guard the change deletes.

A suppressed lint rule or compiler error is HAR-GATE-SAFETIES' (CC-G04); what
no Gate sees is a guard taken out, a null check or a throw, after which an
input that was refused gets through. The candidate is each line the change
deletes that guards, unless the same line is still in the file, moved; the
definite-defect reviewer must name the input that now gives a wrong result.
"""

import re
from typing import TYPE_CHECKING

from payload.programs.gates.hit import Rule
from payload.programs.gates.hunk import lines_of

if TYPE_CHECKING:
    from payload.programs.candidates.changed import Changes
    from payload.programs.gates.hit import Hit

ROW = "REV-BUG-01"
DELETED_GUARD = Rule(ROW, "deleted-guard", ROW)
GUARD = re.compile(
    r"[!=]==?\s*(null|undefined)\b|\b(null|undefined)\s*[!=]==?|\?\?|\?\.|\bthrow\b"
    r"|\bif\s*\(\s*!|\btypeof\b"
)


def judge(changes: Changes) -> list[Hit]:
    """Return a candidate per guarding line the change deletes and does not keep elsewhere."""
    hits: list[Hit] = []
    for file in changes.files:
        kept = {line.strip() for line in lines_of(file.text)}
        for line in file.removed:
            guard = line.strip()
            if GUARD.search(guard) and guard not in kept:
                reason = "the change deletes a guard: which input does it now let through?"
                hits.append(DELETED_GUARD.hit(file.path, reason, guard))
    return hits
