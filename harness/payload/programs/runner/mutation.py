"""The mutation job's program (ADR-0023, ADR-0032): the Mutation signal, after the Coverage gate.

Run as `python -m payload.programs.runner.mutation <context-home> [--base <revision>]`
by the push workflow's mutation job, which runs once the gate job is green.
It runs the Coverage gate first and plants no mutant while it is red, so the
order holds wherever the program runs, not only behind the workflow's
`needs:`: an uncovered line's mutants would only repeat the gate's finding.
The Suppression list is read at the base's merge base with the checked-out
commit, as a Claim reads it: its operator and single-mutant entries shape the
run, and its keyed entries split the Survivors, as they split a Candidate
set's hits. It judges the work tree, which CI checks out at the pushed commit.

It writes the mutation report, `.gate-runner/mutation-report.md`, which is
the job's check summary, and, once the signal ran, the Survivors as hits to
`.gate-runner/survivors.json`, which the job uploads for the disposition
class, which the review job reads; `read_survivors` reads them back. Survivors are candidates
awaiting a disposition and never turn the job red. The program prints the
report's summary and exits 0 once the signal ran, whatever it found, and 1
when the Coverage gate is red or the signal crashed.
"""

import argparse
import dataclasses
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from payload.programs import git, suppression_list
from payload.programs.candidates import mutation_signal
from payload.programs.evidence.fields import RUNNER_FOLDER
from payload.programs.evidence.report import CandidateRow, GateRow, Outcome
from payload.programs.files import write_text
from payload.programs.gates import coverage
from payload.programs.gates.gate import Diff
from payload.programs.gates.hit import Hit
from payload.programs.gates.hunk import Span
from payload.programs.mutation_tool import Mutant, MutantStatus
from payload.programs.runner.claim import crash_text, run_gate
from payload.programs.runner.program import GREEN, RED, ci_base, ignore_runner_folder

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from payload.programs.candidates.mutation_signal import MutationRun, Survivor
    from payload.programs.gates.gate import Gate
    from payload.programs.github import GitHub
    from payload.programs.suppression_list import SuppressionList

MUTATION_REPORT = f"{RUNNER_FOLDER}/mutation-report.md"
SURVIVORS = f"{RUNNER_FOLDER}/survivors.json"
HIT_FIELDS = frozenset(hit_field.name for hit_field in dataclasses.fields(Hit))
MUTANT_FIELDS = frozenset(
    {"region", "first", "last", "column", "operator", "original", "replacement"}
)


class SurvivorsError(Exception):
    """A survivors file misfits its shape; the message names what is wrong."""


@dataclass(frozen=True)
class JobSteps:
    """What the job runs, in order: the Coverage gate, then the Mutation signal."""

    cover: Gate = coverage.GATE
    signal: Callable[[Diff, SuppressionList], MutationRun] = field(default=mutation_signal.SIGNAL)


@dataclass(frozen=True)
class MutationJob:
    """One run of the job: its Diff's ends, the Coverage gate's row, the signal's run and row.

    `run` and `survivors` are None while the Coverage gate is red, since no
    mutant is planted; a crashed signal has a `survivors` row with its crash
    and no run. `kept` holds each Survivor the Suppression list's keyed
    entries leave standing, whole, for the survivors file.
    """

    base: str
    tip: str
    cover: GateRow
    run: MutationRun | None = None
    survivors: CandidateRow | None = None
    kept: tuple[Survivor, ...] = ()

    @property
    def green(self) -> bool:
        """Whether the signal ran: the Coverage gate passed and the run did not crash."""
        return self.survivors is not None and self.survivors.crash is None


