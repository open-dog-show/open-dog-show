"""The Ticket review in CI (ADR-0030, ADR-0032): the review job's run, a Claim CI counts.

Run as `python -m payload.programs.review.ci <context-home> --survivors <file>
[--base <revision>] [--implemented-by <model>]` by the push workflow's review
job, at the pushed commit, with the workflow's own token, once the gate and
mutation jobs are green. It runs the review `program.py` runs, read from CI's
comments rather than the local run log. It reviews only a commit whose
Gate-set Claim CI recorded failed on nothing and for which the mutation job
wrote its survivors file, so a red commit is skipped: nothing is asked and no
Claim is counted. A commit whose review Claim CI recorded is not reviewed
again: a rerun rewrites what that review left from its comment, which
carries its dispositions on a hidden line, and asks no model. A branch with
no open pull request has no Claim to count. A Legacy context's intent is
the text of each ticket the pull request closes. The attempts on each
Failure identity are counted on from CI's comments, and a Finding the last
earlier review failed on that this one does not report is left fixed.

A standing disposition that fires a Stop, a Survivor's missing Scenario
proved by its Verifier, issues it: its Handover is posted on each ticket the
pull request closes, the ticket labelled `stopped:<kind>` and unassigned, and
the Finding is left a stop. The run writes what the local review writes and
the review report, `.gate-runner/review-report.md`, the job's check summary,
and posts that report on the pull request as the review's own comment, with
its dispositions, closed by a Claim record marked as a review's, which the
gate job's counter replays beside its own. Before the comment is posted, each
Finding record, each ticket's Ticket record with the review's Claim
counted, and a Stop routed Touchpoint per Handover on its tickets, those the
review issued among them, since a Handover the workflow's token posts raises
no event for the tracker-event workflow to see, is written to the
`scoreboard` branch in one commit, stamped with the
Payload version, so a failed write or post leaves no Claim and a rerun
reviews again under the same keys. The program exits 0 once the review ran, its Claim
green or red, since the closure job judges what is left open, and 2 when it
is skipped, refused or fails.
"""

import argparse
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git, scoreboard, touchpoints
from payload.programs.dispositions_file import (
    DISPOSITIONS,
    LINE_OPEN,
    Dispositions,
    dispositions_in,
    dispositions_line,
    dispositions_text,
    table_lines,
)
from payload.programs.evidence.fields import RUNNER_FOLDER
from payload.programs.files import write_text
from payload.programs.gates.gate_set import GATES
from payload.programs.github import GhCli, GitHubError
from payload.programs.headless.step import ModelUnavailableError
from payload.programs.review.disposed import Closing, disposed
from payload.programs.review.program import (
    FAILURES,
    PASSED,
    REFUSED,
    ReviewRequest,
    closing_of,
    failures_of,
    perform,
    report_lines,
    stop_kind,
    write_run,
)
from payload.programs.review.records import scoreboard_record
from payload.programs.review.sources import Given
from payload.programs.runner import caps, stop
from payload.programs.runner.ci import (
    latest_report,
    own_comment,
    post,
    step_models,
    ticket_history,
    tickets_read,
)
from payload.programs.runner.counter import (
    RECORD_OPEN,
    ClaimRecord,
    Source,
    ci_records,
    last_scenarios,
    record_line,
    recorded,
    replay,
    tally,
)
from payload.programs.runner.handover import Handover, StopKind, Stopped, problems
from payload.programs.runner.mutation import read_survivors
from payload.programs.runner.program import ci_base, refused
from payload.programs.runner.records import CountedClaim, declared_rows, ticket_records
from payload.programs.touchpoints import stops_routed

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.github import Comment, GitHub, PullRequest
    from payload.programs.headless.claude import Headless
    from payload.programs.review.program import ReviewRun
    from payload.programs.review.records import FindingRecord
    from payload.programs.runner.counter import Tally
    from payload.programs.scoreboard import Record

REVIEW_REPORT = f"{RUNNER_FOLDER}/review-report.md"
SKIPPED = "review (CI): skipped"


