"""The Gate runner in CI (ADR-0032): one Claim on the pushed commit, counted from CI's comments.

Run as `python -m payload.programs.runner.ci <context-home> [--base <revision>]
[--seed <n>]` by the push workflow's gate job (`workflows/harness-push.yml`),
at the pushed commit, with the workflow's own token. Every
tracker read and write goes through the GitHub port. A command naming no
base diffs from the open pull request's base, the branch it merges into:
main, or a Translation branch for a re-fill, judged against it (ADR-0061).
With no pull request open it diffs from the branch the commit was cut from.
Each Slice a Slice ticket the pull
request closes names is held to no skip, so a Slice PR whose own Slice's
tests still skip is red (ADR-0074). The agent's four fields
are read from the branch's open pull request body, under the fixed headings,
and copied into the fields file before the Gates run, so HAR-GATE-EVFIELDS
holds the body as the agent wrote it. The counts are the comment-replay
counter's, and the ticket's: CI's earlier per-SHA comments on every pull
request, open or closed, that closes one of the open pull request's
tickets, pull request by pull request, oldest first, then this Claim, so a
fresh pull request does not reset them. The Claim is red at a cap until a
cap-reached Handover is posted on a ticket the pull request closes, and red
while such a ticket carries a `stopped:<kind>` label, an open Stop, until a
human or a Storm reopens it. The Claim's comment is posted on the pull
request, or edited in place when the commit already has one, and closes
with the Claim record the next run counts. Once it is posted, the Claim's
Scoreboard records are written to the `scoreboard` branch in one commit: a
Ticket record per ticket the pull request closes, its counts as they stand,
and each silent Deviation the Claim proved (`runner/records.py`). A write
that fails fails the job after the comment holds its Claim record, so a rerun
on the commit edits that comment, counts the Claim once and writes again. The
review job's Claim on the same commit has a comment of its own, whose record
the counter counts beside it, and the review job rewrites the Ticket record.
A prose-skill PR's Claim, its commits' `Deviations:` trailers alone, writes
its silent Deviations and no Ticket record (ADR-0045).
On a stormed context the comment renders the trust ledger of each Slice the
diff touches above the report, which it folds (`runner/comment.py`): every
home linked at its lines at the commit, on the pull request's own forge, and
the Coverage gate's arms against each Rule. A ledger that cannot be derived
is shown as what was raised, and the comment is posted all the same.
A push whose branch has no open pull request reads every field as missing,
so the run is red, and no Claim is counted, since there is no pull request
to comment on. The program prints the summary and exits 0 on a
green report, 1 on a red one and 2 on a refused Claim.
"""

import sys
from dataclasses import replace
from typing import TYPE_CHECKING

from payload.programs import git, scoreboard
from payload.programs.evidence.fields import FIELDS, HEADINGS, sections_of
from payload.programs.evidence.report import render, scenario_tally
from payload.programs.files import write_text
from payload.programs.gates.gate_set import GATES
from payload.programs.generator.core import MANIFEST
from payload.programs.github import GhCli
from payload.programs.ledger.entry import touched
from payload.programs.ledger.program import entries_at, home_lines
from payload.programs.ledger.rendering import Commit, Links, missing_ledger, render_ledger
from payload.programs.model_assignment import IMPLEMENT_KEY
from payload.programs.pull_request_kind import PullRequestKind
from payload.programs.region_manifest import load_region_manifest
from payload.programs.review.program import review_models
from payload.programs.runner import caps
from payload.programs.runner.claim import crash_text
from payload.programs.runner.comment import gate_comment, report_in
from payload.programs.runner.counter import (
    CI_AUTHOR,
    ClaimRecord,
    ci_records,
    last_scenarios,
    parse_record,
    replay,
)
from payload.programs.runner.handover import StopKind, handover_kind, is_stopped_label
from payload.programs.runner.program import (
    GREEN,
    RED,
    REFUSED,
    Checks,
    Counting,
    ci_base,
    parse_request,
    refused,
    run_claim,
    summary_lines,
    write_report,
)
from payload.programs.runner.records import (
    CountedClaim,
    TicketFacts,
    Where,
    declared_rows,
    deviation_records,
    ticket_facts,
    ticket_records,
)
from payload.programs.slice_tickets.ticket import slices_named

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from payload.programs.evidence.report import EvidenceReport
    from payload.programs.github import Comment, GitHub, PullRequest
    from payload.programs.runner.counter import Tally
    from payload.programs.runner.program import ClaimRequest, ClaimRun
    from payload.programs.scoreboard import Record


