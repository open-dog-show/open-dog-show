"""The closure job's program (ADR-0030, ADR-0032): the review's closure, and the report finalised.

Run as `python -m payload.programs.runner.closure <context-home> [--base <revision>]`
by the push workflow's closure job, after the review job, at the pushed
commit, with the dispositions file the review job uploaded in the runner's
folder. It runs HAR-GATE-CLOSURE over that file, its hits split by the
Suppression list at the base's merge base with the commit, as a Claim's are,
and writes the closure report, `.gate-runner/closure-report.md`, the job's
check summary: the Gate's result, its hits, and every Finding and
script-fed hit the review left with its Disposition, the Survivors' among
them, each set against the Rules the trust ledger homes in its file on a
stormed context, or the Slices a Fill file that homes none serves
(ADR-0076). It finalises the Evidence report: the closure report takes
the closure's section of CI's Gate-set comment on the commit, above the
folded report (`runner/comment.py`), replacing what the gate job or an
earlier run put there; a branch with no open pull request, or a commit CI
posted no report on, has nothing to finalise. A
ticket the pull request closes that carries a `stopped:<kind>` label is an
open Stop, and keeps the closure red as it keeps the gate job's Claim red:
the review job issues a Stop after the commit's gate job passed, so without
it every check on the stopping commit would read done. Done is closure
green: it exits 0 when the Gate passed and no Stop is open, and 1 when it
hit, crashed or a Stop is open.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git, suppression_list
from payload.programs.dispositions_file import table_lines
from payload.programs.evidence.fields import RUNNER_FOLDER
from payload.programs.evidence.report import Outcome
from payload.programs.files import write_text
from payload.programs.gates import closure
from payload.programs.gates.gate import Diff
from payload.programs.generator.core import MANIFEST
from payload.programs.github import GhCli
from payload.programs.ledger.entry import rules_by_file
from payload.programs.ledger.program import entries_at
from payload.programs.runner.ci import open_stops, own_comment
from payload.programs.runner.claim import run_gate
from payload.programs.runner.comment import finalised
from payload.programs.runner.counter import ClaimRecord
from payload.programs.runner.program import GREEN, RED, ci_base

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from payload.programs.dispositions_file import Dispositions
    from payload.programs.evidence.report import GateRow
    from payload.programs.github import Comment, GitHub, PullRequest

CLOSURE_REPORT = f"{RUNNER_FOLDER}/closure-report.md"


@dataclass(frozen=True)
class ReviewLeft:
    """What the review left, and the Rules homed in each file, which its entries are set against.

    `dispositions` is None when no file was left or it could not be read;
    `rules` is None in a Legacy context, which has no trust ledger.
    """

    dispositions: Dispositions | None
    rules: Mapping[str, tuple[str, ...]] | None = None


def parse_diff(argv: Sequence[str], github: GitHub | None = None) -> Diff:
    """Return the Diff the command line asks for: from the base's merge base to HEAD.

    A command line naming no base diffs from the open pull request's, as the gate job does.
    """
    parser = argparse.ArgumentParser(prog="closure", description="Close the Ticket review.")
    parser.add_argument("home", type=Path, help="the context's home")
    parser.add_argument(
        "--base", help="the revision the diff runs from; the open pull request's base if not given"
    )
    arguments = parser.parse_args(argv)
    home: Path = arguments.home
    tip = git.head(home)
    return Diff(home, git.merge_base(home, arguments.base or ci_base(home, github), tip), tip)


def report_text(row: GateRow, left: ReviewLeft, stops: Sequence[str] = ()) -> str:
    """Return the closure report: the Gate's result, the open Stops, then every Disposition.

    A Gate that crashed on the dispositions file leaves none, as no file does.
    """
    failure = ["```text", *row.tail, "```", ""] if row.outcome is not Outcome.PASSED else []
    crashed = row.outcome is Outcome.CRASHED
    missing = (
        "The dispositions could not be read." if crashed else "No review left its dispositions."
    )
    dispositions = left.dispositions
    table = [missing, ""] if dispositions is None else table_lines(dispositions.entries, left.rules)
    lines = [
        "## Review closure",
        "",
        f"{row.row}: {row.outcome}",
        "",
        *failure,
        *_stop_lines(stops),
        "### Dispositions",
        "",
        *table,
    ]
    return "\n".join(lines).rstrip("\n") + "\n"


def _stop_lines(stops: Sequence[str]) -> list[str]:
    """Return the open Stops' section; none when no Stop is open."""
    if not stops:
        return []
    return ["### Open Stops", "", *(f"- {stop}" for stop in stops), ""]


def posted_report(github: GitHub, pull: PullRequest | None, tip: str) -> Comment | None:
    """Return CI's Gate-set comment on the commit; None with no pull request or no report."""
    if pull is None:
        return None
    return own_comment(github.comments(pull.number), ClaimRecord(tip, ()))


def finalise(github: GitHub, comment: Comment | None, section: str) -> bool:
    """Add the section to CI's Gate-set comment; whether there was one to finalise."""
    if comment is None:
        return False
    github.edit_comment(comment.id, finalised(comment.body, section))
    return True


def summary_lines(row: GateRow, stops: Sequence[str], *, posted: bool) -> list[str]:
    """Return what the program prints: the Gate's result, the open Stops, and where it reported."""
    verdict = "green" if _closes(row, stops) else "red"
    where = "the Evidence report finalised" if posted else "no Evidence report to finalise"
    return [
        f"$ {row.row}: {row.outcome}",
        *(f"  {line}" for line in row.tail if row.outcome is not Outcome.PASSED),
        *(f"stop open: {stop}" for stop in stops),
        f"closure: {verdict}; report at {CLOSURE_REPORT}, {where}",
    ]


def _closes(row: GateRow, stops: Sequence[str]) -> bool:
    """Whether the review closes: the Gate passed and no Stop is open."""
    return row.outcome is Outcome.PASSED and not stops


def rules_at(home: Path) -> dict[str, tuple[str, ...]] | None:
    """Return what the trust ledger sets each file against; None in a Legacy context."""
    if not (home / MANIFEST).is_file():
        return None
    return rules_by_file(entries_at(home))


def main(argv: Sequence[str], github: GitHub | None = None) -> int:
    """Run the closure job at the home `argv` names; 0 when the review closes, 1 when not."""
    diff = parse_diff(argv, github)
    github = github or GhCli(diff.home)
    pull = github.open_pull_request(git.branch(diff.home))
    stops = () if pull is None else open_stops(github, pull)
    suppression = suppression_list.read_at(diff.home, diff.base)
    row = run_gate(closure.GATE, diff, suppression)
    read = None if row.outcome is Outcome.CRASHED else closure.read_dispositions(diff.home)
    report = report_text(row, ReviewLeft(read, rules_at(diff.home)), stops)
    write_text(diff.home / CLOSURE_REPORT, report)
    posted = finalise(github, posted_report(github, pull, diff.tip), report)
    print("\n".join(summary_lines(row, stops, posted=posted)))  # noqa: T201 - the program's report
    return GREEN if _closes(row, stops) else RED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
