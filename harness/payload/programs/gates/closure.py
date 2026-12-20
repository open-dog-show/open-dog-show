"""HAR-GATE-CLOSURE (ADR-0030, ADR-0032): every Finding and every rung-3 hit has a Disposition.

The Ticket review leaves its dispositions file at its tip
(`dispositions_file.py`): each Finding and script-fed hit it leaves, with its
Disposition or open. The Gate raises a hit per open entry, on its file, and
one when the home holds no dispositions file of the Diff's tip, since then
no review closed the commit. Whether each entry has a Disposition is
mechanical, so the closure is a Gate even though what it counts was judged
at rung 3. It runs in the closure job alone (`Stage.CLOSURE_JOB`), which
fills the runner's folder from the review job's upload, and never in a
Claim, since the review it closes runs only on a green one.

In the harness's CI it also closes the restated-listing hits on the Payload's
own text (ADR-0050): a hit is disposed `fixed` when the text no longer raises
it, and `not a listing` by the human's entry in the harness repo's own
Suppression list, so each hit the list does not key is open (`listings`).
"""

from typing import TYPE_CHECKING

from payload.programs.dispositions_file import DISPOSITIONS, parse_dispositions
from payload.programs.files import read_bytes
from payload.programs.gates.gate import Gate, Stage
from payload.programs.gates.hit import Rule
from payload.programs.judgement_set.model import ContextKind

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from payload.programs.dispositions_file import Dispositions
    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.suppression_list import SuppressionList

ROW = "HAR-GATE-CLOSURE"
OPEN = Rule(ROW, "undisposed", ROW)
UNREVIEWED = Rule(ROW, "unreviewed", ROW)


def check(left: Dispositions | None, tip: str) -> list[Hit]:
    """Return a hit per entry left open, or one when `left` is no review's at `tip`."""
    if left is None:
        return [UNREVIEWED.hit(DISPOSITIONS, f"no review left its dispositions at {tip}")]
    if left.tip != tip:
        why = f"the dispositions are the review's at {left.tip}, not at {tip}"
        return [UNREVIEWED.hit(DISPOSITIONS, why)]
    return [
        OPEN.hit(entry.file or DISPOSITIONS, f"`{entry.subject}` awaits a Disposition")
        for entry in left.open
    ]


def listings(hits: Sequence[Hit], suppression: SuppressionList) -> list[Hit]:
    """Return a hit per restated-listing hit no entry of `suppression` disposes, on its hunk."""
    return [
        OPEN.hit(hit.path, f"`{hit}` awaits a Disposition: fixed or not a listing", hit.hunk)
        for hit in hits
        if not suppression.suppresses(hit)
    ]


def read_dispositions(home: Path) -> Dispositions | None:
    """Return the dispositions file the review left at the home; None when it left none.

    Raises:
        DispositionsError: the file is not a dispositions file.
    """
    content = read_bytes(home / DISPOSITIONS)
    return None if content is None else parse_dispositions(content.decode("utf-8"), DISPOSITIONS)


def run(diff: Diff) -> list[Hit]:
    """Return the closure's hits over the dispositions file at the home, read as the review left it.

    Raises:
        DispositionsError: the file is not a dispositions file.
    """
    return check(read_dispositions(diff.home), diff.tip)


GATE = Gate(ROW, (OPEN, UNREVIEWED), run, frozenset({Stage.CLOSURE_JOB}), context=ContextKind.BOTH)
