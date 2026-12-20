"""The Gate runner's local run log (ADR-0032): one line per Claim, predicting CI's counts.

CI's own report comments are the authoritative record, which the
comment-replay counter reads; this log, kept in the runner's ignored folder,
lets the local run predict the same numbers by the same tally: the Claims on
the branch, the failing ones, and the failures on each Failure identity. A
Gate hit's identity is its Gate, tool rule and file, which survive the edit
that tries to fix it: for a Contract case, its rule and test file name the
test. The enclosing symbol CONTEXT.md adds for a lint hit joins once a Gate
reports one. A crashed Gate's identity is its id. A prediction at a cap
refuses the next Claim, early, as CI would fail it. A review run is a Claim
too, logged with no seed and marked as one, its failures the identities of
its standing Findings (`review/findings.py`); the review reads the log for
the Gate set's last Claim on its tip, since it runs only on a green one, and
for a review Claim there, since a commit is reviewed once.
"""

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from payload.programs.evidence.fields import RUNNER_FOLDER
from payload.programs.evidence.report import Outcome
from payload.programs.files import append_text, read_bytes
from payload.programs.runner.counter import Source, Tally, tally

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from payload.programs.evidence.report import GateRow
    from payload.programs.gates.hit import Hit

RUN_LOG = f"{RUNNER_FOLDER}/run-log.jsonl"


@dataclass(frozen=True)
class LoggedClaim:
    """One Claim as logged: its branch, range and seed, and every Failure identity it failed on.

    A review run has no seed and is marked `review`.
    """

    branch: str
    base: str
    tip: str
    seed: int | None
    failures: tuple[str, ...]
    review: bool = False


def identity(hit: Hit) -> str:
    """Return a hit's Failure identity: its Gate, its tool rule and its file."""
    return f"{hit.tool_rule} {hit.path}"


def failures(rows: Sequence[GateRow]) -> tuple[str, ...]:
    """Return every Failure identity of a Claim's rows, sorted, each once."""
    found = {identity(hit) for row in rows for hit in row.hits}
    found |= {row.row for row in rows if row.outcome is Outcome.CRASHED}
    return tuple(sorted(found))


def claim_line(claim: LoggedClaim) -> str:
    """Return the Claim as one JSON line, keys sorted."""
    document: dict[str, object] = {
        "branch": claim.branch,
        "base": claim.base,
        "tip": claim.tip,
        "seed": claim.seed,
        "failures": list(claim.failures),
    }
    if claim.review:
        document["review"] = True
    return json.dumps(document, sort_keys=True) + "\n"


class RunLogError(Exception):
    """A line of the run log is not a logged Claim; the message names the log and the line."""


def parse_line(line: str) -> LoggedClaim:
    """Return the Claim one line of the log holds.

    Raises:
        RunLogError: the line is not JSON, or lacks a Claim's key.
    """
    try:
        document = cast("dict[str, Any]", json.loads(line))
        return LoggedClaim(
            document["branch"],
            document["base"],
            document["tip"],
            document["seed"],
            tuple(document["failures"]),
            review=document.get("review") is True,
        )
    except (json.JSONDecodeError, KeyError, TypeError) as broken:
        msg = f"{RUN_LOG}: {line.strip()!r} is not a logged Claim: {broken!r}"
        raise RunLogError(msg) from broken


def predict(logged: Sequence[LoggedClaim], branch: str) -> Tally:
    """Return the counts CI will derive for `branch` from every Claim logged, the last included."""
    claims = [claim.failures for claim in logged if claim.branch == branch]
    return tally(branch, claims, Source.LOCAL)


def gate_claim_at(logged: Sequence[LoggedClaim], branch: str, tip: str) -> LoggedClaim | None:
    """Return the last Claim of the Gate set logged on `branch` at `tip`; None when none is."""
    found = [c for c in _logged_at(logged, branch, tip) if not c.review]
    return found[-1] if found else None


def review_claim_at(logged: Sequence[LoggedClaim], branch: str, tip: str) -> LoggedClaim | None:
    """Return the last review Claim logged on `branch` at `tip`; None when none is."""
    found = [c for c in _logged_at(logged, branch, tip) if c.review]
    return found[-1] if found else None


def last_review_claim(logged: Sequence[LoggedClaim], branch: str) -> LoggedClaim | None:
    """Return the last review Claim logged on `branch`, at any tip; None when none is."""
    found = [c for c in logged if c.branch == branch and c.review]
    return found[-1] if found else None


def _logged_at(logged: Sequence[LoggedClaim], branch: str, tip: str) -> list[LoggedClaim]:
    return [c for c in logged if c.branch == branch and c.tip == tip]


def read_log(home: Path) -> list[LoggedClaim]:
    """Return every Claim logged at the context's home, oldest first; none without a log."""
    content = read_bytes(home / RUN_LOG)
    if content is None:
        return []
    return [parse_line(line) for line in content.decode("utf-8").splitlines() if line.strip()]


def append(home: Path, claim: LoggedClaim) -> None:
    """Append the Claim to the run log at the context's home, as LF."""
    append_text(home / RUN_LOG, claim_line(claim))
