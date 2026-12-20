"""A Spec's Definition of done (ADR-0022, ADR-0030, ADR-0032): a state computed, never declared.

A Spec is done while every condition holds at once: every Slice its signed
Spec lists has a Slice ticket and every one closed as completed, as its Slice
pull request's merge closes it, never as not planned; its Findings issue is
open no longer and every item raised there is disposed (HAR-CLOSE-07); and
every journey it names, which it completes or passes through, is green on
main. A journey is read green only on evidence: the latest finished
integration run on main was green, at the commit the Spec review read or one
after it, so every journey the Spec completes had become runnable and ran;
and no repair ticket is open for it or for the whole Journey set. `red` names
each condition that fails; a Spec with none is done.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.runner.red_journeys import JOURNEY_SET
from payload.programs.slice_tickets.ticket import named_slice
from payload.programs.spec_review.findings_issue import is_findings_issue, undisposed

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.github import Issue
    from payload.programs.suppression_list import SuppressionList


@dataclass(frozen=True)
class SliceTicketState:
    """One Slice ticket of a Spec: the Slice it names, its number, and how it stands.

    `closed` is set once it closed, `not_planned` when it closed as not planned.
    """

    slice_: str
    number: int
    closed: bool
    not_planned: bool = False


@dataclass(frozen=True)
class FindingsState:
    """A Spec's Findings issue: its number, whether it closed, and its body."""

    number: int
    closed: bool
    body: str


@dataclass(frozen=True)
class IntegrationRun:
    """The latest finished integration run on main: its commit, and how it stands to the review.

    `green` holds for a run that succeeded; `since_review` while its commit is
    the one the Spec review read or descends from it.
    """

    commit: str
    green: bool
    since_review: bool


@dataclass(frozen=True)
class SpecState:
    """What a Spec's Definition of done is read from, as the tracker holds it.

    `slices` are those the signed Spec lists, `tickets` the Slice tickets
    among the Feature ticket's sub-issues, `findings` its Findings issue or
    None before the Spec review, `suppression` the Suppression list on main,
    `journeys` the journeys the Spec names, `integration` the latest finished
    integration run on main or None before the first, and `red` each journey
    an open repair ticket names red.
    """

    slices: tuple[str, ...]
    tickets: tuple[SliceTicketState, ...]
    findings: FindingsState | None
    suppression: SuppressionList
    journeys: tuple[str, ...]
    integration: IntegrationRun | None
    red: frozenset[str]


def red(state: SpecState) -> tuple[str, ...]:
    """Return each condition of the Definition of done that fails, one line each; none if done."""
    return (
        *slices_red(state.slices, state.tickets),
        *_findings_red(state.findings, state.suppression),
        *_journeys_red(state),
    )


def slice_tickets(subs: Sequence[Issue], context: str | None) -> tuple[SliceTicketState, ...]:
    """Return each issue among a Feature ticket's sub-issues that is a Slice ticket of `context`."""
    return tuple(
        SliceTicketState(named.slice_, sub.number, sub.closed, sub.not_planned)
        for sub in subs
        if (named := named_slice(sub.body)) is not None and named.context == context
    )


def own_findings_issue(subs: Sequence[Issue]) -> Issue | None:
    """Return the Spec's Findings issue among its sub-issues: the lowest-numbered, or None.

    Two Slice tickets closing at once can each have the Spec review open one;
    the first opened is the Spec's, and the review closes any other as a duplicate.
    """
    return min(
        (sub for sub in subs if is_findings_issue(sub.body)),
        key=lambda sub: sub.number,
        default=None,
    )


def slices_red(slices: Sequence[str], tickets: Sequence[SliceTicketState]) -> list[str]:
    """Return why each Slice the Spec lists is not done, one line each; none once every one is.

    A Slice is done once its Slice ticket closed as completed.
    """
    if not slices:
        return ["no signed Spec lists a Slice"]
    held = {ticket.slice_: ticket for ticket in tickets}
    lines = []
    for slice_ in slices:
        ticket = held.get(slice_)
        if ticket is None:
            lines.append(f"{slice_} has no Slice ticket")
        elif not ticket.closed:
            lines.append(f"#{ticket.number}, {slice_}, is open")
        elif ticket.not_planned:
            lines.append(f"#{ticket.number}, {slice_}, closed as not planned")
    return lines


def _findings_red(findings: FindingsState | None, suppression: SuppressionList) -> list[str]:
    if findings is None:
        return ["the Spec review has opened no Findings issue yet"]
    lines = [f"the Findings issue #{findings.number} is open"] if not findings.closed else []
    lines += [f"#{findings.number}: {reason}" for reason in undisposed(findings.body, suppression)]
    return lines


def _journeys_red(state: SpecState) -> list[str]:
    if not state.journeys:
        return []
    return [
        *_unrun(state.integration),
        *(
            f"the journey {journey} is red on main"
            for journey in state.journeys
            if journey in state.red or JOURNEY_SET in state.red
        ),
    ]


def _unrun(run: IntegrationRun | None) -> list[str]:
    """Return why no journey of the Spec is read green yet, or none once a green run covers it."""
    if run is None:
        return ["no integration run on main has finished, so no journey has run green"]
    if not run.since_review:
        return [
            f"the latest integration run on main, at {run.commit[:7]}, ran before the Spec review"
        ]
    if not run.green:
        return [f"the latest integration run on main, at {run.commit[:7]}, is red"]
    return []
