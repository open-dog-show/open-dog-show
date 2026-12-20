"""The CI jobs' Scoreboard records (ADR-0034, ADR-0035, ADR-0036, ADR-0046): Tickets, Deviations.

On every Claim CI counts, the gate job and the review job write one Ticket
record per ticket the pull request closes, keyed by the ticket, so the last
write before the merge is the merged ticket's: its total Claims, the Gate set's and the
review's, its failing Claims, the Claims that failed on each Failure identity,
and those summed per judgement-set row and carrier; then what both jobs read
of the ticket alike: the home's context, the Slice its body names, that
Slice's trust ledger entry, the Stops its Handover comments issued by kind,
the Scenario tally of the last Gate-set Claim that carried one,
and the model each step is assigned, the review's being the models that
answered, since the headless port halts on any other. A Gate hit's identity
names its carrier and tool rule, which the Gate set maps to a row; a Review
class's names its class and row; a crashed Gate's or script's is its own
row, its own carrier. An identity whose tool rule no Gate declares keeps its
attempts and no row. The gate job writes each silent Deviation the Claim proved
too, keyed by the commit that proves it, else its tip, and a digest of its
skill, instruction and what was done instead (`runner/silent.py`).
"""

import hashlib
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from payload.programs.judgement_set.model import ReviewClass
from payload.programs.ledger.entry import entry_path
from payload.programs.runner.handover import handover_kind
from payload.programs.scoreboard import Kind, Record
from payload.programs.slice_tickets.ticket import named_slice

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from payload.programs.gates.gate import Gate
    from payload.programs.github import Comment, PullRequest
    from payload.programs.runner.counter import Tally

DIGEST = 16
# A figure no Claim carried, never zero (ADR-0034).
UNKNOWN = "unknown"
CLASSES = frozenset(review_class.value for review_class in ReviewClass)


class Reason(StrEnum):
    """Why an instruction was not followed as written: one of ADR-0034's five."""

    WRONG = "instruction wrong"
    INPUTS_MISSING = "inputs missing"
    CONTRADICTION = "contradiction"
    TOOL_ABSENT = "tool absent"
    NOTICED_AFTERWARDS = "noticed afterwards"


@dataclass(frozen=True)
class Deviation:
    """One silent Deviation a check proved: the skill, its instruction quoted, what was done.

    `at` is the commit that proves it, None for the Claim's tip, so a later
    push that proves it again rewrites its one record.
    """

    skill: str
    instruction: str
    instead: str
    reason: Reason
    at: str | None = None


@dataclass(frozen=True)
class Where:
    """Where the home sits: its context, None for a Legacy one, and its folder in the work tree.

    `folder` is empty for a home at the work tree's top.
    """

    context: str | None
    folder: str


@dataclass(frozen=True)
class TicketFacts:
    """What the gate and the review job alike read of one ticket.

    `slices` holds the Slice its body names in the home's context, none in a
    Legacy one; `ledger` each one's trust ledger entry from the work tree's
    top; `stops` the Stops its Handover comments issued, by kind, sorted.
    """

    context: str | None
    slices: tuple[str, ...]
    ledger: tuple[str, ...]
    stops: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class CountedClaim:
    """A Claim CI counted: the pull request it is on, its commit, and the tally so far.

    `facts` holds each ticket's facts, `models` the model of every step, None
    for a Verifier the human stands in for, and `scenarios` the Scenario tally
    of the last Gate-set Claim that carried one, None where none did.
    """

    pull: PullRequest
    tip: str
    tally: Tally
    facts: Mapping[int, TicketFacts]
    models: Mapping[str, str | None]
    scenarios: tuple[int, int, int] | None = None


