"""A v1 pull request's Ticket record (ADR-0034): the common subset its history holds.

v1 has no Gate runner, so a v1 ticket carries no Claim, Gate hit, Stop or
Deviation; what history holds is wall-clock from the first commit's authoring
to the merge, the workflow runs on its commits that failed, the reviews and
comments a person wrote on it, and the Ticket review's findings from the
review tables in its body, how many fixed and how many not (`review_tables.py`); a body
with no such table has findings `unknown`, never zero. A history with no
commit, or a stamp that is no UTC moment, makes no record: BaselineError names
the pull request. Tokens
are not in history; the roll-up joins the Session records a capture-only
install writes. A record is keyed `v1-<pull request>` and tagged
`harness: v1`, so it never mixes with a v2 Ticket record. The baseline takes
the pull requests merged into main from a first number on and before the
cut-over commit, and leaves each one already recorded as it is, so the
baseline freezes at the cut-over.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from payload.programs.baseline.review_tables import findings
from payload.programs.scoreboard import UNKNOWN, V1, Kind, Record
from payload.programs.touchpoints import PROGRAM_MARK

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.github import Comment, PullCommit, PullRequest, WorkflowRun

PREFIX = "v1-"
BOT = "[bot]"
# A moment as the tracker stamps it, in UTC.
STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


class BaselineError(Exception):
    """A v1 pull request's history makes no record; the message names it and why."""


@dataclass(frozen=True)
class History:
    """What a v1 pull request's history holds, as the GitHub port reads it.

    `pull` carries its merge commit and when it merged; `commits` are its
    commits, `runs` the finished runs on its branch, `reviews` its reviews and
    `comments` the comments on it and in its reviews, by anyone.
    """

    pull: PullRequest
    commits: tuple[PullCommit, ...]
    runs: tuple[WorkflowRun, ...]
    reviews: tuple[Comment, ...]
    comments: tuple[Comment, ...]


def key_of(number: int) -> str:
    """Return the key a v1 pull request's Ticket record is filed under."""
    return f"{PREFIX}{number}"


def recorded_numbers(paths: Sequence[str]) -> frozenset[int]:
    """Return each pull request a v1 Ticket record on the branch names, from its file's path."""
    folder = f"{Kind.TICKET.value}/{PREFIX}"
    return frozenset(
        int(path.removeprefix(folder).removesuffix(".json"))
        for path in paths
        if path.startswith(folder) and path.removeprefix(folder).removesuffix(".json").isdigit()
    )


def unrecorded(pulls: Sequence[PullRequest], since: int, recorded: frozenset[int]) -> list[int]:
    """Return each merged pull request from `since` on that has no record yet, oldest first."""
    return sorted(
        pull.number
        for pull in pulls
        if pull.number >= since and pull.merge_commit and pull.number not in recorded
    )


def v1_record(history: History) -> Record:
    """Return the v1 Ticket record the pull request's history makes.

    Raises:
        BaselineError: the history holds no commit, or a stamp that is no UTC moment.
    """
    pull = history.pull
    stamps = [commit.authored_at for commit in history.commits]
    if not stamps or not all(STAMP.fullmatch(s) for s in (*stamps, pull.merged_at)):
        msg = f"#{pull.number}: no commit, or a stamp that is no UTC moment: {stamps!r}"
        raise BaselineError(msg)
    first = min(stamps)
    shas = {commit.sha for commit in history.commits}
    found = findings(pull.body)
    document: dict[str, object] = {
        "harness": V1,
        "pull_request": pull.number,
        "tickets": sorted(set(pull.tickets)),
        "branch": pull.branch,
        "merge_commit": pull.merge_commit,
        "merged_at": pull.merged_at,
        "first_commit_at": first,
        "wall_clock": max(0, seconds_between(first, pull.merged_at)),
        "red_runs": sum(1 for run in history.runs if run.failed and run.commit in shas),
        "reviews": sum(1 for review in history.reviews if by_a_person(review)),
        "comments": sum(1 for comment in history.comments if by_a_person(comment)),
        "findings": UNKNOWN if found is None else found,
    }
    return Record(Kind.TICKET, key_of(pull.number), document)


def by_a_person(comment: Comment) -> bool:
    """Whether a person wrote it: not a bot account, not a program under a person's login."""
    return not comment.author.endswith(BOT) and not comment.body.lstrip().startswith(PROGRAM_MARK)


def seconds_between(start: str, end: str) -> int:
    """Return the whole seconds from one UTC moment, as the tracker stamps it, to another."""
    return int((_moment(end) - _moment(start)).total_seconds())


def _moment(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp)
