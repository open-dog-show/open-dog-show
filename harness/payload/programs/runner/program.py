"""The Gate runner program (ADR-0032): one Claim, the Gate set over the diff, the Evidence report.

Run as `python -m payload.programs.runner.program <context-home> [--base <revision>]
[--seed <n>] [--gate <row id>]...`. A Claim holds the committed tree, as CI
does, so the local run predicts CI: a work tree with a change git does not
ignore is refused, and is no Claim. The Diff runs from the base's merge base
with the checked-out commit, by default `origin/main` once fetched, as
CI's is, else `main`; a Slice branch cut from a Translation branch, a re-fill,
runs from that branch, as its pull request targets it (ADR-0061). The Diff
carries the Claim's shuffled-order seed, drawn unless given, and the kind of
pull request its branch's name makes it (ADR-0074). Every Gate that kind
places runs (`gate.claimed`), and every
Candidate-set script beside them; the Suppression list at the base
splits their hits; on a re-fill, the reds an open orphan of the Translation
branch explains are moved aside, the open orphans read at the base
(`refill.py`), and the Claim is red when they cannot be read; the ledger
program then
rewrites `trust-ledger/`, to be committed before the next Claim. The Claim is
appended to the local run log, and the Evidence report, with the agent's
fields read from `evidence-fields.md`, is written to
`.gate-runner/evidence-report.md`. Everything the runner keeps locally sits in
`.gate-runner/`, which ignores itself. The program prints the summary and every
failing tail, and exits 0 on a green report, 1 on a red one and 2 on a refused
Claim.

The run log's counts predict CI's, and the caps hold them as CI does: the
Claim that reaches a cap is red and names the Stop to issue, and while the
log stands at a cap the next Claim is refused, early. CI runs the same Claim
through `runner/ci.py`, counted from its own comments on the pull request.

`--gate` reruns only the Gates it names over the same Diff, the command each
report row carries: it prints their rows and writes nothing, since a run of
part of the set is no Claim.
"""

import argparse
import secrets
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git, suppression_list
from payload.programs.candidates.script_set import SCRIPTS
from payload.programs.evidence.fields import RUNNER_FOLDER
from payload.programs.evidence.report import (
    NO_TOKENS,
    REPORT,
    CandidateRow,
    EvidenceReport,
    Outcome,
    ProgramRow,
    render,
    warning_lines,
)
from payload.programs.files import read_bytes, write_text
from payload.programs.gates.evidence_fields import read_fields_at
from payload.programs.gates.gate import Diff, claimed
from payload.programs.gates.gate_set import GATES
from payload.programs.github import GhCli
from payload.programs.pull_request_kind import (
    TRANSLATION_PREFIX,
    PullRequestKind,
    is_translation_branch,
    kind_of,
)
from payload.programs.region_manifest import context_kind
from payload.programs.runner import caps, run_log
from payload.programs.runner.claim import (
    crash_text,
    regenerate_ledger,
    run_gates,
    run_scripts,
    scoped_to,
)
from payload.programs.runner.handover import HANDOVER, STOP_USAGE, StopKind, handover_kind
from payload.programs.runner.refill import Allowance, allowed, refill_allowance
from payload.programs.runner.silent import proved

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from payload.programs.candidates.script import CandidateScript
    from payload.programs.evidence.report import GateRow
    from payload.programs.gates.gate import Gate
    from payload.programs.github import GitHub
    from payload.programs.runner.counter import Tally
    from payload.programs.runner.records import Deviation

IGNORE = f"{RUNNER_FOLDER}/.gitignore"
OPEN_ORPHANS = "open orphans"
SILENT_DEVIATIONS = "silent Deviations"
SEED_BOUND = 2**31
GREEN, RED, REFUSED = 0, 1, 2


