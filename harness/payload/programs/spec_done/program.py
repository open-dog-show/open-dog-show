"""spec-done at its command line (ADR-0030, ADR-0032): a closed Spec or Findings issue judged.

Run `python -m payload.programs.spec_done.program <context-home> <issue>`
when an issue closes, as the `harness-done` workflow does for a Spec and a
Findings issue; `<context-home>` sits in the checkout of main, with its
history, whose repository holds the issue.

- A Spec's own Findings issue closed with a raised item undisposed is
  reopened, with a comment naming each item (HAR-CLOSE-07); an item disposed
  `suppressed` is disposed only once the Suppression list on main keys it.
  Closed with every item disposed, each item's disposition is printed with
  who closed the issue, who judged them. Each close, red or done, is written
  to the Scoreboard as a Touchpoint on the Spec, waiting since the issue was
  last put to the human, its opening or the reopen before the close. A
  duplicate the Spec review closed is left.
- A Spec, a Feature ticket labelled `signed`, has its Definition of done
  computed from the tracker and main (`done.py`): its Slice tickets, its
  Findings issue, the latest finished integration run on main and the repair
  tickets open for its journeys. Closed while red, it is reopened, with a
  comment naming each condition that fails. An open Spec is only judged, and
  the state printed.
- Any other issue is left.

It exits 0 when the issue is done or is no Spec or Findings issue, and 1
when it is red, or a read or write fails, each reason printed.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git, scoreboard, suppression_list, touchpoints
from payload.programs.feature_cut.tickets import feature_context
from payload.programs.github import GhCli, GitHubError
from payload.programs.runner.integration import INTEGRATION_WORKFLOW
from payload.programs.runner.repair import REPAIR, red_journey
from payload.programs.scoreboard import ScoreboardError
from payload.programs.spec_done.done import (
    FindingsState,
    IntegrationRun,
    SpecState,
    own_findings_issue,
    red,
    slice_tickets,
)
from payload.programs.spec_projection.feature import feature, signed_spec, storm_input
from payload.programs.spec_projection.program import SIGNED_LABEL
from payload.programs.spec_projection.spec import spec_slices
from payload.programs.spec_review.findings_issue import (
    disposition_of,
    is_findings_issue,
    items,
    reviewed_commit,
    reviewed_spec,
    undisposed,
)
from payload.programs.suppression_list import SuppressionListError
from payload.programs.touchpoints import findings_closed

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.github import GitHub, Issue

DONE, RED = 0, 1
REOPENED = "reopened"
SPEC_REOPENED = "spec-done reopened this Spec: its Definition of done is red."
FINDINGS_REOPENED = (
    "HAR-CLOSE-07 reopened this Findings issue: every raised item is disposed before it closes."
)


@dataclass(frozen=True)
class Judged:
    """What judging an issue found: each reason it is red, and each disposition it records."""

    reasons: tuple[str, ...] = ()
    record: tuple[str, ...] = ()


def judge(home: Path, number: int, github: GitHub) -> Judged:
    """Judge the issue as a Findings issue or a Spec, reopening it when it closed red.

    Returns each reason it is red, none when it is done or neither kind, and
    for a Findings issue closed done each item's disposition and who judged it.
    """
    issue = github.read_issue(number)
    verdict = _verdict(home, issue, github)
    if verdict is None:
        return Judged()
    said, reasons = verdict
    if reasons and issue.closed:
        github.reopen_issue(number)
        github.comment(number, "\n".join([said, "", *(f"- {r}" for r in reasons)]) + "\n")
    findings_closed_now = issue.closed and said == FINDINGS_REOPENED
    if findings_closed_now:
        record_close(issue, github)
    if reasons:
        return Judged(reasons)
    if findings_closed_now:
        return Judged(record=dispositions(issue))
    return Judged()


def record_close(findings: Issue, github: GitHub) -> None:
    """Write the Findings issue's close, red or done, waiting since it was last put to the human."""
    reopened = [event.at for event in github.events(findings.number) if event.kind == REOPENED]
    seen = findings_closed(findings, reviewed_spec(findings.body), reopened)
    scoreboard.write(github, touchpoints.records([seen]), scoreboard.ci_stamp())


