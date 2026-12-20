"""The Evidence report (ADR-0032, ADR-0034, ADR-0046): what the Gate runner writes on every Claim.

One row per Gate with its result, its hits kept and suppressed, the tail of
any failure and its token usage; the counts, the Scenario tests a counting Gate
counted among them (HAR-GATE-TESTCOUNT); each Candidate-set script's row,
whose candidates await a disposition and never turn the report red; each
program the Claim ran, with its token usage; the Claim's shuffled-order seed
and the command that reruns it; the Claim and attempt counts, CI's from its
report comments or the local run log's prediction, and the caps they reach,
which turn the report red; and the agent's four fields as written. A Gate row's token
usage is an exact 0: a Gate is rung 2, a script that never calls a model
(ADR-0031). Only a program row can carry a measured count, and a usage nobody
measured renders `unknown`, never zero.
The rendering reads no clock, so one Claim renders the same bytes. On CI's
comment it is folded below the trust ledger (`runner/comment.py`).
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from payload.programs.evidence.fields import HEADINGS, RUNNER_FOLDER
from payload.programs.runner.handover import STOP_USAGE

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.evidence.fields import AgentFields
    from payload.programs.gates.gate import SliceCount
    from payload.programs.gates.hit import Hit
    from payload.programs.runner.counter import Tally

REPORT = f"{RUNNER_FOLDER}/evidence-report.md"
TAIL_LINES = 20
NO_TOKENS = 0


def last_lines(lines: Sequence[str]) -> tuple[str, ...]:
    """Return the failing tail: the last `TAIL_LINES` lines of a failure's output."""
    return tuple(lines[-TAIL_LINES:])


class Outcome(StrEnum):
    """A Gate's result in one Claim."""

    PASSED = "pass"
    HIT = "hit"
    CRASHED = "crash"


@dataclass(frozen=True)
class GateRow:
    """One Gate's row: its id, the hits it kept and those suppressed, a crash, and its tokens.

    `counts` holds a counting Gate's per-Slice counts; none for any other Gate.
    `warnings` holds what a warning Gate warns of, which never fails the row.
    `allowed` holds the hits an open orphan of a re-fill's Translation branch
    explains, which the report states and which never fail the row (ADR-0061).
    """

    row: str
    hits: tuple[Hit, ...] = ()
    suppressed: tuple[Hit, ...] = ()
    crash: str | None = None
    tokens: int = NO_TOKENS
    counts: tuple[SliceCount, ...] = ()
    warnings: tuple[str, ...] = ()
    allowed: tuple[Hit, ...] = ()

    @property
    def outcome(self) -> Outcome:
        """Return the Gate's result: crashed, hit by a hit no entry suppresses, or passed."""
        if self.crash is not None:
            return Outcome.CRASHED
        return Outcome.HIT if self.hits else Outcome.PASSED

    @property
    def tail(self) -> tuple[str, ...]:
        """Return the last lines of the Gate's failure: what it raised, or its kept hits."""
        lines = self.crash.splitlines() if self.crash is not None else [str(h) for h in self.hits]
        return last_lines(lines)


@dataclass(frozen=True)
class CandidateRow:
    """One Candidate-set script's row: its id, its candidates kept and suppressed, and a crash."""

    row: str
    candidates: tuple[Hit, ...] = ()
    suppressed: tuple[Hit, ...] = ()
    crash: str | None = None

    @property
    def result(self) -> str:
        """Return the script's result: crashed, or how many candidates await a disposition."""
        if self.crash is not None:
            return Outcome.CRASHED
        return f"{len(self.candidates)} awaiting disposition"

    @property
    def tail(self) -> tuple[str, ...]:
        """Return the last lines of what the script raised, or of its kept candidates."""
        if self.crash is not None:
            return last_lines(self.crash.splitlines())
        return last_lines([str(candidate) for candidate in self.candidates])


@dataclass(frozen=True)
class ProgramRow:
    """One program the Claim ran: its name, its command, its tokens, the files it rewrote.

    `tokens` is None when nobody measured it; `crash` is what it raised, if anything.
    """

    name: str
    command: str
    tokens: int | None
    wrote: tuple[str, ...]
    crash: str | None = None

    @property
    def tail(self) -> tuple[str, ...]:
        """Return the last lines of what the program raised; none when it did not."""
        return last_lines(self.crash.splitlines() if self.crash is not None else [])


@dataclass(frozen=True)
class ScenarioTally:
    """The Scenario tests a counting Gate counted: executed and passed, of the Context model's."""

    executed: int
    passed: int
    scenarios: int


@dataclass(frozen=True)
class Counts:
    """The Claim's counts: Gates run, passed, hit and crashed; hits kept and suppressed.

    `scenario_tests` is None when no counting Gate counted a Scenario test.
    """

    gates: int
    passed: int
    hit: int
    crashed: int
    hits: int
    suppressed: int
    scenario_tests: ScenarioTally | None = None