@dataclass(frozen=True)
class Checks:
    """What a Claim runs over its Diff: the Gates, the Candidate-set scripts, a re-fill's allowance.

    `gates` None runs the Gates the Claim's pull request kind places.
    `allowance` reads a re-fill Diff's open orphans at its base (`refill.py`),
    `ledger` rewrites the trust ledger at the home after the Gates, and
    `deviations` returns the silent Deviations the Diff proves, which CI
    writes to the Scoreboard (`silent.py`).
    """

    gates: Sequence[Gate] | None = None
    scripts: Sequence[CandidateScript] = SCRIPTS
    allowance: Callable[[Diff], tuple[Allowance, tuple[str, ...]]] = refill_allowance
    ledger: Callable[[Path], tuple[ProgramRow, ...]] = regenerate_ledger
    deviations: Callable[[Diff], Sequence[Deviation]] = proved


@dataclass(frozen=True)
class Counting:
    """What the counter says of a Claim: its tally, the caps it reaches, the Stops open on it.

    `tally` is None when no Claim is counted.
    """

    tally: Tally | None = None
    cap: tuple[str, ...] = ()
    open_stops: tuple[str, ...] = ()


@dataclass(frozen=True)
class ClaimRequest:
    """What one Claim runs over: the context's home, the base revision and the seed.

    `gates` names the Gates a rerun is limited to; none asks for the whole set, a Claim.
    `kind` is the pull request kind the checked-out branch makes it, set once
    resolved; `refill` whether the base is a Translation branch's, kept once
    the base is resolved to a commit; `ticket_slices` the Slices the pull
    request's Slice tickets name, held to no skip (ADR-0074).
    """

    home: Path
    base: str
    seed: int
    gates: tuple[str, ...] = ()
    kind: PullRequestKind = PullRequestKind.SLICE
    refill: bool = False
    ticket_slices: frozenset[str] = frozenset()


@dataclass(frozen=True)
class ClaimRun:
    """One Claim's results before it is counted: its resolved request, its tip and every row.

    `deviations` holds the silent Deviations its Diff proves.
    """

    request: ClaimRequest
    tip: str
    rows: tuple[GateRow, ...]
    candidates: tuple[CandidateRow, ...]
    programs: tuple[ProgramRow, ...]
    orphans: tuple[str, ...] = ()
    deviations: tuple[Deviation, ...] = ()

    @property
    def failures(self) -> tuple[str, ...]:
        """Return every Failure identity the Claim failed on."""
        return failed(self.rows, self.candidates, self.programs)


def ignore_runner_folder(home: Path) -> None:
    """Make the runner's folder at the context's home ignore itself, so git never sees it."""
    if not (home / IGNORE).is_file():
        write_text(home / IGNORE, "*\n")


def refused(home: Path) -> tuple[str, ...]:
    """Return why a Claim at the home is refused: each change git does not ignore; none if clean.

    It first makes the runner's folder ignore itself, writing its `.gitignore`
    if absent, so the agent's fields never count as a change.
    """
    ignore_runner_folder(home)
    return git.dirty_paths(home)


def draw_seed() -> int:
    """Return a fresh shuffled-order seed; the one place the runner reads randomness."""
    return secrets.randbelow(SEED_BOUND)


def command(request: ClaimRequest) -> str:
    """Return the command that reruns the Claim, or the Gates it names: same home, base, seed."""
    gates = "".join(f" --gate {row}" for row in request.gates)
    refill = " --refill" if request.refill else ""
    return (
        f"python -m payload.programs.runner.program {request.home.as_posix()} "
        f"--base {request.base} --seed {request.seed}{refill}{gates}"
    )


def resolved(request: ClaimRequest) -> ClaimRequest:
    """Return the request with its base resolved to the merge base with the checked-out commit.

    A report names that commit, not the revision asked for, which moves as its
    branch does. Its kind is the checked-out branch's.
    """
    base = git.merge_base(request.home, request.base, git.head(request.home))
    branch = git.branch(request.home)
    refill = request.refill or is_translation_branch(request.base)
    return replace(request, base=base, kind=kind_of(branch), refill=refill)


