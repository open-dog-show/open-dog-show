"""The Touchpoint events (ADR-0034): each human act the pipeline sees, stamped by the tracker.

A Touchpoint is one timestamped human act, written to the Scoreboard by the
program or workflow that sees it, never minutes a human reports. Its `at` is
when the act happened, and `waiting_since` when the human-destined event it
answers was raised, so the nightly roll-up (#175) is to read waiting-on-human
time as the span between them; an act that answers no such event, a Stop
routed or a comment, waits on nothing. Both are the tracker's stamps, in UTC,
never the program's clock. A Touchpoint is one record per act, keyed by its
kind and the act it is, the comment, issue, pull request, event or Hole, so a
program that sees it again rewrites it; it lists every ticket it bears on.

Builders here take what the observer read and return the Touchpoint it saw:

- the tracker-event workflow, as each act happens, and the review job for
  the Handovers it posts, which raise no event: a Handover posted is a Stop
  routed; a `stopped:` label taken off a ticket a Stop reopened, waiting
  since the Handover before it; a comment a person wrote, on an issue or a
  pull request, and each review or review comment, is a comment, never one
  a bot or a program posted;
- spec-done: each close of a Spec's own Findings issue, red or done, waiting
  since the issue was last put to the human, its opening or a reopen;
- the Slice-ticket job: a Translation pull request merged is a Translation
  approved, and each Hole of it no model confirmed, the human's check at
  approval, a Hole approved, both waiting since the pull request opened;
- the Spec projection on a storm's merge: each Hot spot ticket it resolved,
  closed as decided, waiting since it opened.

An act whose stamp the tracker did not give is left out, never written with
another time.
"""

import hashlib
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from payload.programs.github import Comment
from payload.programs.runner.handover import handover_kind, is_stopped_label
from payload.programs.scoreboard import Kind, Record

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from payload.programs.github import Issue, IssueEvent, PullRequest

STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
# The first line of a comment a program posts under a person's login, which is no comment of theirs.
PROGRAM_MARK = "<!-- harness "
DIGEST = 16


class TouchpointKind(StrEnum):
    """The human acts a Touchpoint records (ADR-0034, ADR-0045)."""

    HOT_SPOT_DECIDED = "hot spot decided"
    HOLE_APPROVED = "hole approved"
    TRANSLATION_APPROVED = "translation approved"
    STOP_ROUTED = "stop routed"
    STOP_REOPENED = "stop reopened"
    FINDING_OVERTURNED = "finding overturned"
    SUPPRESSION_APPROVED = "suppression approved"
    COMMENT = "comment"
    FINDINGS_ISSUE_CLOSED = "findings issue closed"
    REVERT_DECIDED = "revert decided"
    IMPROVEMENT_PROPOSAL_PICKED = "improvement proposal picked"
    SELF_IMPROVEMENT_MERGED = "self-improvement merged"
    EVAL_CASE_RETIRED = "eval case retired"


class Source(StrEnum):
    """Where a comment is said, each its own run of ids: an issue's, a review, a review's line."""

    COMMENT = "comment"
    REVIEW = "review"
    REVIEW_COMMENT = "review-comment"


@dataclass(frozen=True)
class Touchpoint:
    """One human act: its kind, the act it is, when, its tickets, what it was on, and since when.

    `act` names the act within its kind, a comment's id or an issue's number;
    `tickets` are those it bears on, none for an act on no ticket;
    `waiting_since` is None for an act that answers no human-destined event.
    """

    kind: TouchpointKind
    act: str
    at: str
    tickets: tuple[int, ...]
    subject: str
    waiting_since: str | None = None


@dataclass(frozen=True)
class Said:
    """A comment, a review or a review comment as its event gives it.

    `bot` holds when the tracker names its author a bot account.
    """

    source: Source
    id: int
    at: str
    body: str
    bot: bool


@dataclass(frozen=True)
class ApprovedHole:
    """A Hole the human checked at a Translation's approval: its key, and what it is, named."""

    key: str
    subject: str


def program_mark(program: str) -> str:
    """Return the first line a program's comment under a person's login carries."""
    return f"{PROGRAM_MARK}{program} -->"


def records(touchpoints: Iterable[Touchpoint]) -> list[Record]:
    """Return each Touchpoint's record by key, sorted; an act the tracker did not stamp is left out.

    A `waiting_since` the tracker did not stamp waits on nothing.
    """
    found = {
        record.key: record
        for touchpoint in touchpoints
        if STAMP.fullmatch(touchpoint.at)
        for record in (_record(touchpoint),)
    }
    return [found[key] for key in sorted(found)]


