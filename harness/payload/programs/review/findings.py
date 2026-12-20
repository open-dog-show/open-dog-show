"""A Finding (ADR-0030, ADR-0032): a claim about the Diff that clears the bar, and what it became.

A rule-compliance Finding quotes a rule a line of the Diff breaks; a
definite-defect Finding names the row it breaks and the input or
interleaving that shows it; a disposition Finding gives one script-fed hit
one of its named dispositions. Each is checked by a Verifier, whose verdict
it carries once checked: proved, the Finding stands; disproved or unproven,
it falls, recorded and never shown to the fixing agent; or left to the human
where no model may verify it. One that stands and asks for work, any rule or
defect Finding and a disposition that does not settle its hit, fails the
review's Claim.

Its Failure identity is its class, its row, its file and the symbol
enclosing its line, so a Finding reported again after a fix is the next
attempt on the same identity, whatever lines the fix moved; it is never the
hunk fingerprint, which stays the Suppression key: an entry keying its row,
its file and the fingerprint of the lines it cites suppresses it.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from payload.programs.suppression_list import KeyedEntry, fingerprint

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.judgement_set.model import ReviewClass
    from payload.programs.review.diff import ReviewDiff
    from payload.programs.review.dispositions import NamedDisposition
    from payload.programs.review.inputs import Candidate


class Verdict(StrEnum):
    """What the Verifier found of a Finding, or that the human verifies it."""

    PROVED = "proved"
    DISPROVED = "disproved"
    UNPROVEN = "unproven"
    TO_THE_HUMAN = "to the human"

    @property
    def stands(self) -> bool:
        """Whether a Finding with this verdict stands: proved, or the human's to verify."""
        return self in {Verdict.PROVED, Verdict.TO_THE_HUMAN}


@dataclass(frozen=True)
class Finding:
    """One reviewer's claim, as its answer gave it and the inputs held it to.

    `line` is the line of the tip's file it names, None for a disposition of a
    hit, which names its hunk instead. `quote` is the rule text a compliance
    Finding quotes, `proof` the input or interleaving a defect Finding names,
    and `candidate` and `proposal` the hit a disposition Finding disposes and
    the disposition it gives.
    """

    review_class: ReviewClass
    row: str
    file: str
    line: int | None
    claim: str
    reviewer: str
    quote: str = ""
    proof: str = ""
    candidate: Candidate | None = None
    proposal: NamedDisposition | None = None

    @property
    def key(self) -> tuple[str, int, int, str]:
        """Return what two copies of one Finding share: its file, line, hit and row.

        A rule or defect Finding has no hit, a disposition no line; 0 stands for either.
        """
        hit = 0 if self.candidate is None else self.candidate.number
        return (self.file, self.line or 0, hit, self.row)

    @property
    def asks_for_work(self) -> bool:
        """Whether the Finding, once it stands, needs a change: all but a settling disposition."""
        return self.proposal is None or not self.proposal.settles


@dataclass(frozen=True)
class Verified:
    """A Finding with the Verifier's verdict, the proof it named, and who judged."""

    finding: Finding
    verdict: Verdict
    proof: str
    judge: str

    @property
    def fails(self) -> bool:
        """Whether the Finding fails the review's Claim: it stands and asks for work."""
        return self.verdict.stands and self.finding.asks_for_work


def deduplicated(findings: Sequence[Finding]) -> tuple[Finding, ...]:
    """Return each Finding once by its location and row, the first copy kept, in order."""
    kept: dict[tuple[str, int, int, str], Finding] = {}
    for finding in findings:
        kept.setdefault(finding.key, finding)
    return tuple(kept.values())


def identity(finding: Finding, symbol: str) -> str:
    """Return the Finding's Failure identity: its class, its row, its file and `symbol`.

    `symbol` is the one enclosing its line, empty where none does.
    """
    parts = (finding.review_class.value, finding.row, finding.file, symbol)
    return " ".join(part for part in parts if part)


def cited_lines(finding: Finding, diff: ReviewDiff) -> str:
    """Return the lines a Finding cites, as the tip holds them: its hunk's, or its hit's own.

    Their fingerprint keys a suppression of the Finding; empty for a line no hunk holds.
    """
    if finding.candidate is not None:
        return finding.candidate.hit.hunk
    hunk = None if finding.line is None else diff.citing(finding.file, finding.line)
    return "" if hunk is None else "\n".join(hunk.new_side)


def suppression_key(finding: Finding, diff: ReviewDiff) -> KeyedEntry:
    """Return the Suppression-list key that suppresses the Finding: its row, file and hunk."""
    return KeyedEntry(finding.row, finding.file, fingerprint(cited_lines(finding, diff)))
