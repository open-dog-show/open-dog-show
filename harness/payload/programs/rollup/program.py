"""The nightly roll-up (ADR-0034): the Scoreboard's records into its dashboard, generated.

Run as `python -m payload.programs.rollup.program <root>`, from the
repository's top, by the nightly Scoreboard workflow. It reads every file on
the `scoreboard` branch, the remote's tip fetched first, rolls the records up
into the four criteria per cohort (`figures.py`) as of the run's moment, and
writes the dashboard (`dashboard.py`) onto the branch through the GitHub port
in one commit, so a hand edit never outlives the next run. It calls no model.
The clock is read here alone. The program exits 0 once written and 1 when a
read or the write failed; a command line it cannot read exits 2.
"""

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git, scoreboard
from payload.programs.github import GhCli, GitHubError
from payload.programs.rollup.dashboard import DASHBOARD, render
from payload.programs.rollup.figures import cohorts, figures
from payload.programs.rollup.records import read_records

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from payload.programs.github import GitHub

WRITTEN, FAILED = 0, 1


def rolled_up(files: Mapping[str, bytes], now: datetime) -> str:
    """Return the dashboard the branch's files make, as of `now`."""
    records = read_records(files)
    found = [figures(cohort, records, now) for cohort in cohorts(records.tickets)]
    return render(found, records, now.date().isoformat())


def main(argv: Sequence[str], github: GitHub | None = None, now: datetime | None = None) -> int:
    """Write the dashboard of the repository `argv` names; 0 written, 1 failed."""
    parser = argparse.ArgumentParser(prog="rollup", description="Roll the Scoreboard up.")
    parser.add_argument("root", type=Path, help="the repository's top")
    root: Path = parser.parse_args(argv).root
    port = github or GhCli(root)
    try:
        text = rolled_up(scoreboard.stored(root), now or datetime.now(UTC))
        port.write_to_branch(scoreboard.BRANCH, [git.BranchFile(DASHBOARD, text.encode())])
    except (GitHubError, git.GitError, scoreboard.ScoreboardError) as failed:
        print(f"roll-up: the dashboard is not written; {failed}")  # noqa: T201 - the program's report
        return FAILED
    print(f"roll-up: {DASHBOARD} written on {scoreboard.BRANCH}")  # noqa: T201 - the program's report
    return WRITTEN


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