def run_job(diff: Diff, suppression: SuppressionList, steps: JobSteps) -> MutationJob:
    """Run the Coverage gate over the Diff, then, once it passes, the signal over the work tree."""
    cover = run_gate(steps.cover, diff, suppression)
    if cover.outcome is not Outcome.PASSED:
        return MutationJob(diff.base, diff.tip, cover)
    try:
        run = steps.signal(diff, suppression)
    except Exception as error:  # noqa: BLE001 - the signal's crash is the job's, reported
        crashed = CandidateRow(mutation_signal.ROW, crash=crash_text(error))
        return MutationJob(diff.base, diff.tip, cover, survivors=crashed)
    hits, suppressed = suppression_list.split((s.hit for s in run.survivors), suppression)
    row = CandidateRow(mutation_signal.ROW, tuple(hits), tuple(suppressed))
    kept = tuple(survivor for survivor in run.survivors if survivor.hit in hits)
    return MutationJob(diff.base, diff.tip, cover, run, row, kept)


def render(job: MutationJob) -> str:
    """Return the mutation report: the Coverage gate's result, the counts and each Survivor."""
    lines = [
        "# Mutation signal",
        "",
        f"Base `{job.base}`, tip `{job.tip}`.",
        "",
        f"{job.cover.row}: {job.cover.outcome}",
        "",
        *_body(job),
    ]
    return "\n".join(lines).rstrip("\n") + "\n"


def _body(job: MutationJob) -> list[str]:
    if job.survivors is None:
        tail = ["```text", *job.cover.tail, "```", ""]
        return ["No mutant is planted until the Coverage gate passes.", "", *tail]
    if job.survivors.crash is not None:
        tail = ["```text", *job.survivors.tail, "```", ""]
        return [f"{job.survivors.row}: {Outcome.CRASHED}", "", *tail]
    if job.run is None or job.run.fills == 0:
        return ["No Fill file the Diff changes: no mutant is planted."]
    return [*_counts(job.run), *_survivors(job.survivors)]


def _counts(run: MutationRun) -> list[str]:
    planting = run.planting
    return [
        (
            "| Fill files changed | Lines covered | Lines killed | Lines with a Survivor "
            "| Mutants counted | Of them timed out, a kill | Passed over: uncovered "
            "| Passed over: unrunnable | Passed over: suppressed |"
        ),
        "|---|---|---|---|---|---|---|---|---|",
        (
            f"| {run.fills} | {len(planting.lines)} | {run.killed} | {run.survived} "
            f"| {planting.counted} | {planting.timed_out} | {planting.uncovered} "
            f"| {planting.unrunnable} | {planting.suppressed} |"
        ),
        "",
        (
            "The tool runs every mutant on the lines the Diff changes; those on a covered line "
            "count and the rest are passed over. A line is reported once, by its smallest "
            "Survivor, else killed. Only generated tests kill."
        ),
        "",
    ]


def _survivors(row: CandidateRow) -> list[str]:
    lines = [
        f"## Survivors: {row.result}, {len(row.suppressed)} suppressed",
        "",
        (
            "Each is a missing Scenario, a Stop; speculative code, to delete; or an equivalent "
            "mutant, to suppress. None turns the job red."
        ),
        "",
    ]
    if row.candidates:
        lines += ["```text", *(str(hit) for hit in row.candidates), "```", ""]
    return lines


def survivors_text(job: MutationJob) -> str:
    """Return the survivors file: each Survivor kept, its hit's fields and its mutant whole.

    Each one the Suppression list's keyed entries suppress is listed apart, as its hit.
    """
    suppressed = job.survivors.suppressed if job.survivors is not None else ()
    record = {
        "survivors": [_survivor_record(survivor) for survivor in job.kept],
        "suppressed": [dataclasses.asdict(hit) for hit in suppressed],
    }
    return json.dumps(record, indent=2, ensure_ascii=False) + "\n"


def _survivor_record(survivor: Survivor) -> dict[str, Any]:
    mutant = survivor.mutant
    return {
        **dataclasses.asdict(survivor.hit),
        "mutant": {
            "region": survivor.region,
            "first": mutant.span.first,
            "last": mutant.span.last,
            "column": mutant.column,
            "operator": mutant.operator,
            "original": mutant.original,
            "replacement": mutant.replacement,
        },
    }


