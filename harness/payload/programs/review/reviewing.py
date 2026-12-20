"""The Ticket review's model step (ADR-0030, ADR-0047): each class asked, each Finding verified.

Each class with a prompt is asked headless on its reviewer's Model
assignment; an answer that cannot be read is asked once more with why, and a
second one fails the review, since a class that did not answer reviewed
nothing. The classes' Findings are deduplicated by location and row, the
first class's copy kept. One a live Suppression-list entry keys, by its row,
file and hunk fingerprint, is set aside unverified, since the human has
already disposed of it; each other is verified by its class's Verifier on its
own assignment, fresh, with the Finding's prompt alone. A Verifier's answer
that cannot be read leaves the Finding unproven, and a Finding no proof
holds is dropped: no proof, no Finding. Where the human takes a class's
Verifier role, its Findings stand for the human to verify. No reviewer or
Verifier runs on the implementing model, and no Verifier on its class's
reviewer's, which `ReviewModels` refuses before any call is made.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.headless.answer import AnswerInvalidError
from payload.programs.headless.step import ask
from payload.programs.judgement_set.model import ReviewClass
from payload.programs.model_assignment import HUMAN
from payload.programs.review.answers import Reply, read_answer, read_verdict
from payload.programs.review.findings import Verdict, Verified, deduplicated, suppression_key
from payload.programs.review.prompts import assemble, retry_prompt, verifier_prompt
from payload.programs.suppression_list import EMPTY

if TYPE_CHECKING:
    from collections.abc import Mapping

    from payload.programs.headless.claude import Headless
    from payload.programs.review.answers import Answered, NotAFinding
    from payload.programs.review.findings import Finding
    from payload.programs.review.inputs import Candidate, ReviewInputs
    from payload.programs.suppression_list import SuppressionList


class ModelConflictError(Exception):
    """A reviewer or Verifier is assigned a model it may not run on (ADR-0047); names both."""


class ReviewFailedError(Exception):
    """A class's reviewer gave no answer that could be read, twice; names the class and why."""


@dataclass(frozen=True)
class ClassModels:
    """One class's reviewer model and its Verifier's, None where the human verifies."""

    reviewer: str
    verifier: str | None


@dataclass(frozen=True)
class ReviewModels:
    """Each class's models, and the model the implement run ran on, which none of them may be."""

    classes: Mapping[ReviewClass, ClassModels]
    implementing: str

    def __post_init__(self) -> None:
        """Refuse a Verifier on its reviewer's model, or any role on the implementing model."""
        for review, models in sorted(self.classes.items()):
            if models.verifier == models.reviewer:
                msg = f"the {review} Verifier is assigned {models.reviewer}, its reviewer's model"
                raise ModelConflictError(msg)
            for role, model in (("reviewer", models.reviewer), ("Verifier", models.verifier)):
                if model == self.implementing:
                    msg = f"the {review} {role} is assigned {model}, the implementing model"
                    raise ModelConflictError(msg)


@dataclass(frozen=True)
class Asked:
    """One class asked: its prompt, and what its answer gave."""

    review_class: ReviewClass
    prompt: str
    answered: Answered


@dataclass(frozen=True)
class Review:
    """What the review did: each class asked, each skipped and why, and every Finding verified.

    `suppressed` holds each Finding a live Suppression-list entry suppressed, unverified.
    """

    asked: tuple[Asked, ...]
    skipped: tuple[tuple[ReviewClass, str], ...]
    verified: tuple[Verified, ...]
    suppressed: tuple[Finding, ...] = ()

    @property
    def standing(self) -> tuple[Verified, ...]:
        """Return each Finding that stands, proved or the human's to verify."""
        return tuple(v for v in self.verified if v.verdict.stands)

    @property
    def dropped(self) -> tuple[Verified, ...]:
        """Return each Finding that fell, disproved or unproven: recorded, never shown."""
        return tuple(v for v in self.verified if not v.verdict.stands)

    @property
    def refused(self) -> tuple[NotAFinding, ...]:
        """Return each claim a reviewer made that the inputs did not bear out."""
        return tuple(r for asked in self.asked for r in asked.answered.refused)

    @property
    def fails(self) -> bool:
        """Whether the review's Claim fails: a Finding stands that asks for work."""
        return any(v.fails for v in self.verified)

    def undisposed(self, inputs: ReviewInputs) -> tuple[Candidate, ...]:
        """Return each disposition candidate that no standing disposition disposes."""
        disposed = {v.finding.candidate for v in self.standing if v.finding.candidate}
        candidates = inputs.candidates[ReviewClass.DISPOSITION]
        return tuple(candidate for candidate in candidates if candidate not in disposed)


@dataclass(frozen=True)
class Reviewer:
    """The model step over one review's inputs: the headless port, its models, the live entries.

    `suppression` is the Suppression list the review reads at the Diff's base.
    """

    inputs: ReviewInputs
    headless: Headless
    models: ReviewModels
    suppression: SuppressionList = EMPTY

    def review(self) -> Review:
        """Ask each class with a prompt, then verify each Finding no live entry suppresses, once.

        Raises:
            ModelUnavailableError: a reviewer's or a Verifier's model did not answer.
            StepFailedError: a call failed for another reason.
            ReviewFailedError: a reviewer's answer could not be read, twice.
        """
        assembly = assemble(self.inputs)
        asked = tuple(self._ask(review, prompt) for review, prompt in assembly.prompts)
        found = deduplicated([f for one in asked for f in one.answered.findings])
        suppressed = tuple(f for f in found if self._suppressed(f))
        kept = [f for f in found if f not in suppressed]
        verified = tuple(self._verify(f) for f in kept)
        return Review(asked, assembly.skipped, verified, suppressed)

    def _suppressed(self, finding: Finding) -> bool:
        """Whether a live Suppression-list entry keys the Finding's row, file and hunk."""
        return self.suppression.holds(suppression_key(finding, self.inputs.diff))

    def _ask(self, review: ReviewClass, prompt: str) -> Asked:
        """Ask the class's reviewer once, and once more with why if its answer cannot be read."""
        model = self.models.classes[review].reviewer
        text = ask(self.headless, model, prompt).text
        try:
            return Asked(review, prompt, read_answer(Reply(review, model, text), self.inputs))
        except AnswerInvalidError as invalid:
            again = ask(self.headless, model, retry_prompt(prompt, text, str(invalid))).text
        try:
            return Asked(review, prompt, read_answer(Reply(review, model, again), self.inputs))
        except AnswerInvalidError as invalid:
            msg = f"the {review} reviewer's answer could not be read, asked twice: {invalid}"
            raise ReviewFailedError(msg) from invalid

    def _verify(self, finding: Finding) -> Verified:
        """Return the Finding with its Verifier's verdict, or standing for the human to verify."""
        verifier = self.models.classes[finding.review_class].verifier
        if verifier is None:
            return Verified(finding, Verdict.TO_THE_HUMAN, "", HUMAN)
        text = ask(self.headless, verifier, verifier_prompt(finding, self.inputs)).text
        try:
            verdict, proof = read_verdict(text, finding.review_class)
        except AnswerInvalidError as invalid:
            return Verified(finding, Verdict.UNPROVEN, f"no readable verdict: {invalid}", verifier)
        return Verified(finding, verdict, proof, verifier)
