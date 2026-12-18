"""The nightly roll-up's figures (ADR-0034): the four criteria per cohort of merged tickets.

A cohort is the merged tickets of one harness and one model set: the v1
baseline, or one Payload version, since a difference measured across a
Payload version or a model change is two differences. A v2 ticket counts once
its Ticket record carries a merge commit; one without is in flight. Every
figure is a sum the dashboard prints beside its count, never a bare rate:

- correctness: the Escapes attributed to a ticket whose thirty-day window has
  elapsed, over those tickets, so a younger ticket never lowers the rate; an
  Escape's writer writes it only inside its source's window (#174), so every
  Escape on such a ticket counts;
- architectural fidelity: Claims, failing Claims and Gate hits, summed;
- tokens: each ticket's interactive sessions summed, the median taken over
  the tickets whose every session is known; a ticket with no Session record,
  or one with an unknown figure, is a gap and never zero;
- human time: Touchpoints and the hours each waited on the human, and for v1,
  which has no Touchpoint, its pull request's reviews and comments by a
  person, its red runs and the wall-clock from first commit to merge.

The clock is a value handed in, so the figures are the same on every run.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import median
from typing import TYPE_CHECKING

from payload.programs.scoreboard import V1

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from payload.programs.rollup.records import Records, SessionRow, TicketRow, TouchpointRow

WINDOW = timedelta(days=30)
HOUR = 3600


@dataclass(frozen=True)
class Cohort:
    """The merged tickets of one harness, `v1` or a Payload version, and one model set."""

    harness: str
    models: tuple[str, ...]
    tickets: tuple[TicketRow, ...]

    @property
    def merged(self) -> int:
        """Return how many merged tickets the cohort holds."""
        return len(self.tickets)


@dataclass(frozen=True)
class Known:
    """A figure taken over the tickets that carry it: how many do, and its value; None if none."""

    count: int
    value: float | None


@dataclass(frozen=True)
class Figures:
    """One cohort's four criteria; a sum the cohort's records do not carry is None.

    `elapsed` is how many tickets' Escape windows have closed and `escapes`
    how many Escapes those tickets have; `tokens` the median tokens per ticket
    over the tickets whose sessions are all known; `waiting` the hours the
    cohort's Touchpoints waited on the human; `wall_clock` v1's median hours.
    """

    cohort: Cohort
    elapsed: int
    escapes: int
    claims: int | None
    failing_claims: int | None
    gate_hits: int | None
    tokens: Known
    touchpoints: int | None
    waiting: float | None
    said: int | None
    red_runs: int | None
    wall_clock: Known


def cohorts(tickets: Sequence[TicketRow]) -> tuple[Cohort, ...]:
    """Return the merged tickets' cohorts: v1 first, then by first merge, harness, models."""
    grouped: dict[tuple[str, tuple[str, ...]], list[TicketRow]] = {}
    for ticket in tickets:
        if ticket.merged_at is not None:
            grouped.setdefault((ticket.harness, ticket.models), []).append(ticket)
    found = [
        Cohort(harness, models, tuple(sorted(rows, key=lambda row: (row.merged_at, row.key))))
        for (harness, models), rows in grouped.items()
    ]
    return tuple(
        sorted(found, key=lambda c: (c.harness != V1, c.tickets[0].merged_at, c.harness, c.models))
    )


def in_flight(tickets: Sequence[TicketRow]) -> int:
    """Return how many v2 tickets have a Ticket record but no merge commit yet."""
    return sum(1 for ticket in tickets if ticket.merged_at is None)


def figures(cohort: Cohort, records: Records, now: datetime) -> Figures:
    """Return the cohort's four criteria from the records, the windows closed by `now`."""
    elapsed = [t for t in cohort.tickets if t.merged_at is not None and t.merged_at + WINDOW <= now]
    closed = {number for ticket in elapsed for number in ticket.tickets}
    numbers = {number for ticket in cohort.tickets for number in ticket.tickets}
    touchpoints = [t for t in records.touchpoints if numbers.intersection(t.tickets)]
    v2 = cohort.harness != V1
    return Figures(
        cohort,
        len(elapsed),
        sum(1 for escape in records.escapes if escape.ticket in closed),
        _sum(cohort, lambda ticket: ticket.claims),
        _sum(cohort, lambda ticket: ticket.failing_claims),
        _sum(cohort, lambda ticket: ticket.gate_hits),
        _tokens(cohort, records.sessions),
        len(touchpoints) if v2 else None,
        _waiting(touchpoints) if v2 else None,
        _sum(cohort, lambda ticket: ticket.said),
        _sum(cohort, lambda ticket: ticket.red_runs),
        _median_hours([t.wall_clock for t in cohort.tickets if t.wall_clock is not None]),
    )


def _sum(cohort: Cohort, column: Callable[[TicketRow], int | None]) -> int | None:
    values = [column(ticket) for ticket in cohort.tickets]
    known = [value for value in values if value is not None]
    return sum(known) if known else None


def _tokens(cohort: Cohort, sessions: Sequence[SessionRow]) -> Known:
    """Return the median tokens per ticket over the tickets whose sessions are all known."""
    totals: list[int] = []
    for ticket in cohort.tickets:
        own = [session for session in sessions if session.ticket in ticket.tickets]
        counted = [session.tokens for session in own if session.tokens is not None]
        if own and len(counted) == len(own):
            totals.append(sum(counted))
    return Known(len(totals), median(totals) if totals else None)


def _waiting(touchpoints: Sequence[TouchpointRow]) -> float:
    waits = (
        (t.at - t.waiting_since).total_seconds() for t in touchpoints if t.waiting_since is not None
    )
    return sum(waits) / HOUR


def _median_hours(seconds: Sequence[int]) -> Known:
    return Known(len(seconds), median(seconds) / HOUR if seconds else None)