def said(posted: Said, tickets: Sequence[int]) -> Touchpoint | None:
    """Return what a comment is: a Handover's Stop routed, a person's comment, or None.

    A comment a bot or a program posted is no human act.
    """
    if posted.source is Source.COMMENT:
        routed = _stop_routed(Comment(posted.id, "", posted.body, posted.at), tickets)
        if routed is not None:
            return routed
    if posted.bot or posted.body.lstrip().startswith(PROGRAM_MARK):
        return None
    act = str(posted.id) if posted.source is Source.COMMENT else f"{posted.source}-{posted.id}"
    return Touchpoint(
        TouchpointKind.COMMENT, act, posted.at, tuple(tickets), f"{posted.source} {posted.id}"
    )


def stops_routed(ticket: int, comments: Sequence[Comment]) -> tuple[Touchpoint, ...]:
    """Return the Stop routed each Handover among the ticket's comments is."""
    return tuple(
        routed for comment in comments if (routed := _stop_routed(comment, (ticket,))) is not None
    )


def stop_reopened(
    ticket: int, taken_off: IssueEvent, handed_over: Sequence[str]
) -> Touchpoint | None:
    """Return the Stop reopened a `stopped:` label taken off the ticket is; None for another label.

    It waits since the last Handover on the ticket at or before it, `handed_over` their stamps.
    """
    if not is_stopped_label(taken_off.label):
        return None
    return Touchpoint(
        TouchpointKind.STOP_REOPENED,
        f"{ticket}-{taken_off.label}-{taken_off.at}".replace(":", ""),
        taken_off.at,
        (ticket,),
        f"#{ticket} {taken_off.label}",
        _last_before(handed_over, taken_off.at),
    )


def findings_closed(findings: Issue, spec: int | None, reopened: Sequence[str]) -> Touchpoint:
    """Return a close of the Findings issue on its Spec, waiting since it was last put to the human.

    That is the last reopen at or before the close, `reopened` their stamps, else its opening.
    """
    return Touchpoint(
        TouchpointKind.FINDINGS_ISSUE_CLOSED,
        f"{findings.number}-{findings.closed_at}".replace(":", ""),
        findings.closed_at,
        () if spec is None else (spec,),
        f"#{findings.number}",
        _last_before(reopened, findings.closed_at) or findings.opened_at,
    )


def translation_approved(
    pull: PullRequest, tickets: Sequence[int], holes: Sequence[ApprovedHole]
) -> tuple[Touchpoint, ...]:
    """Return the Translation's approval and each Hole approved with it, on its Feature tickets."""
    acts = [
        (TouchpointKind.TRANSLATION_APPROVED, str(pull.number), f"#{pull.number}"),
        *(
            (TouchpointKind.HOLE_APPROVED, f"{pull.number}-{_digest(hole.key)}", hole.subject)
            for hole in holes
        ),
    ]
    return tuple(
        Touchpoint(kind, act, pull.merged_at, tuple(tickets), subject, pull.opened_at)
        for kind, act, subject in acts
    )


def hot_spot_decided(feature: int, hot_spot: Issue) -> Touchpoint:
    """Return the Hot spot ticket's decision, on its Feature ticket, waiting since it opened."""
    return Touchpoint(
        TouchpointKind.HOT_SPOT_DECIDED,
        str(hot_spot.number),
        hot_spot.closed_at,
        (feature,),
        f"#{hot_spot.number}",
        hot_spot.opened_at,
    )


def _stop_routed(comment: Comment, tickets: Sequence[int]) -> Touchpoint | None:
    stop = handover_kind(comment.body)
    if stop is None:
        return None
    return Touchpoint(
        TouchpointKind.STOP_ROUTED, str(comment.id), comment.at, tuple(tickets), f"{stop} Stop"
    )


def _record(touchpoint: Touchpoint) -> Record:
    waiting = touchpoint.waiting_since
    return Record(
        Kind.TOUCHPOINT,
        f"{touchpoint.kind.value.replace(' ', '-')}-{touchpoint.act}",
        {
            "touchpoint": touchpoint.kind.value,
            "at": touchpoint.at,
            "tickets": sorted(set(touchpoint.tickets)),
            "subject": touchpoint.subject,
            "waiting_since": waiting if waiting and STAMP.fullmatch(waiting) else None,
        },
    )


def _last_before(stamps: Sequence[str], at: str) -> str | None:
    """Return the latest stamp at or before `at`; the stamps are UTC alike, so they sort as text."""
    earlier = [stamp for stamp in stamps if STAMP.fullmatch(stamp) and stamp <= at]
    return max(earlier) if earlier else None


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:DIGEST]
