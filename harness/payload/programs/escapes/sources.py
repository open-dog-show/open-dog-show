"""Four of the five Escape sources (HAR-SELF-01, ADR-0034, ADR-0044), each found by a program.

- The Spec review's pass: a hit whose file a Slice ticket's merged diff holds
  is an Escape of that ticket, attributed by the location. It runs at the
  Spec's close, so it is always inside its window.
- The repair of a red Journey on main: a merged pull request that closes a
  repair ticket is an Escape of each ticket merged in the thirty days before
  it whose Fill files its diff touches, attributed by the repair.
- The `escape` label: an issue the human labels names the merged pull
  request it escaped from, and is an Escape of each ticket that pull request
  closes, when the label lands within thirty days of its merge.
- The Feature review: a departure disposed as a defect in a filled region
  names its repair's pull request after its disposition, `#N`; once the
  Findings issue has closed, the Spec's close, the repair is an Escape of each
  Slice ticket of the Spec whose Fill files its diff touches.

The Copilot thread reader asks the Verifier (`threads.py`). Each source
reads the tracker and main's history first, then attributes from what it
read alone, and returns the Escapes it attributes, their flags not yet set,
and what it said of anything it could not attribute.
"""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.escapes.escape import (
    Escape,
    Source,
    by_location,
    by_number,
    by_repair,
    inside_window,
)
from payload.programs.escapes.reading import Attributed, merge_changed, merged_ticket
from payload.programs.gates.journey import ROW as JOURNEY_ROW
from payload.programs.runner.repair import red_journey
from payload.programs.scoreboard import UNKNOWN
from payload.programs.slice_tickets.ticket import named_slice
from payload.programs.spec_review.findings_issue import (
    DEPARTURE,
    DEPARTURE_DISPOSITIONS,
    disposition_of,
    is_findings_issue,
    items,
    reviewed_spec,
)

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from payload.programs.escapes.escape import Merged
    from payload.programs.github import GitHub, Issue, PullRequest
    from payload.programs.spec_review.findings_issue import Item, Raised

ESCAPE_LABEL = "escape"
LABELED = "labeled"
BY_LOCATION = "the location"
BY_REPAIR = "the repair's diff"
BY_LABEL = "the human's label"
FILLED = DEPARTURE_DISPOSITIONS[0]
# A pull request an issue names: by its link, or by its number.
PULL_LINK = re.compile(r"/pull/(\d+)\b")
NUMBER = re.compile(r"(?<![\w/])#(\d+)\b")


@dataclass(frozen=True)
class Found:
    """What a source found: each Escape attributed, and why anything else was not."""

    attributed: tuple[Attributed, ...] = ()
    said: tuple[str, ...] = ()


def merged_of(home: Path, github: GitHub, issues: Sequence[Issue]) -> tuple[Merged, ...]:
    """Return each issue that merged, as merged."""
    return tuple(
        merged for issue in issues if (merged := merged_ticket(home, github, issue)) is not None
    )


def of_spec_review(
    merged: Sequence[Merged], hits: Sequence[Raised], commit: str
) -> tuple[Attributed, ...]:
    """Return an Escape per hit and per merged Slice ticket whose diff holds the hit's file."""
    tickets = by_number(merged)
    return tuple(
        Attributed(
            Escape(
                ticket=number,
                source=Source.SPEC_REVIEW,
                row=hit.row,
                carrier=hit.carrier or hit.row,
                file=hit.file,
                line=None,
                attributor=BY_LOCATION,
                found_at=commit,
            ),
            tickets[number],
        )
        for hit in hits
        for number in by_location(hit.file, merged)
    )


@dataclass(frozen=True)
class Repair:
    """A merged repair: the paths its merge changed, its source, the row it repairs, its merge."""

    changed: frozenset[str]
    source: Source
    row: str
    merge_commit: str


def repaired(repair: Repair, merged: Sequence[Merged]) -> tuple[Attributed, ...]:
    """Return an Escape per merged ticket whose Fill files the repair touches.

    The Escape is at the first Fill file it touches; the Gate or class that
    should have caught it is unknown, since a repair names none.
    """
    tickets = by_number(merged)
    return tuple(
        Attributed(
            Escape(
                ticket=number,
                source=repair.source,
                row=repair.row,
                carrier=UNKNOWN,
                file=fill,
                line=None,
                attributor=BY_REPAIR,
                found_at=repair.merge_commit,
            ),
            tickets[number],
        )
        for number, fill in by_repair(repair.changed, merged)
    )


def is_repair(github: GitHub, pull: PullRequest) -> bool:
    """Whether the pull request closes a repair ticket, as a red Journey's title names it."""
    return any(red_journey(github.read_issue(ticket).title) is not None for ticket in pull.tickets)


