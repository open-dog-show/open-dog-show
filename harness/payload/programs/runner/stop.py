"""The Gate runner's `stop` command (ADR-0032): a typed Stop, its Handover, the ticket let go.

Run as `python -m payload.programs.runner.stop <context-home> <kind> --ticket <n>
--subject <name> --diagnosis <paragraph> [--hot-spot <text>]`. A loop ends
only through this command, never by the agent ending its turn, so the
Handover exists before the session does not. It posts the Handover on the
ticket, labels the ticket `stopped:<kind>` and unassigns it, so it leaves the
frontier until a human or a Storm reopens it. The Handover's counts and its
report are CI's, replayed from its comments on the branch's open pull
request; with no pull request, the local run log's prediction and the last
report the runner wrote at the home. The Handover posted is also kept in the
runner's folder, where a cap-reached one lifts the local runner's cap as it
lifts CI's. A Handover that is not whole, an empty subject or diagnosis, a
diagnosis of more than one paragraph, a Hot spot missing where the Storm is
the destination or given where it is not, is refused and nothing is posted.
The program exits 0 once posted and 2 on a refusal.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.evidence.report import REPORT
from payload.programs.files import read_bytes, write_text
from payload.programs.github import GhCli
from payload.programs.runner.ci import latest_report, ticket_history
from payload.programs.runner.counter import Source, ci_records, tally
from payload.programs.runner.handover import (
    HANDOVER,
    Handover,
    StopKind,
    Stopped,
    problems,
    render,
)
from payload.programs.runner.program import predicted

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.github import GitHub
    from payload.programs.runner.counter import Tally

POSTED, REFUSED = 0, 2


@dataclass(frozen=True)
class StopRequest:
    """What the agent, or the program that fired it, says about the Stop."""

    home: Path
    ticket: int
    kind: StopKind
    subject: str
    diagnosis: str
    hot_spot: str | None = None


@dataclass(frozen=True)
class Evidence:
    """The counts and the last Evidence report a Handover carries; no report when none was run."""

    tally: Tally
    report: str | None


def evidence(home: Path, github: GitHub) -> Evidence:
    """Return CI's counts and last report on the branch's pull request; the local ones without."""
    branch = git.branch(home)
    pull = github.open_pull_request(branch)
    if pull is None:
        report = read_bytes(home / REPORT)
        return Evidence(predicted(home), None if report is None else report.decode("utf-8"))
    comments = ticket_history(github, pull)
    records = ci_records(comments)
    counted = tally(branch, [record.failures for record in records], Source.CI)
    return Evidence(counted, latest_report(comments))


def handover_of(request: StopRequest, github: GitHub) -> Handover:
    """Return the Handover the request makes, with the counts, the last report and the commit."""
    found = evidence(request.home, github)
    return Handover(
        kind=request.kind,
        subject=request.subject,
        diagnosis=request.diagnosis,
        hot_spot=request.hot_spot,
        stopped=Stopped(git.branch(request.home), git.head(request.home)),
        tally=found.tally,
        report=found.report,
    )


def issue(github: GitHub, ticket: int, handover: Handover) -> None:
    """Post the Handover on the ticket, label it `stopped:<kind>` and unassign it."""
    github.comment(ticket, render(handover))
    github.add_label(ticket, handover.kind.label)
    github.unassign(ticket)


def keep(home: Path, handover: Handover) -> None:
    """Keep the posted Handover in the runner's folder at the home, for the local runner."""
    write_text(home / HANDOVER, render(handover))


def parse_request(argv: Sequence[str]) -> StopRequest:
    """Return the Stop the command line asks for."""
    parser = argparse.ArgumentParser(prog="stop", description="Issue a typed Stop.")
    parser.add_argument("home", type=Path, help="the context's home")
    parser.add_argument("kind", choices=[str(kind) for kind in StopKind], help="the Stop's kind")
    parser.add_argument("--ticket", type=int, required=True, help="the ticket's issue number")
    parser.add_argument("--subject", required=True, help="the Slice, Rule, Finding... by name")
    parser.add_argument("--diagnosis", required=True, help="one free paragraph")
    parser.add_argument("--hot-spot", help="the proposed Hot spot text, for a Storm Stop")
    arguments = parser.parse_args(argv)
    return StopRequest(
        home=arguments.home,
        ticket=arguments.ticket,
        kind=StopKind(arguments.kind),
        subject=arguments.subject,
        diagnosis=arguments.diagnosis,
        hot_spot=arguments.hot_spot,
    )


def main(argv: Sequence[str], github: GitHub | None = None) -> int:
    """Issue the Stop `argv` asks for, through `github`, the checkout's by default; 0 or 2."""
    request = parse_request(argv)
    github = github or GhCli(request.home)
    handover = handover_of(request, github)
    refusals = problems(handover)
    if refusals:
        print("stop: refused; nothing is posted:")  # noqa: T201 - the program's report
        print("\n".join(f"  {problem}" for problem in refusals))  # noqa: T201 - the program's report
        return REFUSED
    issue(github, request.ticket, handover)
    keep(request.home, handover)
    label = request.kind.label.name
    print(  # noqa: T201 - the program's report
        f"stop: {request.kind.glossary_name} on #{request.ticket}: Handover posted, "
        f"labelled {label}, unassigned; handed to {request.kind.destination}"
    )
    return POSTED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
