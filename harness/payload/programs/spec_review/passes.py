"""The Spec review's three passes (HAR-CLOSE-01, ADR-0030): clones, then drift, then conformance.

Each runs over the context as main holds it, the work tree checked out at
the commit: the clone Gate (HAR-GATE-CLONE) with its generated-pair filter,
the Translation's drift check (HAR-TR-DRIFT), and the conformance script
(HAR-SIG-CONFORM). A clone or a conformance hit the Suppression list at the
commit suppresses is not raised again, and one that is raised carries its
Suppression-list key; a drift finding never is suppressed, since the Context
model wins. A Translation that is not whole on main, a Hole
open, an entry no Hole raised or an upstream missing, is no drift to dispose
but a refusal, since the derived model it would be compared with is a Draft.
"""

from typing import TYPE_CHECKING

from payload.programs import suppression_list
from payload.programs.candidates import conformance
from payload.programs.gates import clone, translation_check
from payload.programs.gates.gate import Diff
from payload.programs.spec_review.findings_issue import Raised
from payload.programs.suppression_list import KeyedEntry, fingerprint
from payload.programs.translation.check import DRIFT_ROW

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from payload.programs.gates.hit import Hit


class TranslationUnfinishedError(Exception):
    """The Translation on main is not whole, so no drift can be read; the message says why."""


def raised(home: Path, commit: str) -> tuple[Raised, ...]:
    """Return every hit the three passes raise over the home at `commit`, pass by pass.

    Raises:
        TranslationUnfinishedError: the Translation at `commit` is not whole.
    """
    diff = Diff(home, commit, commit)
    suppression = suppression_list.read_at(home, commit)
    clones, _suppressed = suppression_list.split(clone.GATE.run(diff), suppression)
    conforming, _suppressed = suppression_list.split(conformance.SCRIPT.run(diff), suppression)
    return (*_as_raised(clones), *drift(diff), *_as_raised(conforming))


def drift(diff: Diff) -> tuple[Raised, ...]:
    """Return a drift finding per declaration the committed Code model holds otherwise.

    Raises:
        TranslationUnfinishedError: the Translation check finds anything but drift.
    """
    hits = translation_check.GATE.run(diff)
    unfinished = [
        str(hit) for hit in hits if hit.rule != translation_check.DECLARATION_DRIFTED.name
    ]
    if unfinished:
        msg = f"the Translation on main is not whole: {'; '.join(unfinished)}"
        raise TranslationUnfinishedError(msg)
    return tuple(Raised(DRIFT_ROW, hit.path, hit.reason, carrier=hit.carrier) for hit in hits)


def _as_raised(hits: Iterable[Hit]) -> tuple[Raised, ...]:
    return tuple(
        Raised(
            hit.row,
            hit.path,
            hit.reason,
            KeyedEntry(hit.tool_rule, hit.path, fingerprint(hit.hunk)),
            hit.carrier,
        )
        for hit in hits
    )
