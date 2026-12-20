"""The comment-replay counter (ADR-0032): Claims and failures per Failure identity, from CI.

CI's per-SHA comment on the pull request is the authoritative record of a
Claim: it closes with one hidden line, the Claim record, naming the commit and
every Failure identity the Claim failed on. A commit holds two Claims, the Gate
set's and the review's, each in its own comment, so a review record is marked
as one. The counter replays the records in the order CI posted them, one per
commit and kind since a rerun on a commit edits its comment in place, so the
counts survive a deleted local log, a force-pushed branch and a fresh runner.
A Gate-set record also carries the Claim's Scenario tally, the Scenario tests
executed and passed of the Context model's count, where a counting Gate
counted one, so the Scoreboard's writers can replay it; a record posted before
the tally travelled carries none. Only CI's own comments count; a record
anyone else posts counts for nothing.
The local run log tallies its Claims the same way, so it predicts the same
numbers.
"""

import json
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.github import Comment

CI_AUTHOR = "github-actions[bot]"
RECORD_OPEN = "<!-- gate-runner claim "
RECORD_CLOSE = " -->"
# A Scenario tally: executed, passed, and the Context model's count.
SCENARIO_FIELDS = 3


class Source(StrEnum):
    """Who counted a tally: CI from its comments, the local run log, or one run on main."""

    CI = "as CI counts them from its report comments"
    LOCAL = "as the local run log predicts CI"
    MAIN = "as the integration workflow's run on main found them"


class CounterError(Exception):
    """A Claim record in CI's comment cannot be read; the message names the line."""


@dataclass(frozen=True)
class ClaimRecord:
    """One Claim as CI's comment records it: the commit, and every Failure identity it failed on.

    `review` marks a review run's Claim, which the review job records;
    `scenarios` a Gate-set Claim's Scenario tests executed, passed and the
    Context model's count, None where no counting Gate counted one.
    """

    sha: str
    failures: tuple[str, ...]
    review: bool = False
    scenarios: tuple[int, int, int] | None = None

    @property
    def key(self) -> tuple[str, bool]:
        """Return what tells one Claim's record from another's: its commit and its kind."""
        return (self.sha, self.review)


@dataclass(frozen=True)
class Tally:
    """The counts on a branch: Claims, failing Claims, and failures per Failure identity.

    `failures` holds every identity any Claim failed on with its count, sorted;
    `latest` the identities the last Claim failed on.
    """

    branch: str
    source: Source
    claims: int
    failing: int
    failures: tuple[tuple[str, int], ...]
    latest: tuple[str, ...]

    @property
    def attempts(self) -> tuple[tuple[str, int], ...]:
        """Return the failures so far on each Failure identity the latest Claim failed on."""
        seen = dict(self.failures)
        return tuple((identity, seen[identity]) for identity in self.latest)


def tally(branch: str, claims: Sequence[tuple[str, ...]], source: Source) -> Tally:
    """Return the counts of the Claims, each given by the Failure identities it failed on."""
    seen = Counter(identity for failures in claims for identity in failures)
    return Tally(
        branch=branch,
        source=source,
        claims=len(claims),
        failing=sum(1 for failures in claims if failures),
        failures=tuple(sorted(seen.items())),
        latest=claims[-1] if claims else (),
    )


def record_line(record: ClaimRecord) -> str:
    """Return the hidden line that records the Claim in CI's comment, keys sorted.

    Every `>` is escaped, so no Failure identity can close the HTML comment early; only a
    review's record carries `review`.
    """
    fields: dict[str, object] = {"failures": list(record.failures), "sha": record.sha}
    if record.review:
        fields["review"] = True
    if record.scenarios is not None:
        fields["scenarios"] = list(record.scenarios)
    document = json.dumps(fields, sort_keys=True)
    return f"{RECORD_OPEN}{document.replace('>', '\\u003e')}{RECORD_CLOSE}"


def parse_record(body: str) -> ClaimRecord | None:
    """Return the Claim a comment's body records, or None when it holds no record.

    Raises:
        CounterError: the record line is not a Claim record's JSON.
    """
    lines = [line for line in body.splitlines() if line.startswith(RECORD_OPEN)]
    if not lines:
        return None
    line = lines[-1].strip()
    try:
        document = cast("dict[str, Any]", json.loads(line[len(RECORD_OPEN) : -len(RECORD_CLOSE)]))
        return ClaimRecord(
            document["sha"],
            tuple(document["failures"]),
            review=document.get("review") is True,
            scenarios=_scenarios(document.get("scenarios")),
        )
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as broken:
        msg = f"{line!r} is not a Claim record: {broken!r}"
        raise CounterError(msg) from broken


def _scenarios(value: object) -> tuple[int, int, int] | None:
    if value is None:
        return None
    if not (isinstance(value, list) and len(value) == SCENARIO_FIELDS):
        msg = f"scenarios {value!r} is not executed, passed and the count"
        raise ValueError(msg)
    executed, passed, count = (int(number) for number in value)
    return (executed, passed, count)


def last_scenarios(records: Sequence[ClaimRecord]) -> tuple[int, int, int] | None:
    """Return the Scenario tally of the last Gate-set record that carries one; None if none."""
    return next(
        (r.scenarios for r in reversed(records) if not r.review and r.scenarios is not None), None
    )


def ci_records(comments: Sequence[Comment]) -> tuple[ClaimRecord, ...]:
    """Return the Claim records of CI's own comments, one per commit and kind, as first posted.

    A Claim recorded twice keeps its first place and its last record.
    """
    records: dict[tuple[str, bool], ClaimRecord] = {}
    for comment in comments:
        record = parse_record(comment.body) if comment.author == CI_AUTHOR else None
        if record is not None:
            records[record.key] = record
    return tuple(records.values())


def recorded(records: Sequence[ClaimRecord], sha: str, *, review: bool) -> ClaimRecord | None:
    """Return the record of the commit's Gate-set Claim, or its review's; None when it has none."""
    return next((record for record in records if record.key == (sha, review)), None)


def replay(branch: str, records: Sequence[ClaimRecord], current: ClaimRecord) -> Tally:
    """Return CI's counts on the branch: every earlier record, then the current Claim's, last.

    An earlier record of the current commit and kind is the same Claim rerun, and counts once.
    """
    earlier = [record.failures for record in records if record.key != current.key]
    return tally(branch, [*earlier, current.failures], Source.CI)
