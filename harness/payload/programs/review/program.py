"""The Ticket review program (ADR-0030, ADR-0032, ADR-0047): one review run, a Claim of its own.

Run as `python -m payload.programs.review.program <context-home> [--base <revision>]
[--ticket <file>] [--survivors <file>] [--implemented-by <model>]`. It holds
the committed tree, as a Claim does, so a work tree with a change git does
not ignore is refused; it assembles prompts only on a green Gate set: the
run log's last Claim of the Gate set at the checked-out commit must have
failed on nothing, or it is refused; and a commit with a review Claim logged
is not reviewed again. A run that fails or halts logs no Claim. The Diff
runs from the base's merge base with that commit, by default as the Gate
runner's does. A Legacy context's
review needs `--ticket`, a file holding the ticket's text; `--survivors` is
the survivors file the mutation job wrote, whose Survivors the disposition
class judges. `--implemented-by` names the model the implement run ran on,
by default the `implement` Model assignment; no reviewer or Verifier may run
on it. The review job in CI runs the same review through `ci.py`.

Each class with a prompt is asked headless on its Model assignment through
`claude -p` with every tool off, and each Finding verified on its class's
Verifier's (`reviewing.py`), but for one a live entry of the Suppression
list at the Diff's base suppresses, which is set aside unverified. The prompts
are written to `.gate-runner/review/`, a record per verified Finding,
standing or fallen, under `.gate-runner/finding/`, each numbering its
attempt on its Failure identity from the run log, and the dispositions file
the closure Gate reads, `.gate-runner/dispositions.json` (`disposed.py`);
the run is logged as a review Claim whose failures are the standing
Findings that ask for work. It prints each class asked or skipped, each
standing Finding, and how many fell, were no Finding at all or were
suppressed, never what they claimed, since a Finding that fell is never shown
to the fixing agent; then each candidate left without a disposition, and
each proved disposition whose Stop it leaves open, since only CI's review
job, which knows the tickets, issues it (`stop on push`). It
exits 0 when no standing Finding asks for work, 1 when one does, a failing
Claim, and 2 when it is refused or fails: a model that did not answer prints
`model unavailable`.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs import git, suppression_list
from payload.programs.dispositions_file import DISPOSITIONS, Dispositions, dispositions_text
from payload.programs.evidence.fields import RUNNER_FOLDER
from payload.programs.files import ModelFileError, write_bytes, write_text
from payload.programs.gates.gate import Diff
from payload.programs.gates.hunk import hunk_line
from payload.programs.headless.claude import HeadlessError, ToollessClaudeCli
from payload.programs.headless.step import ModelUnavailableError, StepFailedError
from payload.programs.judgement_set.model import ReviewClass
from payload.programs.model_assignment import (
    IMPLEMENT_KEY,
    AssignmentError,
    assigned_model,
    checking_model,
)
from payload.programs.review.disposed import Closing, disposed
from payload.programs.review.dispositions import DispositionError
from payload.programs.review.findings import Verdict, cited_lines, identity
from payload.programs.review.records import FindingRecord, record_file
from payload.programs.review.reviewing import (
    ClassModels,
    ModelConflictError,
    Reviewer,
    ReviewFailedError,
    ReviewModels,
)
from payload.programs.review.rule_lines import RuleFileError
from payload.programs.review.sources import Given, ReviewInputError, read_inputs
from payload.programs.runner import run_log
from payload.programs.runner.mutation import SurvivorsError, read_survivors
from payload.programs.runner.program import default_base, refused
from payload.programs.schemas import ModelInvalidError
from payload.programs.scoreboard import ScoreboardError
from payload.programs.suppression_list import SuppressionListError, fingerprint
from payload.programs.typescript.symbols import enclosing_symbol

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from payload.programs.headless.claude import Headless
    from payload.programs.review.findings import Finding
    from payload.programs.review.inputs import ReviewInputs
    from payload.programs.review.reviewing import Review
    from payload.programs.runner.handover import StopKind

REVIEW_FOLDER = f"{RUNNER_FOLDER}/review"
TYPESCRIPT = (".ts", ".tsx")
PASSED, FAILED, REFUSED = 0, 1, 2
FAILURES = (
    AssignmentError,
    DispositionError,
    HeadlessError,
    ModelFileError,
    ModelConflictError,
    ModelInvalidError,
    OSError,
    ReviewFailedError,
    ReviewInputError,
    RuleFileError,
    ScoreboardError,
    StepFailedError,
    SuppressionListError,
    SurvivorsError,
)


@dataclass(frozen=True)
class ReviewRequest:
    """One review run: the context's home, the base it diffs from, its tip, and what it is given.

    `tip` is the commit checked out when the run was asked for, read once, so
    the green Claim checked and the tree reviewed are one commit.
    `implementing` is the model the implement run ran on, None for the
    `implement` assignment's.
    """

    home: Path
    base: str
    tip: str
    given: Given
    implementing: str | None = None


@dataclass(frozen=True)
class ReviewRun:
    """One review done: its Diff, the inputs read at its tip, and what its classes found."""

    diff: Diff
    inputs: ReviewInputs
    review: Review


def parse_request(argv: Sequence[str]) -> ReviewRequest:
    """Return the review the command line asks for, reading the files it names."""
    parser = argparse.ArgumentParser(prog="review", description="Run one Ticket review.")
    parser.add_argument("home", type=Path, help="the context's home, the target's root")
    parser.add_argument("--base", help="the revision the diff runs from; as the Gate runner's")
    parser.add_argument("--ticket", type=Path, help="a file holding the ticket's text (Legacy)")
    parser.add_argument("--survivors", type=Path, help="the mutation job's survivors file")
    parser.add_argument("--implemented-by", help="the model the implement run ran on")
    arguments = parser.parse_args(argv)
    ticket = arguments.ticket.read_text(encoding="utf-8") if arguments.ticket else ""
    survivors = (
        tuple(s.hit for s in read_survivors(arguments.survivors.read_text(encoding="utf-8")))
        if arguments.survivors
        else ()
    )
    home = arguments.home
    base = arguments.base or default_base(home)
    given = Given(ticket, survivors)
    return ReviewRequest(home, base, git.head(home), given, arguments.implemented_by)


def refusal(request: ReviewRequest) -> tuple[str, ...]:
    """Return why the review is refused, line by line; none when it may run.

    It holds the committed tree, runs only where the run log's last Claim of
    the Gate set at its tip failed on nothing, and reviews a commit once: a
    re-run on an unchanged tip would count an attempt no fix made, or ask the
    reviewers again until a Finding is not reported.
    """
    home, tip = request.home, request.tip
    dirty = refused(home)
    if dirty:
        held = "review: refused; it holds the committed tree. Commit or drop:"
        return (held, *(f"  {path}" for path in dirty))
    logged, branch = run_log.read_log(home), git.branch(home)
    if run_log.review_claim_at(logged, branch, tip) is not None:
        return (f"review: refused; {tip} is reviewed already; a new review needs a new commit",)
    return _not_green(run_log.gate_claim_at(logged, branch, tip), tip)


def _not_green(claim: run_log.LoggedClaim | None, tip: str) -> tuple[str, ...]:
    """Return why the Gate set's Claim at `tip` is no green one; none when it is."""
    green = "review: refused; prompts are assembled only on a green Gate set"
    if claim is None:
        return (f"{green}: no Claim of the Gate set is logged at {tip}; run the Gate runner",)
    if claim.failures:
        return (f"{green}: its Claim at {tip} failed on {len(claim.failures)} identities",)
    return ()