def dispositions(issue: Issue) -> tuple[str, ...]:
    """Return each item's disposition, one line each, with who closed the issue, who judged."""
    judged = f"@{issue.closed_by}" if issue.closed_by else "an unknown hand"
    return tuple(
        f"F{item.number} `{item.file}` disposed `{named.name}`, judged by {judged}: "
        f"{item.disposition}"
        for item in items(issue.body)
        if (named := disposition_of(item)) is not None
    )


def _verdict(home: Path, issue: Issue, github: GitHub) -> tuple[str, tuple[str, ...]] | None:
    """Return what a red close of the issue says and each reason it is red; None if neither kind.

    A Findings issue that is not its Spec's own, a duplicate, is neither.
    """
    if is_findings_issue(issue.body):
        spec = reviewed_spec(issue.body)
        own = None if spec is None else own_findings_issue(github.sub_issues(spec))
        if own is None or own.number != issue.number:
            return None
        return FINDINGS_REOPENED, undisposed(issue.body, _suppression(home))
    if SIGNED_LABEL.name in github.labels(issue.number):
        return SPEC_REOPENED, red(spec_state(home, issue, github))
    return None


def spec_state(home: Path, spec: Issue, github: GitHub) -> SpecState:
    """Return what the Spec's Definition of done is read from, as the tracker and main hold it."""
    context = feature_context(storm_input(spec.body))
    subs = github.sub_issues(spec.number)
    findings = own_findings_issue(subs)
    return SpecState(
        slices=spec_slices(signed_spec(spec.body) or ""),
        tickets=slice_tickets(subs, context),
        findings=None
        if findings is None
        else FindingsState(findings.number, findings.closed, findings.body),
        suppression=_suppression(home),
        journeys=feature(spec).journeys,
        integration=_integration(home, findings, github),
        red=frozenset(
            journey
            for repair in github.open_issues(REPAIR.name)
            if (journey := red_journey(repair.title)) is not None
        ),
    )


def _suppression(home: Path) -> suppression_list.SuppressionList:
    return suppression_list.read_at(home, git.head(home))


def _integration(home: Path, findings: Issue | None, github: GitHub) -> IntegrationRun | None:
    """Return the latest finished integration run on main, against the commit the review read."""
    run = github.latest_run(INTEGRATION_WORKFLOW)
    if run is None:
        return None
    reviewed = None if findings is None else reviewed_commit(findings.body)
    since = reviewed is not None and git.is_ancestor(home, reviewed, run.commit)
    return IntegrationRun(run.commit, green=run.succeeded, since_review=since)


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="spec_done", description=__doc__.split("\n")[0])
    parser.add_argument("home", type=Path, help="the context's home, in the checkout of main")
    parser.add_argument("issue", type=int, help="the issue to judge, the one that closed")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, github: GitHub | None = None) -> int:
    """Judge the issue `argv` names; return 0 when it is done or neither kind, 1 when red."""
    arguments = _arguments(argv)
    port = github or GhCli(arguments.home)
    try:
        judged = judge(arguments.home, arguments.issue, port)
    except (GitHubError, git.GitError, SuppressionListError, ScoreboardError) as failed:
        print(f"spec-done: {failed}", file=sys.stderr)  # noqa: T201 - what failed
        return RED
    for line in judged.record:
        print(f"spec-done: #{arguments.issue} {line}")  # noqa: T201 - the disposition record
    if not judged.reasons:
        print(f"spec-done: #{arguments.issue}: nothing red")  # noqa: T201 - the verdict
        return DONE
    for reason in judged.reasons:
        print(f"spec-done: #{arguments.issue} is red: {reason}")  # noqa: T201 - why it is red
    return RED


if __name__ == "__main__":
    sys.exit(main())
