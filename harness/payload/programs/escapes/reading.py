"""What the Escape writers read (ADR-0034): merged tickets, rejected Findings, prompted rows.

A merged ticket is read from the tracker and main's history: the pull
requests that close it and merged, every path their merge commits changed
against main's line before them, their commits, and the Fill files its Slice
ticket lists. The Findings the Verifier rejected are read from the
`scoreboard` branch's Finding records. The rows a review prompt offers for a
ticket's diff are read as the Ticket review reads its inputs, at the
ticket's last merge, from the Rule lines whose `paths:` match it; no Candidate
script is run, since the flag asks only which rows the prompts offered.
"""

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs import git, scoreboard
from payload.programs.escapes.escape import Merged, RejectedFinding, flagged, record, reviewed
from payload.programs.gates.gate import Diff
from payload.programs.judgement_set.model import ReviewClass
from payload.programs.review.sources import Given, read_inputs
from payload.programs.scoreboard import Kind
from payload.programs.slice_tickets.ticket import named_slice

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from payload.programs.escapes.escape import Escape
    from payload.programs.github import GitHub, Issue
    from payload.programs.scoreboard import Record

REJECTED = frozenset({"disproved", "unproven"})


class EscapeReadError(Exception):
    """A record the Escape writers read is not of the shape they read; the message names it."""


def merge_changed(home: Path, merge_commit: str) -> frozenset[str]:
    """Return every path the merge commit changed against main's line before it."""
    return frozenset(git.changed_paths(home, git.first_parent(home, merge_commit), merge_commit))


def merged_ticket(home: Path, github: GitHub, issue: Issue) -> Merged | None:
    """Return the ticket as merged, or None when no pull request that closes it has merged.

    Its merge is its last merged pull request's.
    """
    pulls = [pull for pull in github.pull_requests(issue.number) if pull.merge_commit]
    if not pulls:
        return None
    changed = {path for pull in pulls for path in merge_changed(home, pull.merge_commit)}
    tips = {commit.sha for pull in pulls for commit in github.pull_commits(pull.number)}
    named = named_slice(issue.body)
    last = pulls[-1]
    return Merged(
        ticket=issue.number,
        merged_at=last.merged_at,
        merge_commit=last.merge_commit,
        changed=frozenset(changed),
        fills=() if named is None else named.fills,
        tips=frozenset(tips),
        text=issue.body,
    )


def rejected_findings(files: Mapping[str, bytes]) -> tuple[RejectedFinding, ...]:
    """Return each Finding record on the branch the Verifier disproved or left unproven.

    Raises:
        EscapeReadError: a Finding record is no JSON object with its tip, file, line and verdict.
    """
    folder = f"{Kind.FINDING.value}/"
    found = []
    for path in sorted(files):
        if path.startswith(folder):
            finding = _finding(path, files[path])
            if finding is not None:
                found.append(finding)
    return tuple(found)


def _finding(path: str, content: bytes) -> RejectedFinding | None:
    try:
        document = json.loads(content.decode("utf-8"))
        tip, file, line, verdict = (document[k] for k in ("tip", "file", "line", "verdict"))
    except (json.JSONDecodeError, UnicodeDecodeError, TypeError, KeyError) as broken:
        msg = f"{path}: no Finding record with its tip, file, line and verdict: {broken!r}"
        raise EscapeReadError(msg) from broken
    shaped = isinstance(tip, str) and isinstance(file, str) and isinstance(verdict, str)
    if not shaped or not (line is None or isinstance(line, int)):
        msg = f"{path}: its tip, file, line or verdict is of the wrong type"
        raise EscapeReadError(msg)
    return RejectedFinding(tip, file, line) if verdict in REJECTED else None


def prompted_rows(home: Path, merged: Merged) -> frozenset[str]:
    """Return the rows the rule-compliance and definite-defect prompts offer for its last merge.

    Raises:
        ReviewInputError: the inputs at the merge cannot be read.
        RuleFileError: a rule file at the merge has no `paths:` list.
    """
    commit = merged.merge_commit
    diff = Diff(home, git.first_parent(home, commit), commit)
    inputs = read_inputs(diff, Given(merged.text or f"#{merged.ticket}"), scripts=())
    return frozenset(
        row
        for review in (ReviewClass.COMPLIANCE, ReviewClass.DEFECT)
        for row in inputs.rows(review)
    )


@dataclass(frozen=True)
class Attributed:
    """An Escape and the merged ticket it is attributed to, before its flags are set."""

    escape: Escape
    merged: Merged


def escape_records(home: Path, found: Sequence[Attributed]) -> list[Record]:
    """Return each Escape's record with its two flags, the scoreboard read once for all.

    Raises:
        EscapeReadError: a Finding record on the branch cannot be read.
    """
    if not found:
        return []
    rejected = rejected_findings(scoreboard.stored(home))
    return [
        record(
            flagged(
                each.escape,
                reviewed(rejected, each.merged, prompted_rows(home, each.merged)),
            )
        )
        for each in found
    ]