def review_models(home: Path, implementing: str | None) -> ReviewModels:
    """Return each class's models at the target, and the implementing model none may share."""
    classes = {
        review: ClassModels(
            assigned_model(home, f"review.{review.value}.reviewer"),
            checking_model(home, f"review.{review.value}.verifier"),
        )
        for review in ReviewClass
    }
    implemented = implementing or assigned_model(home, IMPLEMENT_KEY)
    return ReviewModels(MappingProxyType(classes), implemented)


def perform(request: ReviewRequest, headless: Headless | None = None) -> ReviewRun:
    """Ask the classes and their Verifiers over the request's Diff, its refusals already passed.

    The Suppression list is read at the Diff's base, as every Gate's is.
    """
    home, tip = request.home, request.tip
    diff = Diff(home, git.merge_base(home, request.base, tip), tip)
    models = review_models(home, request.implementing)
    inputs = read_inputs(diff, request.given)
    suppression = suppression_list.read_at(home, diff.base)
    reviewer = Reviewer(inputs, headless or ToollessClaudeCli(home), models, suppression)
    return ReviewRun(diff, inputs, reviewer.review())


def symbol_of(done: ReviewRun, finding: Finding) -> str:
    """Return the symbol enclosing the Finding's line in the tip's file; "" where none is read."""
    if not finding.file.endswith(TYPESCRIPT):
        return ""
    diff = done.diff
    source = git.show_optional(diff.home, diff.tip, finding.file)
    if source is None:
        return ""
    line = finding.line or hunk_line(source.decode("utf-8"), cited_lines(finding, done.inputs.diff))
    return "" if line is None else enclosing_symbol(source, line)


def records_of(done: ReviewRun, seen: Mapping[str, int]) -> tuple[FindingRecord, ...]:
    """Return a record per verified Finding, its attempt counted on from `seen`.

    `seen` holds the failures on each Failure identity before this run.
    """
    records = []
    for verified in done.review.verified:
        finding = verified.finding
        hunk = fingerprint(cited_lines(finding, done.inputs.diff))
        symbol = symbol_of(done, finding)
        attempt = seen.get(identity(finding, symbol), 0) + 1
        records.append(
            FindingRecord(done.diff.base, done.diff.tip, verified, symbol, attempt, hunk)
        )
    return tuple(records)


def suppressed_of(done: ReviewRun) -> tuple[tuple[str, Finding], ...]:
    """Return each Finding a live Suppression-list entry suppressed, with its Failure identity."""
    return tuple((identity(f, symbol_of(done, f)), f) for f in done.review.suppressed)