def slice_counts(rows: Sequence[GateRow]) -> list[SliceCount]:
    """Return every per-Slice count the counting Gates' rows hold, in row order."""
    return [count for row in rows for count in row.counts]


def scenario_tally(rows: Sequence[GateRow]) -> ScenarioTally | None:
    """Return the Scenario tests every counting Gate's row counted, summed; None if none did."""
    counts = slice_counts(rows)
    if not counts:
        return None
    return ScenarioTally(
        executed=sum(count.executed for count in counts),
        passed=sum(count.passed for count in counts),
        scenarios=sum(count.scenarios for count in counts),
    )


@dataclass(frozen=True)
class EvidenceReport:
    """One Claim's Evidence report.

    `tally` is None when no Claim is counted, as on a push with no pull request;
    `cap` says why the counts reach a cap, and is empty when they reach none;
    `open_stops` names each Stop still open on a ticket the Claim's pull request closes;
    `orphans` names each orphan open at a re-fill's base, its Translation branch's.
    """

    base: str
    tip: str
    seed: int
    command: str
    rows: tuple[GateRow, ...]
    programs: tuple[ProgramRow, ...]
    fields: AgentFields
    tally: Tally | None
    candidates: tuple[CandidateRow, ...] = ()
    cap: tuple[str, ...] = ()
    open_stops: tuple[str, ...] = ()
    orphans: tuple[str, ...] = ()

    @property
    def held(self) -> bool:
        """Whether the counter holds the Claim red: a cap reached, or a Stop still open."""
        return bool(self.cap or self.open_stops)

    @property
    def green(self) -> bool:
        """Whether every Gate passed, every program and script ran, and the counter holds nothing.

        A candidate awaiting a disposition leaves the report green.
        """
        gates = all(row.outcome is Outcome.PASSED for row in self.rows)
        programs = all(program.crash is None for program in self.programs)
        scripts = all(row.crash is None for row in self.candidates)
        return gates and programs and scripts and not self.held

    def row_command(self, row: str) -> str:
        """Return the exact command that reruns one Gate of the Claim over the same Diff."""
        return f"{self.command} --gate {row}"

    @property
    def counts(self) -> Counts:
        """Return the Claim's counts."""
        outcomes = [row.outcome for row in self.rows]
        return Counts(
            gates=len(self.rows),
            passed=outcomes.count(Outcome.PASSED),
            hit=outcomes.count(Outcome.HIT),
            crashed=outcomes.count(Outcome.CRASHED),
            hits=sum(len(row.hits) for row in self.rows),
            suppressed=sum(len(row.suppressed) for row in self.rows),
            scenario_tests=scenario_tally(self.rows),
        )


def tokens_text(tokens: int | None) -> str:
    """Return a token usage as the report shows it: the count, or `unknown`."""
    return "unknown" if tokens is None else str(tokens)


def summary(report: EvidenceReport) -> str:
    """Return the report's verdict line: green or red, the counts, the seed and what holds it."""
    counts = report.counts
    tally = f"{counts.hits} hit{'s' * (counts.hits != 1)}, {counts.suppressed} suppressed"
    ring = _ring(counts.scenario_tests)
    if report.green:
        return (
            f"**Green**: every one of {counts.gates} Gates passes; {tally}{ring}; "
            f"seed {report.seed}"
        )
    failing = counts.hit + counts.crashed
    crashed = [p.name for p in report.programs if p.crash is not None]
    crashed += [row.row for row in report.candidates if row.crash is not None]
    programs = f"; {', '.join(crashed)} crashed" if crashed else ""
    cap = "; the cap is reached" if report.cap else ""
    cap += "; a Stop is open" if report.open_stops else ""
    return (
        f"**Red**: {failing} of {counts.gates} Gates hit or crashed; {tally}{ring}; "
        f"seed {report.seed}{programs}{cap}"
    )


def _ring(tally: ScenarioTally | None) -> str:
    if tally is None:
        return ""
    return (
        f"; Scenario tests: {tally.executed} executed and {tally.passed} passed "
        f"of {tally.scenarios} Scenarios"
    )


def _tally(counted: Tally | None) -> list[str]:
    if counted is None:
        return []
    attempts = "; ".join(f"`{identity}` {count}" for identity, count in counted.attempts)
    claim = f"Claim {counted.claims} on `{counted.branch}`"
    failing = f"{counted.failing} failing"
    line = f"{claim}, {counted.source}: {failing}; attempts per Failure identity"
    return [f"{line}: {attempts or 'none'}.", ""]


def _cap(cap: Sequence[str]) -> list[str]:
    if not cap:
        return []
    line = (
        f"**Cap reached** (ADR-0032): {'; '.join(cap)}. The loop ends here: issue the Stop "
        f"with `{STOP_USAGE}`; every later Claim is red until its Handover is posted."
    )
    return [line, ""]