def fields_text(body: str) -> str:
    """Return the fields file a pull request body makes: each of the four headings it holds.

    A heading the body lacks is left out, so the field reads as missing.
    """
    sections = sections_of(body)
    found = [
        f"## {heading}\n\n{sections[heading]}\n" for heading in HEADINGS if heading in sections
    ]
    return "\n".join(found)


def copy_fields(home: Path, pull: PullRequest | None) -> None:
    """Write the pull request body's fields into the fields file; none without a pull request."""
    write_text(home / FIELDS, fields_text(pull.body) if pull is not None else "")


def handed_over(github: GitHub, pull: PullRequest) -> bool:
    """Whether a cap-reached Handover is posted on any ticket the pull request closes."""
    return any(
        handover_kind(comment.body) is StopKind.CAP_REACHED
        for ticket in pull.tickets
        for comment in github.comments(ticket)
    )


def open_stops(github: GitHub, pull: PullRequest) -> tuple[str, ...]:
    """Return each `stopped:<kind>` label on a ticket the pull request closes, an open Stop."""
    return tuple(
        f"#{ticket} carries `{label}`; a human or a Storm reopens it"
        for ticket in pull.tickets
        for label in github.labels(ticket)
        if is_stopped_label(label)
    )


def counting(github: GitHub, pull: PullRequest, counted: Tally) -> Counting:
    """Return what the counter says of the Claim: its tally, the caps it holds, the open Stops.

    A cap-reached Handover on a ticket the pull request closes lifts the caps.
    """
    cap = () if handed_over(github, pull) else caps.reached(counted, caps.load_caps())
    return Counting(counted, cap, open_stops(github, pull))


def ticket_history(github: GitHub, pull: PullRequest) -> tuple[Comment, ...]:
    """Return the comments of the pull request and of every other that closes one of its tickets.

    Pull request by pull request, oldest first, each one's comments in the order posted.
    """
    others = {other.number for ticket in pull.tickets for other in github.pull_requests(ticket)}
    return tuple(
        comment for number in sorted({pull.number, *others}) for comment in github.comments(number)
    )


def own_comment(comments: Sequence[Comment], claim: ClaimRecord) -> Comment | None:
    """Return CI's comment recording a Claim of the same commit and kind, or None when none yet."""
    for comment in comments:
        if comment.author != CI_AUTHOR:
            continue
        record = parse_record(comment.body)
        if record is not None and record.key == claim.key:
            return comment
    return None


def latest_report(comments: Sequence[Comment]) -> str | None:
    """Return the Evidence report of CI's last Gate-set comment; None if it has none.

    A review's comment records a Claim too, but holds no Evidence report.
    """
    for comment in reversed(comments):
        record = parse_record(comment.body) if comment.author == CI_AUTHOR else None
        if record is not None and not record.review:
            return report_in(comment.body)
    return None


def links_of(home: Path, pull: PullRequest, tip: str) -> Links:
    """Return where the ledger links a file: the home's tree at `tip` on the pull request's forge.

    A home git places outside its own work tree, as a substituted drive can,
    links nowhere rather than to a wrong folder.
    """
    folder = git.folder_in_work_tree(home)
    if folder is None:
        return Links()
    return Links.on_forge(pull.url, tip, folder)


def ledger_text(home: Path, report: EvidenceReport, pull: PullRequest) -> str | None:
    """Return the trust ledger of each Slice the Claim's diff touches; None in a Legacy context.

    A ledger that cannot be derived is rendered as what was raised, so the
    comment, and the Claim record it closes with, is posted all the same.
    """
    if not (home / MANIFEST).is_file():
        return None
    try:
        shown = touched(entries_at(home), git.changed_paths(home, report.base, report.tip))
        commit = Commit(report, home_lines(home, shown), links_of(home, pull, report.tip))
    except Exception as error:  # noqa: BLE001 - shown on the comment, whose Claim record must post
        return missing_ledger(report, crash_text(error))
    return render_ledger(shown, commit)


def post(github: GitHub, number: int, body: str) -> None:
    """Post CI's comment on the pull request, or edit the one its Claim record's commit has.

    A Gate-set comment and a review comment on one commit are each edited apart.
    """
    record = parse_record(body)
    earlier = None if record is None else own_comment(github.comments(number), record)
    if earlier is None:
        github.comment(number, body)
    else:
        github.edit_comment(earlier.id, body)