def read_survivors(text: str) -> tuple[Survivor, ...]:
    """Return the Survivors a survivors file keeps, whole, for the disposition class.

    Raises:
        SurvivorsError: the text is no survivors file, or a Survivor misses a field.
    """
    try:
        records: list[dict[str, Any]] = json.loads(text)["survivors"]
    except (KeyError, TypeError, ValueError) as error:
        msg = f"no survivors file: {error!r}"
        raise SurvivorsError(msg) from error
    if not isinstance(records, list):
        msg = f"no survivors file: its survivors are no list: {records!r}"
        raise SurvivorsError(msg)
    misfits = [record for record in records if not isinstance(record, dict) or not _fits(record)]
    if misfits:
        msg = f"a Survivor in the survivors file misfits a Survivor's fields: {misfits[0]!r}"
        raise SurvivorsError(msg)
    return tuple(_survivor(record) for record in records)


def _fits(record: dict[str, Any]) -> bool:
    mutant = record.get("mutant")
    return (
        set(record) == HIT_FIELDS | {"mutant"}
        and isinstance(mutant, dict)
        and set(mutant) == MUTANT_FIELDS
    )


def _survivor(record: dict[str, Any]) -> Survivor:
    fields = record["mutant"]
    hit = Hit(**{name: record[name] for name in HIT_FIELDS})
    mutant = Mutant(
        hit.path,
        Span(fields["first"], fields["last"]),
        fields["column"],
        fields["operator"],
        fields["original"],
        fields["replacement"],
        MutantStatus.SURVIVED,
    )
    return mutation_signal.Survivor(hit, fields["region"], mutant)


def write_outputs(home: Path, job: MutationJob) -> None:
    """Write the mutation report, and the survivors file once the signal ran, at the home."""
    ignore_runner_folder(home)
    write_text(home / MUTATION_REPORT, render(job))
    if job.green and job.survivors is not None:
        write_text(home / SURVIVORS, survivors_text(job))


def summary_lines(job: MutationJob) -> list[str]:
    """Return what the program prints: the Coverage gate's result, the signal's, the verdict."""
    lines = [f"$ {job.cover.row}: {job.cover.outcome}"]
    if job.survivors is None:
        lines += [*(f"  {line}" for line in job.cover.tail), "mutation: no mutant planted"]
    else:
        lines += [f"$ {job.survivors.row}: {job.survivors.result}"]
        lines += [f"  {line}" for line in job.survivors.tail]
    verdict = "green" if job.green else "red"
    lines.append(f"mutation: {verdict}; report at {MUTATION_REPORT}")
    return lines


def parse_diff(argv: Sequence[str], github: GitHub | None = None) -> Diff:
    """Return the Diff the command line asks for: from the base's merge base to HEAD.

    A command line naming no base diffs from the open pull request's, as the gate job does.
    """
    parser = argparse.ArgumentParser(prog="mutation", description="Run the Mutation signal.")
    parser.add_argument("home", type=Path, help="the context's home")
    parser.add_argument(
        "--base", help="the revision the diff runs from; the open pull request's base if not given"
    )
    arguments = parser.parse_args(argv)
    home: Path = arguments.home
    tip = git.head(home)
    base = git.merge_base(home, arguments.base or ci_base(home, github), tip)
    return Diff(home, base, tip)


def main(argv: Sequence[str], steps: JobSteps | None = None, github: GitHub | None = None) -> int:
    """Run the mutation job at the home `argv` names; 0 once the signal ran, 1 if it did not."""
    diff = parse_diff(argv, github)
    suppression = suppression_list.read_at(diff.home, diff.base)
    job = run_job(diff, suppression, steps or JobSteps())
    write_outputs(diff.home, job)
    print("\n".join(summary_lines(job)))  # noqa: T201 - the program's report
    return GREEN if job.green else RED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
