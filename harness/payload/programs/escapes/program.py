"""The Escape writers at their command line (HAR-SELF-01, HAR-SELF-02, ADR-0034, ADR-0044).

Run `python -m payload.programs.escapes.program <command> <context-home> <number>`
in main's checkout with its history, with the workflow's own token:

- `repaired <home> <pull>`, by the `harness-escapes` workflow as a pull
  request merges: a repair of a red Journey or Gate on main is an Escape of
  each ticket merged in the thirty days before it whose Fill files it touches.
- `threads <home> <pull>`, by the same workflow as a pull request merges and
  as a review is submitted on a merged one: each Copilot thread opened after
  the Ticket review closed and within thirty days of the merge goes to the
  Verifier as a Candidate, and the one it upholds is an Escape of each ticket
  the pull request closes (`threads.py`).
- `labelled <home> <issue>`, by the same workflow as an issue is labelled
  `escape`: an Escape of each ticket of the merged pull request it names.
- `departures <home> <findings-issue>`, by the `harness-done` workflow as a
  Findings issue closes, after spec-done: each departure disposed as a
  defect in a filled region, its repair's pull request named after the
  disposition, is an Escape of each Slice ticket whose Fill files the repair
  touches.

The Spec review writes its own source's Escapes as it opens the Findings
issue. Every Escape found by one run is written to the `scoreboard` branch in
one commit, with its two flags, keyed so a rerun rewrites the same records.
It prints what it wrote and why anything was not attributed, and exits 0
once done, 1 when a read, a model call or the write fails.
"""

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git, scoreboard
from payload.programs.escapes.reading import EscapeReadError, escape_records
from payload.programs.escapes.sources import of_departures, of_label, of_repair
from payload.programs.escapes.threads import ThreadReader
from payload.programs.files import ModelFileError
from payload.programs.github import GhCli, GitHubError
from payload.programs.headless.claude import HeadlessError
from payload.programs.headless.step import ModelUnavailableError, StepFailedError
from payload.programs.model_assignment import AssignmentError
from payload.programs.review.rule_lines import RuleFileError
from payload.programs.review.sources import ReviewInputError
from payload.programs.scoreboard import ScoreboardError

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from payload.programs.escapes.reading import Attributed
    from payload.programs.escapes.sources import Found
    from payload.programs.github import GitHub
    from payload.programs.headless.claude import Headless

DONE, FAILED = 0, 1
FAILURES = (
    AssignmentError,
    EscapeReadError,
    GitHubError,
    HeadlessError,
    ModelFileError,
    ModelUnavailableError,
    ReviewInputError,
    RuleFileError,
    ScoreboardError,
    StepFailedError,
    git.GitError,
)


def write_escapes(home: Path, github: GitHub, attributed: Sequence[Attributed]) -> tuple[str, ...]:
    """Write each Escape's record, flagged, in one commit; return a line naming each.

    Raises:
        EscapeReadError: a Finding record on the branch cannot be read.
        ScoreboardError: a record misfits its schema.
    """
    records = escape_records(home, attributed)
    if records:
        scoreboard.write(github, records, scoreboard.ci_stamp())
    return tuple(
        f"Escape of #{each.escape.ticket} from the {each.escape.source}: {each.escape.file}"
        for each in attributed
    )


def _arguments(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="escapes", description=__doc__.split("\n")[0])
    parser.add_argument("command", choices=("repaired", "threads", "labelled", "departures"))
    parser.add_argument("home", type=Path, help="the context's home, main checked out")
    parser.add_argument("number", type=int, help="the pull request or the issue")
    return parser.parse_args(argv)


def found_by(command: str, headless: Headless | None) -> Callable[[Path, GitHub, int], Found]:
    """Return the source the command runs, over the home, the port and the number."""
    sources: dict[str, Callable[[Path, GitHub, int], Found]] = {
        "repaired": lambda home, github, n: of_repair(home, github, github.pull_request(n)),
        "threads": lambda home, github, n: ThreadReader(home, github, headless).read(n),
        "labelled": of_label,
        "departures": lambda home, github, n: of_departures(home, github, github.read_issue(n)),
    }
    return sources[command]


def main(
    argv: Sequence[str], github: GitHub | None = None, headless: Headless | None = None
) -> int:
    """Run the Escape writer `argv` names; 0 once done, 1 when a read, a call or a write fails."""
    arguments = _arguments(argv)
    home: Path = arguments.home
    port = github or GhCli(home)
    try:
        found = found_by(arguments.command, headless)(home, port, arguments.number)
        lines = (*found.said, *write_escapes(home, port, found.attributed))
    except FAILURES as failed:
        print(f"escapes: nothing written; {failed}", file=sys.stderr)  # noqa: T201 - what failed
        return FAILED
    for line in lines or ("no Escape found",):
        print(f"escapes: {line}")  # noqa: T201 - what was done
    return DONE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
