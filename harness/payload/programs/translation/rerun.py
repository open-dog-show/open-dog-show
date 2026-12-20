"""The Translation re-run (ADR-0027): fills carried forward, re-opened Holes shown, drift reported.

A later storm re-runs the script, never the model over settled choices. A
filled Hole is carried forward while its entry still records the Hole as the
Draft raises it, which the Judge already holds to; a Hole whose evidence names
or mechanical input moved is open again, and the entry it had is shown beside
it as its previous fill. An entry whose Hole the Draft no longer raises, its
element gone, is dropped from the ledger, since the Context model wins. Every
declaration the committed Code model holds otherwise than the re-derived one is
a drift finding (HAR-TR-DRIFT), reported and then overwritten.
"""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from payload.programs.code_model import code_model_documents
from payload.programs.translation.drift import drift
from payload.programs.translation.ledger import hole_document

if TYPE_CHECKING:
    from payload.programs.code_model import CodeModel
    from payload.programs.translation.draft import Translation
    from payload.programs.translation.ledger import Ledger, LedgerEntry

DRIFT = "drift (HAR-TR-DRIFT)"
WINS = "the Context model wins"


@dataclass(frozen=True)
class Carried:
    """A re-run's Translation, the ledger carried forward, and the entries it dropped."""

    translation: Translation
    ledger: Ledger
    dropped: tuple[LedgerEntry, ...]


def carry_forward(translation: Translation, ledger: Ledger) -> Carried:
    """Return the re-run of `translation` from `ledger` with every unclaimed entry dropped.

    An unclaimed entry answers no Hole raised, so dropping it changes nothing derived.
    """
    dropped = translation.unclaimed
    return Carried(replace(translation, unclaimed=()), ledger.without(dropped), dropped)


def dropped_lines(dropped: tuple[LedgerEntry, ...]) -> tuple[str, ...]:
    """Return a report line per entry dropped, naming its Hole."""
    return tuple(
        f"dropped the ledger's entry for the {e.hole.kind} of {e.hole.element!r}:"
        " the Draft raises no such Hole any more"
        for e in dropped
    )


def open_document(translation: Translation, ledger: Ledger) -> dict[str, list[dict[str, object]]]:
    """Return the open Holes as the ledger holds a Hole, a re-opened one with its previous fill."""
    holes = []
    for hole in translation.open:
        document = hole_document(hole)
        previous = ledger.previous(hole)
        if previous is not None:
            document["previous"] = {
                "choice": previous.choice,
                "reason": previous.reason,
                "by": previous.by,
            }
        holes.append(document)
    return {"open": holes}


def drift_lines(derived: CodeModel, committed: CodeModel) -> tuple[str, ...]:
    """Return a report line per drift finding of the committed Code model against `derived`."""
    found = drift(code_model_documents(derived), code_model_documents(committed))
    return tuple(f"{DRIFT}: {finding}; {WINS}" for finding in found)


def waiting_line(holes: int) -> str:
    """Return the line a re-run with open Holes reports in place of drift, which waits for them.

    With a Hole open the derivation is a Draft, whose candidates would show as drift.
    """
    open_holes = f"{holes} Hole is" if holes == 1 else f"{holes} Holes are"
    return (
        f"{DRIFT} is not judged while {open_holes} open; it is reported once every Hole is filled"
    )


def unloadable_line(error: Exception) -> str:
    """Return the drift line for a committed Code model that does not load at all."""
    return f"{DRIFT}: the committed Code model does not load ({error}); {WINS}"
