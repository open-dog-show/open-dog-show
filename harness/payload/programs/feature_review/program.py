"""The Feature review at its command line (ADR-0044): the Review sheet, entries and departures.

Run `python -m payload.programs.feature_review.program <command> <context-home> ...`
in the checkout whose repository holds the issues:

- `sheet <home>`, run by the `harness-review-sheet` workflow on the
  integration workflow's green run on main, and again as a Findings issue or
  an Effort ticket is edited or commented on. A Spec's Feature review is due
  once its own Findings issue is open and the latest finished integration run
  on main is green at the commit the Spec review read or one after it, the
  harness's deploy (ADR-0073). For each one due in the home's context, the
  Review sheet (HAR-CLOSE-02) is posted on the Findings issue, or the one CI
  posted is regenerated in place, its ticked Rules kept.
- `propose <home> <effort> <capability> <impact> <context> <raised-by>`
  writes a proposed Feature entry onto the Effort ticket, from a storm or a
  Feature review.
- `decide <home> <effort> <entry> built|deferred|struck <reason>` decides
  an entry once (HAR-CLOSE-05).
- `depart <home> <findings-issue> <rule-or-scenario> <what-was-seen>` raises
  a departure of the running product on the Findings issue (HAR-CLOSE-04).

It exits 0 once done and 1 when a read or write fails or the issue cannot
take the write, each reason printed.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.context_model import load_context_model
from payload.programs.feature_cut.tickets import feature_context
from payload.programs.feature_review.entries import (
    Decision,
    EntryError,
    NewEntry,
    Ruling,
    decided,
    proposed,
)
from payload.programs.feature_review.reading import Due, Main, sheet
from payload.programs.feature_review.sheet import marker, render, ticked
from payload.programs.files import ModelFileError
from payload.programs.github import GhCli, GitHubError
from payload.programs.journeys import DIRECTORY as JOURNEYS
from payload.programs.journeys import parse_journeys, read_journey_documents
from payload.programs.runner.counter import CI_AUTHOR
from payload.programs.runner.integration import INTEGRATION_WORKFLOW
from payload.programs.schemas import Mode, ModelInvalidError
from payload.programs.spec_done.done import own_findings_issue
from payload.programs.spec_projection.feature import storm_input
from payload.programs.spec_review.findings_issue import (
    Departure,
    FindingsIssueError,
    departed,
    reviewed_commit,
    reviewed_spec,
)
from payload.programs.spec_review.program import FINDINGS

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.github import Comment, GitHub, Issue, WorkflowRun
    from payload.programs.journeys import Journey

DONE, FAILED = 0, 1


@dataclass(frozen=True)
class Posting:
    """A Review sheet to post: the Findings issue it goes on, its Spec, and its body."""

    findings: int
    spec: int
    body: str


def sheets(home: Path, github: GitHub) -> tuple[str, ...]:
    """Post or regenerate the Review sheet of every Spec of the home's context that is due.

    A sheet once posted is regenerated on every run, red main or not; the
    first is posted only once a green integration run covers the review. The
    posted sheet is read again after the tracker's other reads, just before
    the edit, so a box ticked meanwhile is kept.
    """
    run = github.latest_run(INTEGRATION_WORKFLOW)
    main = Main(load_context_model(home), _journeys(home))
    lines = []
    for findings in github.open_issues(FINDINGS.name):
        due = _due(findings, main, github)
        if due is None:
            continue
        if not _deployed(home, findings, run) and _earlier(due, github) is None:
            lines.append(f"#{findings.number} waits for a green integration run since its review")
            continue
        read = sheet(main, due, github)
        earlier = _earlier(due, github)
        kept = ticked(earlier.body) if earlier is not None else frozenset()
        body = render(read, kept)
        lines.append(_post(Posting(findings.number, due.spec.number, body), earlier, github))
    return tuple(lines) or ("no Feature review of the context is due",)


def propose(effort: int, new: NewEntry, github: GitHub) -> str:
    """Write the proposed Feature entry onto the Effort ticket; return what was done."""
    body, entry = proposed(github.read_issue(effort).body, new)
    github.edit_issue(effort, body)
    return f"proposed E{entry.number} on #{effort}"


def decide(effort: int, ruling: Ruling, github: GitHub) -> str:
    """Decide the Effort ticket's entry as ruled, with its reason; return what was done."""
    github.edit_issue(effort, decided(github.read_issue(effort).body, ruling))
    return f"decided E{ruling.entry} on #{effort}: {ruling.decision}"


