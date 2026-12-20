"""The Review sheet (HAR-CLOSE-02, ADR-0044): what the human has in hand at a Feature review.

A program with no Holes and no model call posts it on the Spec's Findings
issue once the review is due and regenerates it in place as debriefs land
and entries are decided. It carries the feature's Rules by category as a
checklist, the journeys that cross the feature, each runnable, waiting for
the features it still needs or naming those outside the effort, for the
human to check, the Findings issue's items and their
dispositions so far, the Slice budget count and the proposed Feature entries
open on the Effort ticket; for a standalone Feature ticket it says there is
no budget and no entry. A box the human ticked stays ticked when the sheet is
regenerated, so the checklist keeps its place in the review.
"""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.context_model import RuleCategory
from payload.programs.spec_review.findings_issue import disposition_of

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.feature_review.budget import SliceCount
    from payload.programs.feature_review.entries import Entry
    from payload.programs.spec_review.findings_issue import Item

MARKER = "<!-- harness:review-sheet spec=#{spec} -->"
TICKED = re.compile(r"- \[[xX]\] (?P<rule>.+)")
COMMANDS = "`payload.programs.feature_review.program`"


@dataclass(frozen=True)
class SheetRule:
    """One Rule of the feature: the Slice it sits under, its name and its category."""

    slice_: str
    name: str
    category: RuleCategory

    @property
    def key(self) -> str:
        """Return the checklist line's text, which names the Rule within its Slice."""
        return f"{self.slice_}: {self.name}"


@dataclass(frozen=True)
class SheetJourney:
    """One journey that crosses the feature; with neither list, it is runnable.

    `waiting_for` are the effort's features it crosses that have not shipped;
    `outside` those of no Feature ticket in the effort, whose state is unread.
    """

    name: str
    waiting_for: tuple[str, ...]
    outside: tuple[str, ...] = ()


@dataclass(frozen=True)
class Effort:
    """The Effort ticket's half of the sheet: its number, the Slice count and the open entries."""

    number: int
    count: SliceCount
    entries: tuple[Entry, ...]


@dataclass(frozen=True)
class Sheet:
    """Everything the Review sheet shows of one Spec; `effort` None for a standalone feature."""

    spec: int
    feature: str
    rules: tuple[SheetRule, ...]
    journeys: tuple[SheetJourney, ...]
    findings: tuple[Item, ...]
    effort: Effort | None


def marker(spec: int) -> str:
    """Return the line that opens the Spec's Review sheet, by which it is found again."""
    return MARKER.format(spec=spec)


def ticked(comment: str) -> frozenset[str]:
    """Return the Rules a posted sheet's checklist has ticked, by their line's text."""
    lines = comment.replace("\r\n", "\n").split("\n")
    return frozenset(
        matched["rule"].strip() for line in lines if (matched := TICKED.fullmatch(line.strip()))
    )


def render(sheet: Sheet, kept: frozenset[str]) -> str:
    """Return the Review sheet as a comment's body, every Rule in `kept` ticked."""
    blocks = [
        marker(sheet.spec),
        f"## Review sheet: {sheet.feature}",
        (
            "Use the running product with this sheet in hand. Raise a departure from a Rule or "
            f"Scenario with `depart`, a Spec wrong for its user or a missing capability with "
            f"`propose`, and decide each open entry with `decide`, the commands of {COMMANDS}. "
            "Close this issue once every item is disposed."
        ),
        "### Rules",
        *_rules(sheet.rules, kept),
        "### Journeys",
        _journeys(sheet.journeys),
        "### Findings",
        _findings(sheet.findings),
        *_effort(sheet.effort),
    ]
    return "\n\n".join(blocks) + "\n"


def _rules(rules: Sequence[SheetRule], kept: frozenset[str]) -> list[str]:
    if not rules:
        return ["The signed Spec names no Rule."]
    blocks = []
    for category in RuleCategory:
        mine = [rule for rule in rules if rule.category is category]
        if mine:
            lines = "\n".join(f"- [{'x' if r.key in kept else ' '}] {r.key}" for r in mine)
            blocks += [f"#### {category}", lines]
    return blocks


def _journeys(journeys: Sequence[SheetJourney]) -> str:
    if not journeys:
        return "No journey crosses this feature, so the review covers the Rules alone."
    lines = [f"- {journey.name}: {_journey_state(journey)}" for journey in journeys]
    if all(journey.waiting_for for journey in journeys):
        lines.append("\nNone is runnable yet, so the review covers the Rules alone.")
    return "\n".join(lines)


def _journey_state(journey: SheetJourney) -> str:
    said = []
    if journey.waiting_for:
        said.append(f"waits for {', '.join(journey.waiting_for)}")
    if journey.outside:
        one = len(journey.outside) == 1
        said.append(
            f"{', '.join(journey.outside)} not in this effort, so check yourself that "
            + ("it has shipped" if one else "they have shipped")
        )
    return "; ".join(said) or "runnable"


def _findings(findings: Sequence[Item]) -> str:
    if not findings:
        return "None raised."
    return "\n".join(
        f"- F{item.number} `{item.row}` `{item.file}`: {_state(item)}" for item in findings
    )


def _state(item: Item) -> str:
    named = disposition_of(item)
    return "awaits a disposition" if named is None else f"disposed `{named.name}`"


def _effort(effort: Effort | None) -> list[str]:
    if effort is None:
        return [
            "### Slice budget",
            "A standalone Feature ticket: no Effort ticket, so no budget and no entries.",
        ]
    count = effort.count
    budget = "the appetite states no Slice count" if count.budget is None else f"{count.budget}"
    left = "" if count.left is None else f"\n- Left in the budget: {count.left}"
    lines = (
        f"- Budget: {budget}\n- Shipped: {count.shipped}\n"
        f"- Signed but not shipped: {count.signed}{left}\n"
        f"- Feature tickets not yet stormed: {count.unstormed}"
    )
    entries = "\n".join(f"- E{entry.number} {entry.described}" for entry in effort.entries)
    return [
        "### Slice budget",
        lines,
        f"### Proposed Feature entries on #{effort.number}",
        entries or "None open.",
    ]
