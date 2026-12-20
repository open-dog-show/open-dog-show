"""The integration workflow's program (ADR-0022, ADR-0032, ADR-0073): real adapters, then journeys.

Run as `python -m payload.programs.runner.integration <context-home>
[--base <revision>] [--main]` by the integration workflow. It has the
workflow's two triggers:
- on a Slice pull request, the push workflow's last job, it runs the Contract
  Gate over the real adapters' halves, from the base's merge base with the
  checked-out commit, as a Claim's Diff runs; the fakes' halves are the gate
  job's. At a Legacy home it runs the diff-coverage Gate in its place, over
  the unit and integration suites together (ADR-0046);
- on main, with `--main`, it runs the same Gate over the push, from the
  commit main stood at before it, which the workflow passes as `--base`, or
  else the pushed commit's first parent, so a fast-forward or rebased push is
  judged whole; then the Journey set: each Journey test against an instance
  of its own, started on the runner (`instance.py`), judged by HAR-GATE-JOURNEY
  and by the crash script, HAR-GATE-CRASH, over the one run of the set.

The Suppression list at the Diff's base splits the hits, as a Claim's are.
It writes the integration report, `.gate-runner/integration-report.md`, the
job's check summary, and on main, when a journey is red, the red journeys
for the repair-ticket step (`red_journeys.py`, `repair.py`). A red run fails the job, so the
target's own deploy, which waits on the workflow's green run on main, does
not start. The program prints the report's rows and exits 0 on a green run
and 1 on a red one.
"""

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git, suppression_list
from payload.programs.evidence.fields import RUNNER_FOLDER
from payload.programs.evidence.report import Outcome
from payload.programs.files import write_text
from payload.programs.gates import contract, crash, diff_coverage, journey
from payload.programs.gates.gate import Diff, runs_at
from payload.programs.instance import run_journey_set
from payload.programs.journeys import journey_name
from payload.programs.region_manifest import context_kind
from payload.programs.runner.claim import run_gate
from payload.programs.runner.program import GREEN, RED, ci_base, ignore_runner_folder
from payload.programs.runner.red_journeys import (
    JOURNEY_SET,
    RED_JOURNEYS,
    RedJourney,
    RedRun,
    red_text,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from payload.programs.evidence.report import GateRow
    from payload.programs.gates.gate import Gate
    from payload.programs.github import GitHub
    from payload.programs.journey_run import JourneyRun
    from payload.programs.judgement_set.model import ContextKind

INTEGRATION_REPORT = f"{RUNNER_FOLDER}/integration-report.md"
# The workflow file this program runs in, whose runs on main spec-done and the Review sheet read.
INTEGRATION_WORKFLOW = "harness-integration.yml"
JOURNEY_ROWS = frozenset({journey.ROW, crash.ROW})
# The commit GitHub names as a push's `before` when the branch had none.
NO_COMMIT = "0" * 40


@dataclass(frozen=True)
class Steps:
    """What the program runs: the real Contract halves, the Journey set, the diff coverage."""

    contract: Gate = contract.REAL_GATE
    journeys: Callable[[Path], Sequence[JourneyRun]] = field(default=run_journey_set)
    diff_coverage: Gate = diff_coverage.GATE


@dataclass(frozen=True)
class IntegrationRun:
    """One run of the program: its Diff's ends, whether on main, and a row per Gate it ran."""

    base: str
    tip: str
    on_main: bool
    rows: tuple[GateRow, ...]

    @property
    def green(self) -> bool:
        """Whether every Gate passed."""
        return all(row.outcome is Outcome.PASSED for row in self.rows)


class Once:
    """A Journey set run at most once for both Journey Gates, its failure kept as its result."""

    def __init__(self, run: Callable[[Path], Sequence[JourneyRun]]) -> None:
        """Hold the run, not yet made."""
        self._run = run
        self._made: tuple[Sequence[JourneyRun] | None, Exception | None] | None = None

    def __call__(self, home: Path) -> Sequence[JourneyRun]:
        """Return the runs at the home, made the first time; raise what that run raised."""
        if self._made is None:
            try:
                self._made = (self._run(home), None)
            except Exception as error:  # noqa: BLE001 - kept, and raised to each Gate that asks
                self._made = (None, error)
        runs, failure = self._made
        if failure is not None:
            raise failure
        return runs or ()


def gates_of(steps: Steps, home: ContextKind, *, on_main: bool) -> tuple[Gate, ...]:
    """Return the Gates a run makes at a home of a context kind, those its row names it for.

    On a Slice pull request the real Contract halves and the diff coverage, on
    main the Contract halves and the two Journey Gates; a stormed home runs
    the stormed ones and a Legacy home the Legacy one (`gate.runs_at`).
    """
    made: tuple[Gate, ...]
    if not on_main:
        made = (steps.contract, steps.diff_coverage)
    else:
        runs = Once(steps.journeys)
        made = (steps.contract, journey.gate(run=runs), crash.gate(run=runs))
    return tuple(gate for gate in made if runs_at(gate, home))


def run_integration(diff: Diff, steps: Steps, *, on_main: bool) -> IntegrationRun:
    """Run the trigger's Gates over the Diff, split by the Suppression list at its base."""
    suppression = suppression_list.read_at(diff.home, diff.base)
    gates = gates_of(steps, context_kind(diff.home), on_main=on_main)
    rows = tuple(run_gate(gate, diff, suppression) for gate in gates)
    return IntegrationRun(diff.base, diff.tip, on_main, rows)


def red_journeys(rows: Sequence[GateRow], home: Path) -> tuple[RedJourney, ...]:
    """Return each red journey of a run on main: its test's kept hits, or the set that crashed."""
    journeys = [row for row in rows if row.row in JOURNEY_ROWS]
    crashed = [row.crash for row in journeys if row.crash is not None]
    if crashed:
        return (RedJourney(JOURNEY_SET, JOURNEY_SET, crash=crashed[0]),)
    tests = sorted({hit.path for row in journeys for hit in row.hits})
    return tuple(
        RedJourney(
            test,
            journey_name(home, test),
            tuple(hit for row in journeys for hit in row.hits if hit.path == test),
        )
        for test in tests
    )


def render(run: IntegrationRun) -> str:
    """Return the integration report: the trigger, the Diff's ends, and each Gate's result."""
    trigger = "a merge to main" if run.on_main else "a Slice pull request"
    lines = [
        "# Integration",
        "",
        f"On {trigger}: base `{run.base}`, tip `{run.tip}`.",
        "",
        *(f"- {row.row}: {row.outcome}" for row in run.rows),
        "",
    ]
    for row in run.rows:
        if row.outcome is not Outcome.PASSED:
            lines += [f"## {row.row}: {row.outcome}", "", "```text", *row.tail, "```", ""]
    blocked = ": the target's deploy waits for a green run on main" if run.on_main else ""
    lines.append("**Green**." if run.green else f"**Red**{blocked}.")
    return "\n".join(lines) + "\n"


def row_lines(row: GateRow) -> list[str]:
    """Return what the program prints of a row: its result, and a failing row's tail."""
    tail = [] if row.outcome is Outcome.PASSED else [f"  {line}" for line in row.tail]
    return [f"$ {row.row}: {row.outcome}", *tail]


def write_outputs(home: Path, run: IntegrationRun) -> None:
    """Write the report, and on main the red journeys when there are any, at the home."""
    ignore_runner_folder(home)
    write_text(home / INTEGRATION_REPORT, render(run))
    (home / RED_JOURNEYS).unlink(missing_ok=True)
    if not run.on_main:
        return
    reds = red_journeys(run.rows, home)
    if reds:
        write_text(home / RED_JOURNEYS, red_text(RedRun(run.tip, run.base, reds)))


def parse_run(argv: Sequence[str], github: GitHub | None = None) -> tuple[Diff, bool]:
    """Return the Diff the command line asks for, and whether it is a run on main.

    A Slice's command line naming no base diffs from the open pull request's,
    as the gate job does.
    """
    parser = argparse.ArgumentParser(prog="integration", description="Run the integration job.")
    parser.add_argument("home", type=Path, help="the context's home")
    parser.add_argument(
        "--base",
        help="a Slice's: the revision its diff runs from, its open pull request's base if not "
        "given; "
        "on main: the commit main stood at before the push, its first parent if not given",
    )
    parser.add_argument("--main", action="store_true", help="a push to main: run the journeys")
    arguments = parser.parse_args(argv)
    home: Path = arguments.home
    tip = git.head(home)
    if arguments.main:
        given = arguments.base not in {None, "", NO_COMMIT}
        return Diff(home, arguments.base if given else git.first_parent(home, tip), tip), True
    base = arguments.base or ci_base(home, github)
    return Diff(home, git.merge_base(home, base, tip), tip), False


def main(argv: Sequence[str], steps: Steps | None = None, github: GitHub | None = None) -> int:
    """Run the integration job at the home `argv` names; 0 green, 1 red."""
    diff, on_main = parse_run(argv, github)
    run = run_integration(diff, steps or Steps(), on_main=on_main)
    write_outputs(diff.home, run)
    print("\n".join(line for row in run.rows for line in row_lines(row)))  # noqa: T201 - the program's report
    verdict = "green" if run.green else "red"
    print(f"integration: {verdict}; report at {INTEGRATION_REPORT}")  # noqa: T201 - the program's report
    return GREEN if run.green else RED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