def closing_of(done: ReviewRun, seen: Mapping[str, int], earlier: tuple[str, ...]) -> Closing:
    """Return the review's records and what its Dispositions are read from.

    `seen` holds the failures on each Failure identity before this run, and
    `earlier` the identities the branch's last earlier review failed on.
    """
    records = records_of(done, seen)
    return Closing(records, suppressed_of(done), done.review.undisposed(done.inputs), earlier)


def failures_of(records: Sequence[FindingRecord]) -> tuple[str, ...]:
    """Return the review Claim's failures: each standing Finding's identity that asks for work."""
    return tuple(sorted({record.identity for record in records if record.verified.fails}))


def write_run(done: ReviewRun, records: Sequence[FindingRecord], left: Dispositions) -> None:
    """Write the prompts, the records and the dispositions file under the runner's folder."""
    home = done.diff.home
    for asked in done.review.asked:
        write_text(home / REVIEW_FOLDER / f"{asked.review_class.value}.md", asked.prompt)
    for record in records:
        file = record_file(record)
        write_bytes(home / RUNNER_FOLDER / file.path, file.content)
    write_text(home / DISPOSITIONS, dispositions_text(left))


def report_lines(done: ReviewRun, records: Sequence[FindingRecord]) -> list[str]:
    """Return what the program prints: each class, each standing Finding, the counts, the rest."""
    review = done.review
    lines = [f"$ {asked.review_class}: asked" for asked in review.asked]
    lines += [f"$ {review_class}: skipped, {why}" for review_class, why in review.skipped]
    lines += [_standing(r) for r in records if r.verified.verdict.stands]
    if review.dropped:
        lines.append(f"{len(review.dropped)} Findings fell at the Verifier: recorded, not shown")
    if review.refused:
        lines.append(f"{len(review.refused)} claims were no Finding: recorded, not shown")
    if review.suppressed:
        lines.append(f"{len(review.suppressed)} Findings a Suppression-list entry suppresses")
    lines += [
        f"awaiting disposition: candidate {c.number}, {c.hit.row} in {c.hit.path}"
        for c in review.undisposed(done.inputs)
    ]
    standing = sum(1 for v in review.verified if v.fails)
    verdict = "red" if review.fails else "green"
    lines.append(f"review: {verdict}, {standing} standing Findings ask for work")
    return lines


def _standing(record: FindingRecord) -> str:
    verified = record.verified
    finding = verified.finding
    where = finding.file if finding.line is None else f"{finding.file}:{finding.line}"
    judged = (
        "for the human to verify" if not verified.proof else f"{verified.judge}: {verified.proof}"
    )
    return (
        f"{finding.review_class} {finding.row} {where}: {finding.claim} "
        f"(attempt {record.attempt}; {verified.verdict}, {judged})"
    )


def run(request: ReviewRequest, headless: Headless | None = None) -> int:
    """Run the review the request names, its refusals already passed; return the exit code.

    The attempts and the Findings fixed since are read from the run log.
    """
    done = perform(request, headless)
    home, diff = request.home, done.diff
    logged, branch = run_log.read_log(home), git.branch(home)
    last = run_log.last_review_claim(logged, branch)
    seen = dict(run_log.predict(logged, branch).failures)
    closing = closing_of(done, seen, () if last is None else last.failures)
    records = closing.records
    write_run(done, records, Dispositions(diff.base, diff.tip, disposed(closing)))
    claim = run_log.LoggedClaim(
        branch, diff.base, diff.tip, None, failures_of(records), review=True
    )
    run_log.append(home, claim)
    lines = [*report_lines(done, records), *stop_on_push_lines(records)]
    print("\n".join(lines))  # noqa: T201 - the program's report
    return FAILED if done.review.fails else PASSED


def stop_kind(record: FindingRecord) -> StopKind | None:
    """Return the Stop a standing disposition its Verifier proved fires; None for every other."""
    proposal = record.verified.finding.proposal
    if proposal is None or record.verified.verdict is not Verdict.PROVED:
        return None
    return proposal.stops


def stop_on_push_lines(records: Sequence[FindingRecord]) -> list[str]:
    """Return a line per Stop the local run leaves open, which CI's review issues on push.

    The local run knows no ticket to post the Handover on, and the filling
    agent never disposes the hit, so the entry stays open until CI stops it.
    """
    return [
        f"stop on push: {record.identity} fires a {kind} Stop, which CI's review job issues"
        for record in records
        if (kind := stop_kind(record)) is not None
    ]


def main(argv: Sequence[str], headless: Headless | None = None) -> int:
    """Run one Ticket review at the home `argv` names; 0 green, 1 red, 2 refused or failed."""
    try:
        request = parse_request(argv)
        why = refusal(request)
        if why:
            print("\n".join(why))  # noqa: T201 - why the review is refused
            return REFUSED
        return run(request, headless)
    except ModelUnavailableError as halted:
        print(f"model unavailable: {halted}", file=sys.stderr)  # noqa: T201 - the halt
        return REFUSED
    except FAILURES as failed:
        print(f"review failed: {failed}", file=sys.stderr)  # noqa: T201 - why
        return REFUSED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
