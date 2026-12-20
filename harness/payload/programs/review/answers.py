"""What a reviewer or a Verifier answered (ADR-0030), read from its text and held to the inputs.

Each answers one JSON object of its definition in
`payload/schemas/review-answers.schema.json`. An answer that is no such
object is invalid as a whole, and the error names the class. A claim within a
valid answer is a Finding only when the inputs bear it out: its line is one
the Diff shows, its row one the prompt offered its class, a compliance
claim's quote the rule's own words, a disposition one its hit's kind names
for a hit the prompt numbered, each hit disposed once. A claim that misses is
no Finding: it is kept with why, for the review's report, and never verified.
"""

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from payload.programs.headless.answer import json_answer
from payload.programs.judgement_set.model import ReviewClass
from payload.programs.review.findings import Finding, Verdict
from payload.programs.review.inputs import holds_quote
from payload.programs.schemas import Definition

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from payload.programs.review.inputs import Candidate, ReviewInputs

SCHEMA = "review-answers.schema.json"
VERDICT = "verdict"


@dataclass(frozen=True)
class NotAFinding:
    """A claim a reviewer made that the inputs do not bear out: its class, the claim, and why."""

    review_class: ReviewClass
    claim: str
    why: str


@dataclass(frozen=True)
class Reply:
    """What one reviewer said: its class, its model, and the text of its answer."""

    review_class: ReviewClass
    reviewer: str
    text: str


@dataclass(frozen=True)
class Answered:
    """What one reviewer's answer gave: each Finding, and each claim that is none."""

    findings: tuple[Finding, ...]
    refused: tuple[NotAFinding, ...]


def read_answer(reply: Reply, inputs: ReviewInputs) -> Answered:
    """Return the Findings a reviewer's reply holds, each claim held to `inputs`.

    Raises:
        AnswerInvalidError: the answer is no JSON object of its class's definition.
    """
    review = reply.review_class
    source = f"the {review} reviewer's answer"
    document = json_answer(reply.text, Definition(SCHEMA, review.value), source)
    items: list[dict[str, Any]]
    if review is ReviewClass.DISPOSITION:
        items = document["dispositions"]
        numbered = {candidate.number: candidate for candidate in inputs.candidates[review]}
        found = _disposed(items, numbered, reply.reviewer)
    else:
        items = document["findings"]
        found = [_claimed(item, reply, inputs) for item in items]
    return Answered(
        tuple(f for f in found if isinstance(f, Finding)),
        tuple(
            NotAFinding(review, json.dumps(item, sort_keys=True, ensure_ascii=False), why)
            for item, why in zip(items, found, strict=True)
            if isinstance(why, str)
        ),
    )


def _claimed(item: dict[str, Any], reply: Reply, inputs: ReviewInputs) -> Finding | str:
    """Return the Finding a rule or defect claim makes, or why the inputs do not bear it out."""
    review = reply.review_class
    file, line, row = item["file"], item["line"], item["row"]
    if inputs.diff.citing(file, line) is None:
        return f"{file}:{line} is no line the diff shows"
    if row not in inputs.rows(review):
        return f"{row} is no rule this review offered the {review} class"
    quote = item.get("quote", "")
    if review is ReviewClass.COMPLIANCE and not _quotes(quote, inputs.quotable(review, row)):
        return f"the quote is not {row}'s own words"
    proof = item.get("proof", "")
    return Finding(review, row, file, line, item["claim"], reply.reviewer, quote, proof)


def _quotes(quote: str, texts: Sequence[str]) -> bool:
    return any(holds_quote(text, quote) for text in texts)


def _disposed(
    items: Sequence[dict[str, Any]], numbered: Mapping[int, Candidate], reviewer: str
) -> list[Finding | str]:
    """Return the Finding each disposition makes, or why it is none, in the answer's order."""
    found: list[Finding | str] = []
    seen: set[int] = set()
    for item in items:
        number = item["candidate"]
        candidate = numbered.get(number)
        if candidate is None:
            found.append(f"candidate {number} is not one this review numbered")
        elif number in seen:
            found.append(f"candidate {number} is disposed twice")
        else:
            seen.add(number)
            found.append(_disposition(item, candidate, reviewer))
    return found


def _disposition(item: dict[str, Any], candidate: Candidate, reviewer: str) -> Finding | str:
    named = next((d for d in candidate.dispositions if d.name == item["disposition"]), None)
    if named is None:
        names = ", ".join(repr(d.name) for d in candidate.dispositions)
        return f"{item['disposition']!r} is not one of {candidate.hit.row}'s: {names}"
    hit = candidate.hit
    claim = f"{named.name}: {item['reason']}"
    return Finding(
        ReviewClass.DISPOSITION,
        hit.row,
        hit.path,
        None,
        claim,
        reviewer,
        candidate=candidate,
        proposal=named,
    )


def read_verdict(text: str, review: ReviewClass) -> tuple[Verdict, str]:
    """Return the verdict and proof a Verifier of a `review` Finding answered.

    Raises:
        AnswerInvalidError: the answer is no verdict object; the message names the class.
    """
    source = f"the {review} Verifier's answer"
    document = json_answer(text, Definition(SCHEMA, VERDICT), source)
    return Verdict(document["verdict"]), document["proof"]
