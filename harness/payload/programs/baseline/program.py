"""The v1 baseline (ADR-0034): a Ticket record per v1 pull request, retroactive and prospective.

Run as `python -m payload.programs.baseline.program <root> [--since <number>]`,
from the repository's top, by the nightly Scoreboard workflow, or once by hand
for the retroactive part. It reads every pull request merged into main
through the GitHub port, from pull request `--since` on, the first if not
given, and for each that has no v1 Ticket record on the `scoreboard` branch
yet and merged before the cut-over commit, reads its commits, the finished
runs on its branch, its reviews and its comments, and writes its record
(`v1.py`), all in one commit. The cut-over commit is the first commit of the
checked-out branch's own line whose Payload lock is the full Payload's, not
a capture-only install's: an install pull request merged with a merge commit
cuts over at that commit. Until it exists every merged pull request counts, so
a capture-only install's nightly run records each v1 ticket after it merges;
once it exists, nothing merged at or after it ever is, and the baseline is
frozen. A record written in CI is attested, one written by hand is not. The
program exits 0 once written, or when nothing is new, and 1 when a read failed,
a pull request's history made no record, or the write failed, writing
nothing; a command line it cannot read exits 2, writing nothing.
"""

import argparse
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git, scoreboard
from payload.programs.baseline.v1 import (
    BaselineError,
    History,
    recorded_numbers,
    unrecorded,
    v1_record,
)
from payload.programs.github import GhCli, GitHubError
from payload.programs.payload_lock import LOCK_FILE, LockError, parse_lock
from payload.programs.scoreboard import ScoreboardError, Stamp

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.github import GitHub, PullRequest
    from payload.programs.scoreboard import Record

WRITTEN, FAILED = 0, 1
# GitHub Actions sets this variable to `true` on every runner: a record written there is attested.
CI_VARIABLE = "GITHUB_ACTIONS"


def cutover(root: Path) -> str | None:
    """Return the first commit whose Payload lock is the full Payload's; None before cut-over.

    Raises:
        LockError: a lock in the history is of the wrong shape.
    """
    for commit in git.path_commits(root, LOCK_FILE):
        text = git.show_optional(root, commit, LOCK_FILE)
        if text is not None and not parse_lock(text.decode("utf-8", errors="replace")).capture:
            return commit
    return None


def merged_before(root: Path, pull: PullRequest, cut: str | None) -> bool:
    """Whether the pull request merged before the cut-over commit; any did, before cut-over."""
    if cut is None:
        return True
    return pull.merge_commit != cut and git.is_ancestor(root, pull.merge_commit, cut)


def history_of(github: GitHub, pull: PullRequest) -> History:
    """Return what the tracker holds of the merged pull request."""
    return History(
        pull,
        github.pull_commits(pull.number),
        github.branch_runs(pull.branch),
        github.reviews(pull.number),
        (*github.comments(pull.number), *github.review_comments(pull.number)),
    )


def baseline_records(root: Path, github: GitHub, since: int) -> list[Record]:
    """Return the record of each pull request the baseline takes that has none yet."""
    cut = cutover(root)
    pulls = {pull.number: pull for pull in github.merged_into_main()}
    recorded = recorded_numbers(tuple(scoreboard.stored(root)))
    taken = (pulls[n] for n in unrecorded(tuple(pulls.values()), since, recorded))
    return [v1_record(history_of(github, pull)) for pull in taken if merged_before(root, pull, cut)]


def parse_command(argv: Sequence[str]) -> tuple[Path, int]:
    """Return the repository's top the command line names, and the first pull request taken."""
    parser = argparse.ArgumentParser(prog="baseline", description="Write the v1 baseline.")
    parser.add_argument("root", type=Path, help="the repository's top")
    parser.add_argument("--since", type=int, default=1, help="the first pull request taken")
    arguments = parser.parse_args(argv)
    return arguments.root, arguments.since


def main(argv: Sequence[str], github: GitHub | None = None) -> int:
    """Write the v1 baseline's new records for the repository `argv` names; 0 written, 1 failed."""
    root, since = parse_command(argv)
    port = github or GhCli(root)
    in_ci = os.environ.get(CI_VARIABLE) == "true"
    try:
        records = baseline_records(root, port, since)
        scoreboard.write(port, records, Stamp(scoreboard.payload_version(), attested=in_ci))
    except (BaselineError, GitHubError, LockError, ScoreboardError, git.GitError) as failed:
        print(f"v1 baseline: nothing written; {failed}")  # noqa: T201 - the program's report
        return FAILED
    keys = ", ".join(record.key for record in records) or "none new"
    print(f"v1 baseline: Ticket records written for {keys}")  # noqa: T201 - the program's report
    return WRITTEN


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