def ticket_slices(home: Path, github: GitHub, pull: PullRequest | None) -> frozenset[str]:
    """Return each Slice of the home's context that a Slice ticket the pull request closes names.

    The gate job holds each to no skip (ADR-0074). A Legacy context, with no
    Region manifest, has no Slice; a ticket of another context names none here.
    """
    if pull is None or not (home / MANIFEST).is_file():
        return frozenset()
    context = load_region_manifest(home).context
    return slices_named((github.read_issue(ticket).body for ticket in pull.tickets), context)


def scenarios_of(run: ClaimRun) -> tuple[int, int, int] | None:
    """Return the Claim's Scenario tests executed, passed and of the Context model's count."""
    tally = scenario_tally(run.rows)
    return None if tally is None else (tally.executed, tally.passed, tally.scenarios)


def where_of(home: Path) -> Where:
    """Return where the home sits: its context from its Region manifest, None without one."""
    context = load_region_manifest(home).context if (home / MANIFEST).is_file() else None
    return Where(context, git.folder_in_work_tree(home) or "")


def tickets_read(home: Path, github: GitHub, pull: PullRequest) -> dict[int, TicketFacts]:
    """Return what each ticket the pull request closes says, its body and comments read."""
    where = where_of(home)
    return {
        ticket: ticket_facts(github.read_issue(ticket).body, github.comments(ticket), where)
        for ticket in pull.tickets
    }


def step_models(home: Path, implementing: str | None) -> dict[str, str | None]:
    """Return the model of every step by its Model assignment key, as the review resolves them.

    `implementing` is the model the implement run ran on, None for its assigned one.
    """
    resolved = review_models(home, implementing)
    models: dict[str, str | None] = {IMPLEMENT_KEY: resolved.implementing}
    for review, chosen in resolved.classes.items():
        models[f"review.{review.value}.reviewer"] = chosen.reviewer
        models[f"review.{review.value}.verifier"] = chosen.verifier
    return models


def claim_records(run: ClaimRun, counted: CountedClaim, checks: Checks) -> list[Record]:
    """Return the Claim's Scoreboard records: each ticket's record, each silent Deviation.

    Every Gate the Payload ships, and every Gate the Claim was held to, maps a
    tool rule to the row it breaks. A prose-skill PR's ticket is no implement
    ticket, whose counts a Ticket record holds, so its Claim writes none.
    """
    deviations = deviation_records(run.deviations, counted)
    if run.request.kind is PullRequestKind.PROSE:
        return deviations
    rows = declared_rows((*GATES, *(checks.gates or ())))
    return [*ticket_records(counted, rows), *deviations]


def ci_claim(request: ClaimRequest, github: GitHub, checks: Checks) -> EvidenceReport:
    """Run one Claim on the pushed commit, count it from CI's comments and post its report."""
    branch = git.branch(request.home)
    pull = github.open_pull_request(branch)
    copy_fields(request.home, pull)
    own = ticket_slices(request.home, github, pull)
    held = replace(request, ticket_slices=own)
    run = run_claim(held, checks)
    if pull is None:
        return write_report(run, Counting())
    record = ClaimRecord(run.tip, run.failures, scenarios=scenarios_of(run))
    history = ci_records(ticket_history(github, pull))
    counted = replay(branch, history, record)
    report = write_report(run, counting(github, pull, counted))
    ledger = ledger_text(request.home, report, pull)
    post(github, pull.number, gate_comment(render(report), record, ledger))
    replayed = (*(earlier for earlier in history if earlier.key != record.key), record)
    claimed = CountedClaim(
        pull,
        run.tip,
        counted,
        tickets_read(request.home, github, pull),
        step_models(request.home, None),
        last_scenarios(replayed),
    )
    scoreboard.write(github, claim_records(run, claimed, checks), scoreboard.ci_stamp())
    return report


def main(argv: Sequence[str], github: GitHub | None = None, checks: Checks | None = None) -> int:
    """Run CI's Claim at the home `argv` names; 0 green, 1 red, 2 refused."""
    request = parse_request(argv, lambda home: ci_base(home, github))
    dirty = refused(request.home)
    if dirty or request.gates:
        why = "a rerun of named Gates is local" if request.gates else "the checkout is not clean"
        print(f"gate runner (CI): refused; {why}")  # noqa: T201 - the program's report
        return REFUSED
    report = ci_claim(request, github or GhCli(request.home), checks or Checks())
    print("\n".join(summary_lines(report)))  # noqa: T201 - the program's report
    if report.tally is None:
        print("gate runner (CI): no open pull request on the branch; no Claim counted")  # noqa: T201 - the program's report
    return GREEN if report.green else RED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