@dataclass(frozen=True)
class Job:
    """What the review job is run with: the context's home, its base, the files it is handed.

    `survivors` is the survivors file the mutation job uploaded; `implementing`
    the model the implement run ran on, None for the `implement` assignment's.
    """

    home: Path
    base: str
    survivors: Path
    implementing: str | None = None


@dataclass(frozen=True)
class Tracked:
    """The pull request the review is on, CI's comments on its tickets, and their Claim records."""

    pull: PullRequest
    history: tuple[Comment, ...]
    records: tuple[ClaimRecord, ...]


@dataclass(frozen=True)
class Reviewed:
    """One review in CI: what it did, and its records and what its Dispositions come from."""

    done: ReviewRun
    closing: Closing

    def left(self, stopped: frozenset[str]) -> Dispositions:
        """Return the Dispositions the review leaves, `stopped` naming each Finding stopped."""
        diff = self.done.diff
        return Dispositions(diff.base, diff.tip, disposed(replace(self.closing, stopped=stopped)))


@dataclass(frozen=True)
class Stopping:
    """A standing disposition its Verifier proved that fires a Stop, and the Stop's kind."""

    record: FindingRecord
    kind: StopKind


@dataclass(frozen=True)
class Evidence:
    """What a Stop the review fires carries beside its Finding, and the tickets it goes on.

    `report` is the last Evidence report CI posted, None when it posted none.
    """

    tickets: tuple[int, ...]
    counted: Tally
    report: str | None


@dataclass(frozen=True)
class Closed:
    """A review in CI once its Stops are issued: the Dispositions left, the counts and caps.

    `notes` says what each Stop did; `cap` why the counts reach a cap, if they do.
    """

    reviewed: Reviewed
    left: Dispositions
    counted: Tally
    notes: tuple[str, ...]
    cap: tuple[str, ...]


def parse_job(argv: Sequence[str], github: GitHub | None = None) -> Job:
    """Return the review job the command line asks for.

    A command line naming no base diffs from the open pull request's, as the gate job does.
    """
    parser = argparse.ArgumentParser(prog="review-ci", description="Run the review job.")
    parser.add_argument("home", type=Path, help="the context's home, the target's root")
    parser.add_argument(
        "--base", help="the revision the diff runs from; the open pull request's base if not given"
    )
    parser.add_argument(
        "--survivors", type=Path, required=True, help="the mutation job's survivors file"
    )
    parser.add_argument("--implemented-by", help="the model the implement run ran on")
    arguments = parser.parse_args(argv)
    base = arguments.base or ci_base(arguments.home, github)
    return Job(arguments.home, base, arguments.survivors, arguments.implemented_by)


def skipped(records: Sequence[ClaimRecord], tip: str, *, survivors: bool) -> tuple[str, ...]:
    """Return why the job does not review `tip`; none when it may.

    The gate job's Claim on it must have failed on nothing, and the mutation
    job must have written its survivors file, which `survivors` says.
    """
    gate = recorded(records, tip, review=False)
    failed = 0 if gate is None else len(gate.failures)
    reasons = (
        (gate is None, f"{SKIPPED}; CI recorded no Claim of the Gate set at {tip}"),
        (failed > 0, f"{SKIPPED}; the gate job's Claim at {tip} failed on {failed} identities"),
        (not survivors, f"{SKIPPED}; the mutation job wrote no survivors file at {tip}"),
    )
    return next(((why,) for holds, why in reasons if holds), ())


def ticket_text(github: GitHub, pull: PullRequest) -> str:
    """Return the text of each ticket the pull request closes: a Legacy review's intent."""
    issues = [github.read_issue(ticket) for ticket in pull.tickets]
    return "\n\n".join(
        f"# {issue.title}\n\n{issue.body}" if issue.title else issue.body for issue in issues
    )


def request_of(job: Job, github: GitHub, pull: PullRequest) -> ReviewRequest:
    """Return the review the job runs: its Survivors read, and the tickets' text as given."""
    text = job.survivors.read_text(encoding="utf-8")
    given = Given(ticket_text(github, pull), tuple(s.hit for s in read_survivors(text)))
    return ReviewRequest(job.home, job.base, git.head(job.home), given, job.implementing)


