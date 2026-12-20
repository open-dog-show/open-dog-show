"""The translation check (HAR-TR-CHECK, ADR-0027): the committed Code model is the Translation's.

After the Holes are filled, three things must hold: no Hole remains open, every
ledger entry answers a Hole the Draft raises, and every committed Code-model
declaration equals what the Translation derives from the Context models and
the ledger at that commit. A mechanical declaration edited by hand, or a
judgement declaration no entry records, then shows as a drift finding
(`drift.py`). An exposure departure needs no override list: it is the exposure
Hole's choice. Each finding names its rule and the file it is on, so the
HAR-TR-CHECK Gate raises it as a hit and the program prints it.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from payload.programs.code_model import code_model_documents
from payload.programs.translation.drift import drift
from payload.programs.translation.ledger import LEDGER_PATH

if TYPE_CHECKING:
    from payload.programs.code_model import CodeModel
    from payload.programs.translation.draft import Translation


DRIFT_ROW = "HAR-TR-DRIFT"


class CheckRule(StrEnum):
    """What a translation-check finding breaks, named as the Gate's tool rule."""

    HOLE_OPEN = "hole-open"
    ENTRY_UNCLAIMED = "entry-unclaimed"
    DECLARATION_DRIFTED = "declaration-drifted"


@dataclass(frozen=True)
class CheckFinding:
    """One translation-check finding: its rule, the file it is on, and why."""

    rule: CheckRule
    path: str
    reason: str

    def __str__(self) -> str:
        """Return the finding's reason, the line the program prints."""
        return self.reason


def translation_check(translation: Translation, committed: CodeModel) -> tuple[CheckFinding, ...]:
    """Return a finding per open Hole, per entry answering none, and per drifted declaration.

    While a Hole is open or an entry unclaimed the derived model is a Draft, so
    no declaration is compared.
    """
    findings = [
        CheckFinding(
            CheckRule.HOLE_OPEN, LEDGER_PATH, f"{h.named} is open: no ledger entry answers it"
        )
        for h in translation.open
    ]
    findings += [
        CheckFinding(
            CheckRule.ENTRY_UNCLAIMED,
            LEDGER_PATH,
            f"the ledger's entry for the {e.hole.kind} of {e.hole.element!r}"
            " answers no Hole raised",
        )
        for e in translation.unclaimed
    ]
    if findings:
        return tuple(findings)
    derived = code_model_documents(translation.model)
    return tuple(
        CheckFinding(CheckRule.DECLARATION_DRIFTED, found.file, str(found))
        for found in drift(derived, code_model_documents(committed))
    )
