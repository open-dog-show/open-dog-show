"""The merge-time Ticket record (ADR-0034): the run on main writes each merged ticket's last.

Run as `python -m payload.programs.runner.merged <context-home> [--base <revision>]`
by the integration workflow's Scoreboard job on a push to main, at the pushed
commit, with the workflow's own token. Each commit on main's own line from the
base, the commit main stood at before the push, or else the pushed commit's
first parent, to the pushed one is read through the GitHub port; one that
GitHub names a pull request's merge commit is a merge. For each, every ticket
that pull request closes gets its Ticket record written one last time: its
counts replayed from CI's comments on every pull request that closes one of
its tickets, as the gate job counts them, and what both CI jobs read of the
ticket, plus the merge commit and when it merged. So a Ticket record with no
merge commit belongs to a ticket that never merged, and an Escape's window
opens at `merged_at`. A pull request on which CI counted no Claim, a storm's
or an install's, writes none. A ticket two merges of the push close keeps the
later's. Every record lands in one commit. The program exits 0 once written,
or when the push merged nothing that counts, and 1 when a read or the write
failed.
"""

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git, scoreboard
from payload.programs.gates.gate_set import GATES
from payload.programs.github import GhCli, GitHubError
from payload.programs.runner.ci import step_models, ticket_history, tickets_read
from payload.programs.runner.counter import ci_records, last_scenarios, replay
from payload.programs.runner.integration import NO_COMMIT
from payload.programs.runner.records import CountedClaim, declared_rows, ticket_records
from payload.programs.scoreboard import Record, ScoreboardError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.github import GitHub, PullRequest

WRITTEN, FAILED = 0, 1


def merged_records(home: Path, github: GitHub, pull: PullRequest) -> list[Record]:
    """Return the Ticket record of each ticket the merged pull request closes, merge columns set.

    No record for a pull request on which CI counted no Claim.
    """
    history = ci_records(ticket_history(github, pull))
    if not history:
        return []
    last = history[-1]
    counted = CountedClaim(
        pull,
        last.sha,
        replay(pull.branch, history, last),
        tickets_read(home, github, pull),
        step_models(home, None),
        last_scenarios(history),
    )
    merge = {"merge_commit": pull.merge_commit, "merged_at": pull.merged_at}
    return [
        Record(record.kind, record.key, {**record.document, **merge})
        for record in ticket_records(counted, declared_rows(GATES))
    ]


def merged_pulls(home: Path, github: GitHub, base: str) -> tuple[PullRequest, ...]:
    """Return each pull request the push merged into main, oldest first."""
    line = git.first_parent_line(home, base, git.head(home))
    return tuple(pull for commit in line if (pull := github.merged_by(commit)) is not None)


def push_records(home: Path, github: GitHub, base: str) -> list[Record]:
    """Return every merged ticket's record of the push, the later merge's where two share one."""
    latest = {
        record.path: record
        for pull in merged_pulls(home, github, base)
        for record in merged_records(home, github, pull)
    }
    return [latest[path] for path in sorted(latest)]


def parse_base(argv: Sequence[str]) -> tuple[Path, str | None]:
    """Return the home the command line names and the base it names; None for none."""
    parser = argparse.ArgumentParser(prog="merged", description="Write merged Ticket records.")
    parser.add_argument("home", type=Path, help="the context's home")
    parser.add_argument(
        "--base", help="the commit main stood at before the push; the pushed commit's first parent"
    )
    arguments = parser.parse_args(argv)
    home: Path = arguments.home
    given = arguments.base not in {None, "", NO_COMMIT}
    return home, arguments.base if given else None


def main(argv: Sequence[str], github: GitHub | None = None) -> int:
    """Write the push's merged Ticket records at the home `argv` names; 0 written, 1 failed."""
    home, given = parse_base(argv)
    port = github or GhCli(home)
    try:
        base = given or git.first_parent(home, git.head(home))
        records = push_records(home, port, base)
        scoreboard.write(port, records, scoreboard.ci_stamp())
    except (ScoreboardError, GitHubError, git.GitError) as failed:
        print(f"merged tickets: nothing written; {failed}")  # noqa: T201 - the program's report
        return FAILED
    keys = ", ".join(record.key for record in records) or "none"
    print(f"merged tickets: Ticket records written for {keys}")  # noqa: T201 - the program's report
    return WRITTEN


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