def review(request: ReviewRequest, tracked: Tracked, headless: Headless | None) -> Reviewed:
    """Run the review, its attempts counted on from CI's records and fixes read from its last."""
    done = perform(request, headless)
    branch = git.branch(request.home)
    earlier = [r for r in tracked.records if r.key != (request.tip, True)]
    seen = tally(branch, [r.failures for r in earlier], Source.CI)
    last = next((r for r in reversed(earlier) if r.review), None)
    closing = closing_of(done, dict(seen.failures), () if last is None else last.failures)
    return Reviewed(done, closing)


def stopping(reviewed: Reviewed) -> tuple[Stopping, ...]:
    """Return each standing disposition its Verifier proved that fires a Stop, with its kind."""
    return tuple(
        Stopping(record, kind)
        for record in reviewed.closing.records
        if (kind := stop_kind(record)) is not None
    )


def handover_of(fired: Stopping, evidence: Evidence) -> Handover:
    """Return the Handover a Stop-firing disposition posts: the hit, its reason, the evidence."""
    record = fired.record
    finding = record.verified.finding
    claim = " ".join(finding.claim.split())
    hit = None if finding.candidate is None else finding.candidate.hit
    where = finding.file if hit is None else f"{finding.file}: {hit.reason}"
    return Handover(
        kind=fired.kind,
        subject=record.identity,
        diagnosis=claim,
        hot_spot=f"{where}. {fired.kind.glossary_name}: {claim}",
        stopped=Stopped(evidence.counted.branch, record.tip),
        tally=evidence.counted,
        report=evidence.report,
    )


def issue_stops(
    github: GitHub, reviewed: Reviewed, evidence: Evidence
) -> tuple[list[str], frozenset[str]]:
    """Issue each Stop a disposition fires on every ticket; return what it says and who stopped.

    A Handover that is not whole is not posted, and its Finding stays open.
    """
    lines: list[str] = []
    stopped: set[str] = set()
    for fired in stopping(reviewed):
        handover = handover_of(fired, evidence)
        identity = fired.record.identity
        refusals = problems(handover)
        if refusals or not evidence.tickets:
            why = "; ".join(refusals) or "the pull request closes no ticket"
            lines.append(f"stop: not issued for {identity}: {why}")
            continue
        for ticket in evidence.tickets:
            stop.issue(github, ticket, handover)
            lines.append(f"stop: {handover.kind.glossary_name} on #{ticket} for {identity}")
        stopped.add(identity)
    return lines, frozenset(stopped)


def report_text(closed: Closed) -> str:
    """Return the review report: the verdict, the counts and caps, what it found and left."""
    done, counted = closed.reviewed.done, closed.counted
    standing = sum(1 for v in done.review.verified if v.fails)
    verdict = (
        f"**Red**: {standing} standing Findings ask for work."
        if done.review.fails
        else "**Green**: no standing Finding asks for work."
    )
    lines = [
        "# Ticket review",
        "",
        verdict,
        "",
        f"Base `{done.diff.base}`, tip `{done.diff.tip}`.",
        "",
        (
            f"Claim {counted.claims} on `{counted.branch}`, {counted.source}: "
            f"{counted.failing} failing."
        ),
        "",
        *(f"Cap reached: {reason}." for reason in closed.cap),
        *([""] if closed.cap else []),
        "```text",
        *report_lines(done, closed.reviewed.closing.records),
        *closed.notes,
        "```",
        "",
        "## Dispositions",
        "",
        *table_lines(closed.left.entries),
    ]
    return "\n".join(lines).rstrip("\n") + "\n"


def report_of(body: str) -> str:
    """Return the review report a review comment holds, its hidden lines left out."""
    lines = body.splitlines()
    kept = [line for line in lines if not line.startswith((RECORD_OPEN, LINE_OPEN))]
    return "\n".join(kept).rstrip("\n") + "\n"


