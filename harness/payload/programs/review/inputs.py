"""What a Ticket review's prompts are assembled from (ADR-0030), as values read once.

The assembler renders every prompt from these alone, so the same inputs give
the same prompts: the Diff, the quotable Rule lines per Review class, the
glossary terms the Diff uses, the Candidate sets per class, and what the
change is meant to do, the Slices' Rules and Scenarios in a stormed context
or the ticket's text in a Legacy one, with the contract of each Fill file the
Diff touches (ADR-0083). A Candidate set's hit goes to the class
its row names: a harness signal's hit, a Survivor or a Scenario-literal flag,
to the disposition class with its kind's named dispositions; a catalogue
rule's candidate to the class its placement names for the context kind, and
to none when it names none, since another rung carries the row there, as a
Rule line of such a row enters no prompt (`rule_lines.py`); a target's own
row's candidate to rule compliance.
"""

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.judgement_set.model import HARNESS_PREFIX, ContextKind, ReviewClass
from payload.programs.review.dispositions import dispositions_of
from payload.programs.review.glossary import GLOSSARY_ROW

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from payload.programs.gates.hit import Hit
    from payload.programs.judgement_set.model import CatalogueRow
    from payload.programs.review.contracts import FillContract
    from payload.programs.review.diff import ReviewDiff
    from payload.programs.review.dispositions import NamedDisposition
    from payload.programs.review.glossary import Term
    from payload.programs.review.rule_lines import QuotableLine


@dataclass(frozen=True)
class SliceText:
    """One Slice's file as the tip holds it: its path from the home, and its text."""

    path: str
    text: str


@dataclass(frozen=True)
class Intent:
    """What the change is for: its Slices' files, or the ticket's text in a Legacy context."""

    kind: ContextKind
    slices: tuple[SliceText, ...] = ()
    ticket: str = ""


@dataclass(frozen=True)
class Candidate:
    """One hit of a Candidate set, numbered within its class, and the dispositions it may get.

    Only a hit for the disposition class has dispositions.
    """

    number: int
    hit: Hit
    dispositions: tuple[NamedDisposition, ...] = ()


def _no_rules() -> Mapping[ReviewClass, tuple[QuotableLine, ...]]:
    return MappingProxyType(dict.fromkeys(ReviewClass, ()))


def _no_candidates() -> Mapping[ReviewClass, tuple[Candidate, ...]]:
    return MappingProxyType(dict.fromkeys(ReviewClass, ()))


@dataclass(frozen=True)
class ReviewInputs:
    """Everything a Ticket review's prompts hold, by Review class where a class has its own."""

    context: str
    diff: ReviewDiff
    intent: Intent
    rules: Mapping[ReviewClass, tuple[QuotableLine, ...]] = field(default_factory=_no_rules)
    glossary: tuple[Term, ...] = ()
    candidates: Mapping[ReviewClass, tuple[Candidate, ...]] = field(default_factory=_no_candidates)
    contracts: tuple[FillContract, ...] = ()

    def contract_of(self, path: str) -> tuple[FillContract, ...]:
        """Return the contract of the Fill file at `path`, alone, or none when it has none."""
        return tuple(found for found in self.contracts if found.fill == path)

    def quotable(self, review: ReviewClass, row: str) -> tuple[str, ...]:
        """Return the texts a Finding of `review` on `row` may quote: its lines, and the glossary.

        The glossary's entries are quotable for the glossary's row in rule compliance.
        """
        texts = [line.text for line in self.rules[review] if line.row == row]
        if review is ReviewClass.COMPLIANCE and row == GLOSSARY_ROW:
            texts += [term.entry for term in self.glossary]
        return tuple(texts)

    def rows(self, review: ReviewClass) -> tuple[str, ...]:
        """Return the rows a Finding of `review` may cite, in the prompt's order."""
        found = [line.row for line in self.rules[review]]
        if review is ReviewClass.COMPLIANCE and self.glossary:
            found.append(GLOSSARY_ROW)
        found += [c.hit.row for c in self.candidates[review]]
        return tuple(dict.fromkeys(found))


def candidate_class(
    row: str, catalogue: Mapping[str, CatalogueRow], kind: ContextKind
) -> ReviewClass | None:
    """Return the Review class that judges a Candidate set's hit on `row` in a context of `kind`.

    None for a catalogue row no class judges in that kind: another rung carries it there.
    """
    if row.startswith(HARNESS_PREFIX):
        return ReviewClass.DISPOSITION
    found = catalogue.get(row)
    return ReviewClass.COMPLIANCE if found is None else found.review_class_in(kind)


def candidates_by_class(
    hits: Sequence[Hit], catalogue: Mapping[str, CatalogueRow], kind: ContextKind
) -> Mapping[ReviewClass, tuple[Candidate, ...]]:
    """Return each class's Candidate set, numbered from 1 in the hits' order.

    A hit on a row no class judges in the context kind enters no Candidate set.

    Raises:
        DispositionError: a hit for the disposition class is of a kind that names no dispositions.
    """
    routed: dict[ReviewClass, list[Candidate]] = {review: [] for review in ReviewClass}
    for hit in hits:
        review = candidate_class(hit.row, catalogue, kind)
        if review is None:
            continue
        named = dispositions_of(hit.row) if review is ReviewClass.DISPOSITION else ()
        routed[review].append(Candidate(len(routed[review]) + 1, hit, named))
    return MappingProxyType({review: tuple(found) for review, found in routed.items()})


def holds_quote(text: str, quote: str) -> bool:
    """Whether `quote`, spacing and enclosing quotes aside, is part of `text`; never when empty."""
    said = " ".join(quote.strip().strip("\"'`").split())
    return bool(said) and said in " ".join(text.split())
