"""What the filler and the Verifier answered about one Hole, read from their text (ADR-0027).

Each answers one JSON object, alone or in one fenced block (`headless/answer.py`),
validated against `payload/schemas/translation-answers.schema.json`: the
filler one option and its one-line reason, or that no option fits with the
question for the Storm; the Verifier confirmed or flagged with its reason.
Anything else is invalid, and the error names the Hole. A fill's choice is
held to its kind's shape by the ledger entry it becomes, not here.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.headless.answer import json_answer
from payload.programs.schemas import Definition
from payload.programs.translation.ledger import Verdict, Verification

if TYPE_CHECKING:
    from payload.programs.translation.holes import Choice, Hole

SCHEMA = "translation-answers.schema.json"


@dataclass(frozen=True)
class Fill:
    """The filler's choice for a Hole and its one-line reason."""

    choice: Choice
    reason: str


@dataclass(frozen=True)
class NoOptionFits:
    """The filler found no option fits: the question the Slice's Storm decides."""

    question: str


def read_fill(text: str, hole: Hole) -> Fill | NoOptionFits:
    """Return the filler's answer about `hole`.

    Raises:
        AnswerInvalidError: the answer is no JSON object of its schema; the message names `hole`.
    """
    found = json_answer(text, Definition(SCHEMA, "fill"), f"the filler's answer on {hole.named}")
    if "no_option_fits" in found:
        return NoOptionFits(found["no_option_fits"])
    return Fill(found["choice"], found["reason"])


def read_verification(text: str, hole: Hole, by: str) -> Verification:
    """Return the Verifier's verdict on `hole`, made by the model `by`, or raise naming the Hole."""
    source = f"the Verifier's answer on {hole.named}"
    found = json_answer(text, Definition(SCHEMA, "verdict"), source)
    return Verification(by, Verdict(found["verdict"]), found["reason"])