def _open_stops(stops: Sequence[str]) -> list[str]:
    if not stops:
        return []
    return [f"**Stop open** (ADR-0032): {'; '.join(stops)}.", ""]


def _gate_table(report: EvidenceReport) -> list[str]:
    return [
        "## Gates",
        "",
        "| Gate | Result | Hits | Suppressed | Tokens | Command |",
        "|---|---|---|---|---|---|",
        *(
            f"| {row.row} | {row.outcome} | {len(row.hits)} | {len(row.suppressed)} "
            f"| {tokens_text(row.tokens)} | `{report.row_command(row.row)}` |"
            for row in report.rows
        ),
        "",
    ]


def _scenario_table(report: EvidenceReport) -> list[str]:
    counts = slice_counts(report.rows)
    if not counts:
        return []
    return [
        "## Scenario tests",
        "",
        "| Slice | Scenarios | Executed | Passed |",
        "|---|---|---|---|",
        *(
            f"| {count.slice} | {count.scenarios} | {count.executed} | {count.passed} |"
            for count in counts
        ),
        "",
    ]


def _candidate_table(report: EvidenceReport) -> list[str]:
    if not report.candidates:
        return []
    lines = [
        "## Candidate sets",
        "",
        "Each candidate awaits a disposition; none turns the report red.",
        "",
        "| Script | Result | Suppressed |",
        "|---|---|---|",
        *(f"| {row.row} | {row.result} | {len(row.suppressed)} |" for row in report.candidates),
        "",
    ]
    for row in report.candidates:
        if row.tail:
            lines += [f"### {row.row}: {row.result}", "", "```text", *row.tail, "```", ""]
    return lines


def warning_lines(rows: Sequence[GateRow]) -> list[str]:
    """Return each Gate's warnings, one line each and named by the Gate; none when none warns."""
    return [f"{row.row}: {warning}" for row in rows for warning in row.warnings]


def _warnings(report: EvidenceReport) -> list[str]:
    lines = warning_lines(report.rows)
    if not lines:
        return []
    return [
        "## Warnings",
        "",
        "None of these fails the Claim.",
        "",
        *(f"- {line}" for line in lines),
        "",
    ]


def _open_orphans(report: EvidenceReport) -> list[str]:
    explained = [hit for row in report.rows for hit in row.allowed]
    if not (report.orphans or explained):
        return []
    return [
        "## Open orphans",
        "",
        (
            "The pull request targets a Translation branch, whose generator reports these "
            "orphans open at the base. A red one of them explains does not block (ADR-0061):"
        ),
        "",
        *(f"- {orphan}" for orphan in report.orphans),
        "",
        "The reds they explain:",
        "",
        *(f"- {hit}" for hit in explained),
        *(["- none"] if not explained else []),
        "",
    ]


def _tails(report: EvidenceReport) -> list[str]:
    lines: list[str] = []
    for row in report.rows:
        if row.outcome is not Outcome.PASSED:
            lines += [f"### {row.row}: {row.outcome}", "", "```text", *row.tail, "```", ""]
    for program in report.programs:
        if program.crash is not None:
            lines += [f"### {program.name}: crash", "", "```text", *program.tail, "```", ""]
    return lines


def _program_table(report: EvidenceReport) -> list[str]:
    return [
        "## Programs",
        "",
        "| Program | Command | Tokens | Rewrote |",
        "|---|---|---|---|",
        *(
            f"| {p.name} | `{p.command}` | {tokens_text(p.tokens)} "
            f"| {', '.join(p.wrote) or 'nothing'} |"
            for p in report.programs
        ),
        "",
    ]


def claim_lines(report: EvidenceReport) -> list[str]:
    """Return what the counter says of the Claim: a cap reached, the open Stops, the counts."""
    return [*_cap(report.cap), *_open_stops(report.open_stops), *_tally(report.tally)]


def field_lines(fields: AgentFields) -> list[str]:
    """Return the agent's four fields as the Claim read them, each under its heading."""
    lines: list[str] = []
    for heading in HEADINGS:
        lines += [f"## {heading}", "", fields.sections.get(heading) or "_missing_", ""]
    return lines


def render(report: EvidenceReport) -> str:
    """Return the report as Markdown, the same bytes for the same Claim."""
    lines = [
        "# Evidence report",
        "",
        summary(report),
        "",
        f"Base `{report.base}`, tip `{report.tip}`. Rerun: `{report.command}`",
        "",
        *claim_lines(report),
        *_gate_table(report),
        *_scenario_table(report),
        *_warnings(report),
        *_open_orphans(report),
        *_tails(report),
        *_candidate_table(report),
        *_program_table(report),
        *field_lines(report.fields),
    ]
    return "\n".join(lines).rstrip("\n") + "\n"