def ticket_facts(body: str, comments: Sequence[Comment], where: Where) -> TicketFacts:
    """Return what a ticket's body and comments say: its Slice and ledger entry, its Stops."""
    named = named_slice(body) if where.context is not None else None
    slices = (named.slice_,) if named is not None and named.context == where.context else ()
    ledger = tuple("/".join(filter(None, (where.folder, entry_path(s)))) for s in slices)
    stops = Counter(
        kind.value for comment in comments if (kind := handover_kind(comment.body)) is not None
    )
    return TicketFacts(where.context, slices, ledger, tuple(sorted(stops.items())))


def declared_rows(gates: Sequence[Gate]) -> dict[tuple[str, str], str]:
    """Return the row each Gate's tool rule breaks, by its carrier and rule name."""
    return {(rule.gate, rule.name): rule.row for gate in gates for rule in gate.rules}


def row_and_carrier(identity: str, rows: Mapping[tuple[str, str], str]) -> tuple[str, str] | None:
    """Return the row and carrier a Failure identity is counted under; None for no known row."""
    first, *rest = identity.split(" ")
    if not rest:
        return (first, first)
    if first in CLASSES:
        return (rest[0], first)
    row = rows.get((first, rest[0]))
    return None if row is None else (row, first)


def gate_hits(
    failures: Sequence[tuple[str, int]], rows: Mapping[tuple[str, str], str]
) -> list[dict[str, object]]:
    """Return the failures summed per row and carrier, sorted; unknown rows left out."""
    summed: dict[tuple[str, str], int] = {}
    for identity, count in failures:
        key = row_and_carrier(identity, rows)
        if key is not None:
            summed[key] = summed.get(key, 0) + count
    return [
        {"row": row, "carrier": carrier, "failures": count}
        for (row, carrier), count in sorted(summed.items())
    ]


def ticket_records(counted: CountedClaim, rows: Mapping[tuple[str, str], str]) -> list[Record]:
    """Return the Ticket record of each ticket the pull request closes, as the tally stands."""
    tally = counted.tally
    document: dict[str, object] = {
        "pull_request": counted.pull.number,
        "branch": tally.branch,
        "tip": counted.tip,
        "claims": tally.claims,
        "failing_claims": tally.failing,
        "attempts": [
            {"identity": identity, "failures": count} for identity, count in tally.failures
        ],
        "gate_hits": gate_hits(tally.failures, rows),
    }
    return [
        Record(Kind.TICKET, str(ticket), {**document, **_facts(counted, ticket)})
        for ticket in sorted(counted.pull.tickets)
    ]


def _facts(counted: CountedClaim, ticket: int) -> dict[str, object]:
    facts = counted.facts[ticket]
    return {
        "ticket": ticket,
        "context": facts.context,
        "slices": list(facts.slices),
        "trust_ledger": list(facts.ledger),
        "stops": dict(facts.stops),
        "models": dict(sorted(counted.models.items())),
        "scenario_tests": _scenario_tests(counted.scenarios),
    }


def _scenario_tests(scenarios: tuple[int, int, int] | None) -> object:
    if scenarios is None:
        return UNKNOWN
    executed, passed, count = scenarios
    return {"executed": executed, "passed": passed, "of": count}


def deviation_records(deviations: Sequence[Deviation], counted: CountedClaim) -> list[Record]:
    """Return a Deviation record per silent Deviation the Claim proved, keyed by commit and digest.

    The commit is the one that proves it, or the Claim's tip.
    """
    return [
        Record(
            Kind.DEVIATION,
            f"{deviation.at or counted.tip}-{_digest(deviation)}",
            {
                "tickets": sorted(counted.pull.tickets),
                "tip": deviation.at or counted.tip,
                "skill": deviation.skill,
                "instruction": deviation.instruction,
                "instead": deviation.instead,
                "reason": deviation.reason.value,
                "source": "proved",
            },
        )
        for deviation in deviations
    ]


def _digest(deviation: Deviation) -> str:
    key = f"{deviation.skill}\n{deviation.instruction}\n{deviation.instead}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:DIGEST]