def diff_of(request: ClaimRequest) -> Diff:
    """Return the Diff a resolved request runs over: base to HEAD, seed, kind and Slices."""
    tip = git.head(request.home)
    return Diff(request.home, request.base, tip, request.seed, request.kind, request.ticket_slices)


def gate_rows(request: ClaimRequest, gates: Sequence[Gate]) -> tuple[GateRow, ...]:
    """Run the Gates over the Diff from the resolved base to HEAD, split by the list at the base."""
    suppression = suppression_list.read_at(request.home, request.base)
    diff = diff_of(request)
    return run_gates(scoped_to(diff, gates), diff, suppression)


def failed(
    rows: Sequence[GateRow], candidates: Sequence[CandidateRow], programs: Sequence[ProgramRow]
) -> tuple[str, ...]:
    """Return every Failure identity of a Claim: its Gates', and each crashed script or program.

    A candidate awaiting a disposition is no failure; a script that crashed is.
    """
    scripts = (row.row for row in candidates if row.crash is not None)
    ran = (program.name for program in programs if program.crash is not None)
    return (*run_log.failures(rows), *scripts, *ran)


def logged(run: ClaimRun) -> Tally:
    """Append the Claim and its Failure identities to the run log; return what it predicts."""
    request = run.request
    branch = git.branch(request.home)
    run_log.append(
        request.home,
        run_log.LoggedClaim(branch, request.base, run.tip, request.seed, run.failures),
    )
    return predicted(request.home)


def predicted(home: Path) -> Tally:
    """Return what the run log at the home predicts CI counts on the checked-out branch."""
    return run_log.predict(run_log.read_log(home), git.branch(home))


def local_cap(home: Path, counted: Tally) -> tuple[str, ...]:
    """Return the caps the run log's counts reach, as CI holds them: none once handed over.

    `stop` keeps the Handover it posted at the home; a cap-reached one lifts the caps.
    """
    handover = read_bytes(home / HANDOVER)
    if handover is not None and handover_kind(handover.decode("utf-8")) is StopKind.CAP_REACHED:
        return ()
    return caps.reached(counted, caps.load_caps())


def run_claim(request: ClaimRequest, checks: Checks) -> ClaimRun:
    """Run the Gates, the Candidate-set scripts and the ledger program; nothing is counted yet.

    The Gates and the scripts run over one Diff from the resolved base, split by one read
    of the Suppression list at that base. The Gates are those the pull request's kind
    places at a home of its context kind, scoped to the Diff at a Legacy home
    (`claim.py`): the Legacy Definition of done is a green Claim there. A
    prose-skill PR holds no code, so its Claim runs no Candidate-set script and
    no ledger program (ADR-0045).
    """
    request = resolved(request)
    diff = diff_of(request)
    suppression = suppression_list.read_at(request.home, request.base)
    gates = checks.gates
    if gates is None:
        gates = claimed(GATES, request.kind, context_kind(request.home))
    if request.kind is PullRequestKind.PROSE:
        checks = replace(checks, scripts=(), ledger=lambda _home: ())
    rows = run_gates(scoped_to(diff, gates), diff, suppression)
    orphans: tuple[str, ...] = ()
    read: tuple[ProgramRow, ...] = ()
    if request.refill:
        try:
            given, orphans = checks.allowance(diff)
        except Exception as error:  # noqa: BLE001 - the allowance's crash is its row's, reported
            read = (ProgramRow(OPEN_ORPHANS, command(request), NO_TOKENS, (), crash_text(error)),)
        else:
            rows = allowed(rows, given)
    deviations, proving = silent_deviations(checks, diff, request)
    return ClaimRun(
        request=request,
        tip=diff.tip,
        rows=rows,
        candidates=run_scripts(checks.scripts, diff, suppression),
        programs=(*read, *proving, *checks.ledger(request.home)),
        orphans=orphans,
        deviations=deviations,
    )