def depart(findings: int, departure: Departure, github: GitHub) -> str:
    """Raise the departure on the Spec's own open Findings issue; return what was done.

    A closed issue would never be held by HAR-CLOSE-07 again, and a duplicate
    is not the Spec's, so neither takes one. The body is read again once that
    is checked, just before the write, so a disposition written meanwhile is kept.

    Raises:
        FindingsIssueError: the issue is no Findings issue, is closed, or is a duplicate.
    """
    issue = github.read_issue(findings)
    spec = reviewed_spec(issue.body)
    if spec is None:
        msg = f"#{findings} is no Findings issue"
        raise FindingsIssueError(msg)
    own = own_findings_issue(github.sub_issues(spec))
    if issue.closed or own is None or own.number != findings:
        msg = f"#{findings} is closed or a duplicate, not the open Findings issue of #{spec}"
        raise FindingsIssueError(msg)
    body, number = departed(github.read_issue(findings).body, departure)
    github.edit_issue(findings, body)
    return f"raised F{number} on #{findings}"


def _due(findings: Issue, main: Main, github: GitHub) -> Due | None:
    """Return the Findings issue's Spec when it is the Spec's own and of the home's context."""
    spec = reviewed_spec(findings.body)
    if spec is None:
        return None
    own = own_findings_issue(github.sub_issues(spec))
    feature = github.read_issue(spec)
    if own is None or own.number != findings.number:
        return None
    if feature_context(storm_input(feature.body)) != main.model.name:
        return None
    return Due(feature, findings)


def _deployed(home: Path, findings: Issue, run: WorkflowRun | None) -> bool:
    """Whether the latest finished integration run on main is green at or after the review."""
    reviewed = reviewed_commit(findings.body)
    if run is None or not run.succeeded or reviewed is None:
        return False
    return git.is_ancestor(home, reviewed, run.commit)


def _earlier(due: Due, github: GitHub) -> Comment | None:
    """Return the Review sheet CI already posted on the Spec's Findings issue, or None.

    A comment someone else opened with the marker is not the sheet: its ticks
    would be taken as the human's, and its author could still edit it.
    """
    opening = marker(due.spec.number)
    return next(
        (
            c
            for c in github.comments(due.findings.number)
            if c.author == CI_AUTHOR and c.body.startswith(opening)
        ),
        None,
    )


def _post(posting: Posting, earlier: Comment | None, github: GitHub) -> str:
    """Post the sheet, or edit the one posted in place when it changed; return what was done."""
    on = f"the Review sheet of #{posting.spec} on #{posting.findings}"
    if earlier is None:
        github.comment(posting.findings, posting.body)
        return f"posted {on}"
    if earlier.body.replace("\r\n", "\n") == posting.body:
        return f"{on} is current"
    github.edit_comment(earlier.id, posting.body)
    return f"regenerated {on}"


def _journeys(home: Path) -> tuple[Journey, ...]:
    directory = home / JOURNEYS
    if not directory.is_dir():
        return ()
    return parse_journeys(read_journey_documents(directory), Mode.DRAFT)


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="feature_review", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("sheet").add_argument("home", type=Path)
    entry = commands.add_parser("propose")
    entry.add_argument("home", type=Path)
    entry.add_argument("effort", type=int)
    for name in ("capability", "impact", "context", "raised_by"):
        entry.add_argument(name)
    decision = commands.add_parser("decide")
    decision.add_argument("home", type=Path)
    decision.add_argument("effort", type=int)
    decision.add_argument("entry", type=lambda text: int(text.removeprefix("E")))
    decision.add_argument("decision", type=Decision, choices=list(Decision))
    decision.add_argument("reason")
    departure = commands.add_parser("depart")
    departure.add_argument("home", type=Path)
    departure.add_argument("findings", type=int)
    departure.add_argument("where")
    departure.add_argument("seen")
    return parser.parse_args(argv)


def _run(arguments: argparse.Namespace, github: GitHub) -> tuple[str, ...]:
    if arguments.command == "sheet":
        return sheets(arguments.home, github)
    if arguments.command == "propose":
        new = NewEntry(
            arguments.capability, arguments.impact, arguments.context, arguments.raised_by
        )
        return (propose(arguments.effort, new, github),)
    if arguments.command == "decide":
        ruling = Ruling(arguments.entry, arguments.decision, arguments.reason)
        return (decide(arguments.effort, ruling, github),)
    return (depart(arguments.findings, Departure(arguments.where, arguments.seen), github),)


def main(argv: Sequence[str] | None = None, github: GitHub | None = None) -> int:
    """Run the command `argv` names; return 0 once done, 1 when it failed."""
    arguments = _arguments(argv)
    port = github or GhCli(arguments.home)
    try:
        lines = _run(arguments, port)
    except (
        GitHubError,
        git.GitError,
        EntryError,
        FindingsIssueError,
        ModelFileError,
        ModelInvalidError,
    ) as failed:
        print(f"feature review: {failed}", file=sys.stderr)  # noqa: T201 - what failed
        return FAILED
    for line in lines:
        print(f"feature review: {line}")  # noqa: T201 - what was done
    return DONE


if __name__ == "__main__":
    sys.exit(main())
