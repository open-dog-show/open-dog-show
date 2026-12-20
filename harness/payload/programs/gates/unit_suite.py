"""The shuffled unit-suite Gate, HAR-GATE-UNITS (ADR-0046): Legacy tests pass in any order.

A Legacy context has no Scenario ring, so its own tests are what a change
answers to, and a test that leans on another's state or order passes only
until the order changes. The Gate runs the unit suite once, shuffled by the
Diff's seed, which the Evidence report records, so a failing order is
reproduced by rerunning the Claim with it; the integration and Journey
tests are the integration workflow's. Each test that fails is a hit on its
file, its full name as the hunk, so a baseline entry keys that test alone;
a test file that fails to load is a hit on the whole file. A skipped test
is no hit: a Legacy context's own skips are its owners'. It reads the work
tree, and carries CC-TST-03 in a Legacy context.
"""

from typing import TYPE_CHECKING

from payload.programs.gates.gate import GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.gates.scenario_ring import run_unit_tests
from payload.programs.judgement_set.model import ContextKind
from payload.programs.scenario_names import full_name
from payload.programs.suite_report import Status

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence
    from pathlib import Path

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.suite_report import FileResult

ROW = "HAR-GATE-UNITS"
TEST_FAILED = Rule(ROW, "test-failed", "CC-TST-03")
TEST_UNLOADED = Rule(ROW, "test-unloaded", "CC-TST-03")
RULES = (TEST_FAILED, TEST_UNLOADED)


def judge(results: Sequence[FileResult], seed: int | None) -> list[Hit]:
    """Return a hit per failed test and per test file that did not load, in the run's order."""
    return [hit for file in results for hit in _file_hits(file, seed)]


def _file_hits(file: FileResult, seed: int | None) -> Iterator[Hit]:
    order = "in declared order" if seed is None else f"shuffled by seed {seed}"
    if not file.ran:
        yield TEST_UNLOADED.hit(file.path, f"did not run {order}: the file failed to load")
        return
    for outcome in file.outcomes:
        if outcome.status is Status.FAILED:
            test = full_name((*outcome.groups, outcome.title))
            yield TEST_FAILED.hit(file.path, f"{test!r} failed {order}", test)


def gate(*, run: Callable[[Path, int | None], Sequence[FileResult]] = run_unit_tests) -> Gate:
    """Return the Gate that runs the unit suite at the Diff's home, shuffled by its seed.

    `run` runs the unit suite at a home, shuffled by a seed, and returns each test file's results.

    Raises:
        ToolError: from `run`, a run the runner wrote no report of.
    """

    def judged(diff: Diff) -> list[Hit]:
        return judge(run(diff.home, diff.seed), diff.seed)

    return Gate(ROW, RULES, judged, GATE_JOB, context=ContextKind.LEGACY)


GATE = gate()