def silent_deviations(
    checks: Checks, diff: Diff, request: ClaimRequest
) -> tuple[tuple[Deviation, ...], tuple[ProgramRow, ...]]:
    """Return the silent Deviations the Diff proves, or none and the row of the check's crash."""
    try:
        return tuple(checks.deviations(diff)), ()
    except Exception as error:  # noqa: BLE001 - the check's crash is its row's, reported
        return (), (
            ProgramRow(SILENT_DEVIATIONS, command(request), NO_TOKENS, (), crash_text(error)),
        )


def write_report(run: ClaimRun, counting: Counting) -> EvidenceReport:
    """Write the Claim's Evidence report, with the fields at the home, there; return it."""
    request = run.request
    report = EvidenceReport(
        base=request.base,
        tip=run.tip,
        seed=request.seed,
        command=command(request),
        rows=run.rows,
        programs=run.programs,
        fields=read_fields_at(request.home),
        tally=counting.tally,
        candidates=run.candidates,
        cap=counting.cap,
        open_stops=counting.open_stops,
        orphans=run.orphans,
    )
    write_text(request.home / REPORT, render(report))
    return report


def claim(
    request: ClaimRequest,
    gates: Sequence[Gate] | None = None,
    scripts: Sequence[CandidateScript] = SCRIPTS,
) -> EvidenceReport:
    """Run one Claim over the committed tree at the home; log it and write its Evidence report.

    The run log's prediction is held to the caps: one it reaches turns the report red.
    """
    run = run_claim(request, Checks(gates, scripts))
    counted = logged(run)
    return write_report(run, Counting(counted, local_cap(request.home, counted)))


def rerun(request: ClaimRequest, gates: Sequence[Gate] = GATES) -> tuple[GateRow, ...]:
    """Rerun only the Gates the request names over its Diff; nothing is logged or written."""
    named = [gate for gate in gates if gate.row in request.gates]
    return gate_rows(resolved(request), named)


def row_lines(rows: Sequence[GateRow]) -> list[str]:
    """Return each Gate's result, then each failing Gate's tail."""
    lines = [f"$ {row.row}: {row.outcome}" for row in rows]
    for row in rows:
        if row.outcome is not Outcome.PASSED:
            lines += [f"{row.row}: {row.outcome}", *(f"  {line}" for line in row.tail)]
    return lines


def summary_lines(report: EvidenceReport) -> list[str]:
    """Return what the program prints: each Gate's result, the candidates, what to commit."""
    lines = [
        *row_lines(report.rows),
        *(line for row in report.candidates for line in _candidate_lines(row)),
        *(_program_line(p) for p in report.programs),
        *cap_lines(report.cap),
        *(f"stop open: {stop}" for stop in report.open_stops),
        *(f"warning: {line}" for line in warning_lines(report.rows)),
    ]
    counts = report.counts
    verdict = "green" if report.green else "red"
    lines.append(
        f"gate runner: {verdict}, {counts.passed} of {counts.gates} Gates pass, "
        f"{counts.suppressed} suppressed, seed {report.seed}; report at {REPORT}"
    )
    return lines


def cap_lines(cap: Sequence[str]) -> list[str]:
    """Return why the counts reach a cap, and the Stop that ends the loop; none below the caps."""
    if not cap:
        return []
    stop = f"the loop ends: issue the Stop with `{STOP_USAGE}`"
    return [*(f"cap reached: {reason}" for reason in cap), stop]


def _candidate_lines(row: CandidateRow) -> list[str]:
    return [f"$ {row.row}: {row.result}", *(f"  {line}" for line in row.tail)]


def _program_line(program: ProgramRow) -> str:
    if program.crash is not None:
        return "\n  ".join([f"{program.name}: crash", *program.tail])
    if program.wrote:
        return f"{program.name}: rewrote {', '.join(program.wrote)}; commit before the next Claim"
    return f"{program.name}: nothing to rewrite"