def of_repair(home: Path, github: GitHub, pull: PullRequest) -> Found:
    """Return an Escape per ticket merged in the window whose Fill files the repair touches."""
    if not pull.merge_commit or not is_repair(github, pull):
        return Found(said=(f"#{pull.number} merged no repair of a red Journey on main",))
    earlier = [
        other
        for other in github.merged_into_main()
        if other.number != pull.number and inside_window(other.merged_at, pull.merged_at)
    ]
    numbers = sorted({ticket for other in earlier for ticket in other.tickets})
    issues = [github.read_issue(number) for number in numbers]
    slices = [issue for issue in issues if named_slice(issue.body) is not None]
    merged = [
        ticket
        for ticket in merged_of(home, github, slices)
        if inside_window(ticket.merged_at, pull.merged_at)
    ]
    changed = merge_changed(home, pull.merge_commit)
    repair = Repair(changed, Source.RED_ON_MAIN, JOURNEY_ROW, pull.merge_commit)
    return Found(repaired(repair, merged))


def named_pulls(text: str, merged: Sequence[PullRequest]) -> tuple[PullRequest, ...]:
    """Return each merged pull request the text names, by its link or its number, in order."""
    named = {int(n) for n in (*PULL_LINK.findall(text), *NUMBER.findall(text))}
    return tuple(pull for pull in merged if pull.number in named)


def labelled_at(github: GitHub, issue: int) -> str | None:
    """Return when the issue was last labelled `escape`, or None when it never was."""
    stamps = [
        event.at
        for event in github.events(issue)
        if event.kind == LABELED and event.label == ESCAPE_LABEL
    ]
    return stamps[-1] if stamps else None


def issue_place(number: int) -> str:
    """Return where an Escape of the `escape` label is: the labelled issue, `#N`.

    The label names a pull request, not a file or line, so the Escape record's
    `file` holds the issue that reported it, the one place the source knows.
    """
    return f"#{number}"


def of_label(home: Path, github: GitHub, number: int) -> Found:
    """Return an Escape per ticket of each pull request the labelled issue names, in its window."""
    at = labelled_at(github, number)
    if at is None or ESCAPE_LABEL not in github.labels(number):
        return Found(said=(f"#{number} is not labelled {ESCAPE_LABEL}",))
    issue = github.read_issue(number)
    pulls = named_pulls(f"{issue.title}\n{issue.body}", github.merged_into_main())
    if not pulls:
        return Found(said=(f"#{number} names no merged pull request, so no ticket is attributed",))
    found, said = [], []
    for pull in pulls:
        if not inside_window(pull.merged_at, at):
            said.append(f"#{pull.number} merged more than thirty days before #{number}'s label")
            continue
        tickets = [github.read_issue(ticket) for ticket in pull.tickets]
        for merged in merged_of(home, github, tickets):
            escape = Escape(
                ticket=merged.ticket,
                source=Source.ESCAPE_LABEL,
                row=UNKNOWN,
                carrier=UNKNOWN,
                file=issue_place(number),
                line=None,
                attributor=BY_LABEL,
                found_at=git.head(home),
            )
            found.append(Attributed(escape, merged))
    return Found(tuple(found), tuple(said))


def departed(findings: Issue) -> tuple[Item, ...] | str:
    """Return the departures disposed as a defect in a filled region, or why none is attributed.

    Only a Findings issue closed as completed, the Spec's close, has its departures attributed.
    """
    if not is_findings_issue(findings.body) or reviewed_spec(findings.body) is None:
        return f"#{findings.number} is no Findings issue"
    if not findings.closed or findings.not_planned:
        return f"#{findings.number} is not closed as completed"
    return tuple(
        item
        for item in items(findings.body)
        if item.row == DEPARTURE and disposition_of(item) == FILLED
    )


def spec_slices(home: Path, github: GitHub, findings: Issue) -> tuple[Merged, ...]:
    """Return each Slice ticket of the Spec the Findings issue reviews, as merged."""
    spec = reviewed_spec(findings.body)
    subs = [] if spec is None else github.sub_issues(spec)
    return merged_of(home, github, [sub for sub in subs if named_slice(sub.body) is not None])


def of_departures(home: Path, github: GitHub, findings: Issue) -> Found:
    """Return an Escape per Slice ticket of the Spec whose Fill files a departure's repair touches.

    Only a Findings issue closed as completed, the Spec's close, has its departures attributed.
    """
    defects = departed(findings)
    if isinstance(defects, str):
        return Found(said=(defects,))
    merged = spec_slices(home, github, findings)
    every = github.merged_into_main()
    found: list[Attributed] = []
    said: list[str] = []
    for item in defects:
        repairs = named_pulls(item.disposition, every)
        if not repairs:
            said.append(f"F{item.number} names no merged repair pull request after its disposition")
        for pull in repairs:
            changed = merge_changed(home, pull.merge_commit)
            repair = Repair(changed, Source.FEATURE_REVIEW, DEPARTURE, pull.merge_commit)
            found += repaired(repair, merged)
    return Found(tuple(found), tuple(said))
