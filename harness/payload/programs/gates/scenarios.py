"""The Scenario Gate, HAR-GATE-SCEN (ADR-0020, ADR-0021, ADR-0033): every Scenario test passes.

A Scenario is an example the human approved, and its generated test is the
Slice's only oracle of behaviour, so every one must pass: a test that fails,
a test that skips itself, which an unfilled region's does while its Fill
file is still the scaffold, and a Scenario test file that fails to load each
break the row. The Gate runs the unit suite once, shuffled by the Diff's
seed, which the Evidence report records, as the Contract Gate's run is
(ADR-0046), and judges the generated Scenario test files alone; a test file
the run never reports, deleted or excluded, is HAR-GATE-TESTCOUNT's to count.
A skip on a Slice a never-filled region holds is another ticket's, and no hit
(`scenario_ring.never_filled`); a failure is a hit on any Slice. It reads the
work tree; its hits name the test file, and the test in their reason.
"""

from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.gates.gate import GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.gates.scenario_ring import never_filled, run_unit_tests, scenario_tests
from payload.programs.scenario_names import full_name
from payload.programs.suite_report import Status

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
    from pathlib import Path

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.suite_report import FileResult

ROW = "HAR-GATE-SCEN"
FAILED = Rule(ROW, "scenario-failed", ROW)
SKIPPED = Rule(ROW, "scenario-skipped", ROW)
UNLOADED = Rule(ROW, "scenario-unloaded", ROW)
RULES = (FAILED, SKIPPED, UNLOADED)
STATUS_RULES: Mapping[Status, Rule] = MappingProxyType(
    {Status.FAILED: FAILED, Status.SKIPPED: SKIPPED}
)


def _file_hits(file: FileResult, held: Collection[str]) -> Iterator[Hit]:
    """Yield a hit per test of a Scenario test file that did not pass; one if it did not load.

    A skip of a Slice in `held`, its outermost group, is none.
    """
    if not file.ran:
        yield UNLOADED.hit(file.path, "did not run: the file failed to load")
        return
    for outcome in file.outcomes:
        if outcome.status is Status.PASSED:
            continue
        if outcome.status is Status.SKIPPED and outcome.groups[:1] and outcome.groups[0] in held:
            continue
        test = full_name((*outcome.groups, outcome.title))
        yield STATUS_RULES[outcome.status].hit(file.path, f"{test!r} {outcome.status}")


def judge(
    results: Sequence[FileResult], scenarios: Collection[str], held: Collection[str] = ()
) -> list[Hit]:
    """Return the hits on a unit-suite run: each Scenario test that did not pass, by its file.

    `scenarios` names the generated Scenario test files; the run's other files
    are not judged. `held` names the Slices a never-filled region holds, whose
    skips are no hit.
    """
    return [hit for file in results if file.path in scenarios for hit in _file_hits(file, held)]


def gate(*, run: Callable[[Path, int | None], Sequence[FileResult]] = run_unit_tests) -> Gate:
    """Return the Gate that runs the unit suite at the Diff's home and judges its Scenario tests.

    `run` runs the unit suite at a home, shuffled by the Diff's seed, and
    returns each test file's results. A Legacy context has no Scenario test,
    and the suite is not run.
    """

    def judged(diff: Diff) -> list[Hit]:
        scenarios = scenario_tests(diff.home)
        if not scenarios:
            return []
        return judge(run(diff.home, diff.seed), frozenset(scenarios), never_filled(diff))

    return Gate(ROW, RULES, judged, GATE_JOB)


GATE = gate()
