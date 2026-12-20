"""The Spec review at its command line (HAR-CLOSE-01, ADR-0030): run as a Slice ticket closes.

Run `python -m payload.programs.spec_review.program <context-home> <issue>`
on main when an issue closes, as the `harness-done` workflow does for a
Slice ticket. The closed Slice ticket names its Spec, the Feature ticket it
is a sub-issue of. Once every Slice the signed Spec lists has a Slice ticket
of the home's context and every one closed as completed, as its Slice pull
request's merge closes it, the review runs its three passes over the context as
main holds it (`passes.py`) and opens the Spec's Findings issue, titled
`Findings: <feature>`, labelled `findings`, a sub-issue of the Feature
ticket, with every hit raised as an item to dispose (`findings_issue.py`).
It runs once per Spec: a Spec that has its Findings issue is not reviewed
again. Two Slice tickets closing at once can each find the other closed and
open one apiece, so once it has opened its own the review reads the Spec's
sub-issues again and closes every Findings issue but the lowest-numbered, the
Spec's own, as not planned, a duplicate of it; whichever run gets there,
the same one stays. Before the issue opens, each hit whose file a Slice
ticket's merged pull request changed is written to the `scoreboard` branch
as an Escape of that ticket, the Spec review's source (HAR-SELF-01), so a
failed write opens nothing and a rerun writes the same records. An issue
that is no Slice ticket of the home's context, or a Spec still waiting on a
Slice, is said and left. A run that failed opens nothing,
and is run again by re-running its workflow run once the cause is fixed.

It exits 0 once the Findings issue is opened or there is nothing to review,
and 1 when the Translation on main is not whole or a read or write fails,
each reason printed.
"""

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.context_model import load_context_model
from payload.programs.escapes.program import write_escapes
from payload.programs.escapes.reading import EscapeReadError
from payload.programs.escapes.sources import merged_of, of_spec_review
from payload.programs.files import ModelFileError
from payload.programs.github import GhCli, GitHubError, Label
from payload.programs.region_manifest import ManifestError
from payload.programs.review.rule_lines import RuleFileError
from payload.programs.review.sources import ReviewInputError
from payload.programs.schemas import ModelInvalidError
from payload.programs.scoreboard import ScoreboardError
from payload.programs.slice_tickets.ticket import named_slice, named_spec
from payload.programs.spec_done.done import own_findings_issue, slice_tickets, slices_red
from payload.programs.spec_projection.feature import signed_spec
from payload.programs.spec_projection.spec import spec_slices
from payload.programs.spec_review.findings_issue import Review, is_findings_issue, render
from payload.programs.spec_review.passes import TranslationUnfinishedError, raised
from payload.programs.translation.refusals import TranslationError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.github import GitHub, Issue

REVIEWED, FAILED = 0, 1
DUPLICATE = (
    "A duplicate of #{own}, the Spec's Findings issue: two Slice tickets closed at once "
    "and the Spec review ran for each. Dispose the items there.\n"
)
FINDINGS = Label(
    "findings",
    "5319E7",
    "A Spec's Findings issue: the Spec review's hits, each disposed before it closes",
)


def review(home: Path, closed: int, github: GitHub) -> tuple[str, ...]:
    """Open the Findings issue of the closed Slice ticket's Spec once it is whole; return lines.

    Raises:
        TranslationUnfinishedError: the Translation on main is not whole.
    """
    ticket = github.read_issue(closed)
    named, spec = named_slice(ticket.body), named_spec(ticket.body)
    context = load_context_model(home).name
    if named is None or spec is None or named.context != context:
        return (f"#{closed} is no Slice ticket of {context}",)
    feature = github.read_issue(spec)
    subs = github.sub_issues(spec)
    reviewed = own_findings_issue(subs)
    if reviewed is not None:
        return (f"#{spec} has its Findings issue, #{reviewed.number}",)
    waiting = waiting_on(feature, subs, context)
    if waiting:
        return waiting
    commit = git.head(home)
    hits = raised(home, commit)
    numbers = {state.number for state in slice_tickets(subs, context)}
    merged = merged_of(home, github, [sub for sub in subs if sub.number in numbers])
    escaped = write_escapes(home, github, of_spec_review(merged, hits, commit))
    body = render(Review(spec, context, commit), hits)
    number = github.open_issue(f"Findings: {feature.title}", body, FINDINGS)
    github.add_sub_issue(spec, number)
    opened = f"opened #{number}, the Findings issue of #{spec}, with {len(hits)} items raised"
    return (*escaped, opened, *close_duplicates(spec, github))


def close_duplicates(spec: int, github: GitHub) -> tuple[str, ...]:
    """Close every open Findings issue of the Spec but its own as a duplicate; return lines."""
    subs = github.sub_issues(spec)
    own = own_findings_issue(subs)
    if own is None:
        return ()
    duplicates = [
        sub.number
        for sub in subs
        if sub.number != own.number and is_findings_issue(sub.body) and not sub.closed
    ]
    for number in duplicates:
        github.comment(number, DUPLICATE.format(own=own.number))
        github.close_as_not_planned(number)
    return tuple(f"closed #{number}, a duplicate of #{own.number}" for number in duplicates)


def waiting_on(feature: Issue, subs: Sequence[Issue], context: str) -> tuple[str, ...]:
    """Return each Slice the Spec still waits on, one line each; none once every one is done.

    A Slice the signed Spec lists waits while it has no Slice ticket of the
    context among the Feature ticket's sub-issues, or while its ticket is not
    closed as completed (`spec_done/done.py`).
    """
    slices = spec_slices(signed_spec(feature.body) or "")
    found = slices_red(slices, slice_tickets(subs, context))
    return tuple(f"#{feature.number} waits: {line}" for line in found)


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="spec_review", description=__doc__.split("\n")[0])
    parser.add_argument("home", type=Path, help="the context's home, holding its models")
    parser.add_argument("issue", type=int, help="the issue that closed")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, github: GitHub | None = None) -> int:
    """Run the Spec review `argv` asks for; return 0 once done, 1 when it failed."""
    arguments = _arguments(argv)
    port = github or GhCli(arguments.home)
    try:
        lines = review(arguments.home, arguments.issue, port)
    except (
        TranslationUnfinishedError,
        TranslationError,
        EscapeReadError,
        ReviewInputError,
        RuleFileError,
        ScoreboardError,
        ModelFileError,
        ModelInvalidError,
        ManifestError,
        GitHubError,
        git.GitError,
    ) as failed:
        print(f"spec review: {failed}", file=sys.stderr)  # noqa: T201 - what failed
        return FAILED
    for line in lines:
        print(f"spec review: {line}")  # noqa: T201 - what was done
    return REVIEWED


if __name__ == "__main__":
    sys.exit(main())