def default_base(home: Path) -> str:
    """Return the revision a local run diffs from: the remote's main once fetched, else main.

    A Slice branch cut from a Translation branch, a re-fill, diffs from that branch instead.
    """
    main = git.fetched(home, git.MAIN)
    if kind_of(git.branch(home)) is not PullRequestKind.SLICE:
        return main
    return cut_from(home, main) or main


def ci_base(home: Path, github: GitHub | None = None) -> str:
    """Return the revision a CI job diffs from: its branch's open pull request's base, once fetched.

    The pull request names the branch it merges into, main or a Translation
    branch, so a re-fill opened into main is judged against main. A branch
    with no open pull request diffs from the branch it was cut from, as a
    local run does. The GitHub port is the `gh` command line's unless given.
    """
    pull = (github or GhCli(home)).open_pull_request(git.branch(home))
    return default_base(home) if pull is None else git.fetched(home, pull.base)


def cut_from(home: Path, main: str) -> str | None:
    """Return the Translation branch the checked-out commit was cut from; None when on main's line.

    It is the first, by name, whose merge base with the checked-out commit main
    does not hold: the commit carries that branch's own work. The remote's
    Translation branches are read once fetched, the local ones before.
    """
    head = git.head(home)
    remote = git.branches(home, f"refs/remotes/origin/{TRANSLATION_PREFIX}")
    for branch in remote or git.branches(home, f"refs/heads/{TRANSLATION_PREFIX}"):
        if not git.is_ancestor(home, git.merge_base(home, branch, head), main):
            return branch
    return None


def parse_request(
    argv: Sequence[str], default: Callable[[Path], str] = default_base
) -> ClaimRequest:
    """Return the Claim the command line asks for, drawing a seed when it gives none.

    A command line naming no base diffs from `default`'s revision for the home.
    """
    parser = argparse.ArgumentParser(prog="gate-runner", description="Run one Claim.")
    parser.add_argument("home", type=Path, help="the context's home")
    parser.add_argument(
        "--base", help="the revision the diff runs from; origin/main if fetched, else main"
    )
    parser.add_argument("--seed", type=int, help="the shuffled-order seed, to rerun a Claim")
    parser.add_argument(
        "--refill",
        action="store_true",
        help="the base is a Translation branch's tip: allow the reds its open orphans explain",
    )
    parser.add_argument(
        "--gate",
        action="append",
        default=[],
        choices=[gate.row for gate in GATES],
        help="rerun only this Gate, as its report row names it; no Claim",
    )
    arguments = parser.parse_args(argv)
    seed = draw_seed() if arguments.seed is None else arguments.seed
    base = arguments.base or default(arguments.home)
    refill = arguments.refill or is_translation_branch(base)
    return ClaimRequest(arguments.home, base, seed, tuple(arguments.gate), refill=refill)


def main(argv: Sequence[str]) -> int:
    """Run one Claim, or rerun the Gates named, at the home `argv` names; 0 green, 1 red, 2 refused.

    A rerun is green when every Gate it ran passed.
    """
    request = parse_request(argv)
    dirty = refused(request.home)
    if dirty:
        print("gate runner: refused; a Claim holds the committed tree. Commit or drop:")  # noqa: T201 - the program's report
        print("\n".join(f"  {path}" for path in dirty))  # noqa: T201 - the program's report
        return REFUSED
    if request.gates:
        rows = rerun(request)
        print("\n".join(row_lines(rows)))  # noqa: T201 - the program's report
        return GREEN if all(row.outcome is Outcome.PASSED for row in rows) else RED
    capped = local_cap(request.home, predicted(request.home))
    if capped:
        print("gate runner: refused; the run log stands at a cap, as CI's count will:")  # noqa: T201 - the program's report
        print("\n".join(cap_lines(capped)))  # noqa: T201 - the program's report
        return REFUSED
    report = claim(request)
    print("\n".join(summary_lines(report)))  # noqa: T201 - the program's report
    return GREEN if report.green else RED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