def restore(job: Job, github: GitHub, pull: PullRequest) -> int:
    """Rewrite what the commit's one review left from its comment, asking no model again.

    A rerun of the workflow on a reviewed commit gives the closure job its
    dispositions back; a comment that carries none is refused.
    """
    tip = git.head(job.home)
    comment = own_comment(github.comments(pull.number), ClaimRecord(tip, (), review=True))
    left = None if comment is None else dispositions_in(comment.body)
    if comment is None or left is None:
        print(f"review (CI): refused; {tip} is reviewed already; a new review needs a new commit")  # noqa: T201 - why
        return REFUSED
    write_text(job.home / DISPOSITIONS, dispositions_text(left))
    write_text(job.home / REVIEW_REPORT, report_of(comment.body))
    print(f"review (CI): {tip} is reviewed already; its dispositions are restored from its comment")  # noqa: T201 - what it did
    return PASSED


def review_records(reviewed: Reviewed, counted: CountedClaim) -> list[Record]:
    """Return the review's Scoreboard records: each Finding's, and each ticket's record.

    The review's Claim is counted after the gate job's on the same commit, so
    it rewrites each Ticket record, which then holds the commit's every Claim.
    """
    findings = [scoreboard_record(record) for record in reviewed.closing.records]
    return [*findings, *ticket_records(counted, declared_rows(GATES))]


def ci_review(job: Job, github: GitHub, headless: Headless | None) -> int:
    """Review the pushed commit where the jobs before it are green; post and count its Claim."""
    branch, tip = git.branch(job.home), git.head(job.home)
    pull = github.open_pull_request(branch)
    if pull is None:
        print(f"{SKIPPED}; no open pull request on {branch}, so no Claim is counted")  # noqa: T201 - why
        return REFUSED
    history = ticket_history(github, pull)
    tracked = Tracked(pull, history, ci_records(history))
    why = skipped(tracked.records, tip, survivors=job.survivors.is_file())
    if why:
        print("\n".join(why))  # noqa: T201 - why the review is skipped
        return REFUSED
    if recorded(tracked.records, tip, review=True) is not None:
        return restore(job, github, pull)
    reviewed = review(request_of(job, github, pull), tracked, headless)
    claim = ClaimRecord(tip, failures_of(reviewed.closing.records), review=True)
    counted = replay(branch, tracked.records, claim)
    evidence = Evidence(pull.tickets, counted, latest_report(history))
    notes, stopped = issue_stops(github, reviewed, evidence)
    cap = caps.reached(counted, caps.load_caps())
    closed = Closed(reviewed, reviewed.left(stopped), counted, tuple(notes), cap)
    write_run(reviewed.done, reviewed.closing.records, closed.left)
    claimed = CountedClaim(
        pull,
        tip,
        counted,
        tickets_read(job.home, github, pull),
        step_models(job.home, job.implementing),
        last_scenarios(tracked.records),
    )
    routed = [
        seen for ticket in pull.tickets for seen in stops_routed(ticket, github.comments(ticket))
    ]
    records = [*review_records(reviewed, claimed), *touchpoints.records(routed)]
    scoreboard.write(github, records, scoreboard.ci_stamp())
    report = report_text(closed)
    write_text(job.home / REVIEW_REPORT, report)
    post(github, pull.number, f"{report}\n{dispositions_line(closed.left)}\n{record_line(claim)}\n")
    print(report)  # noqa: T201 - the program's report
    return PASSED


def main(
    argv: Sequence[str], github: GitHub | None = None, headless: Headless | None = None
) -> int:
    """Run the review job at the home `argv` names; 0 once it ran, 2 skipped, refused or failed."""
    job = parse_job(argv, github)
    dirty = refused(job.home)
    if dirty:
        print("review (CI): refused; the checkout is not clean")  # noqa: T201 - why
        return REFUSED
    try:
        return ci_review(job, github or GhCli(job.home), headless)
    except ModelUnavailableError as halted:
        print(f"model unavailable: {halted}", file=sys.stderr)  # noqa: T201 - the halt
        return REFUSED
    except (*FAILURES, GitHubError) as failed:
        print(f"review failed: {failed}", file=sys.stderr)  # noqa: T201 - why
        return REFUSED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
