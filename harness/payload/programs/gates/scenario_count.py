"""The test-count Gate, HAR-GATE-TESTCOUNT (ADR-0021, ADR-0032): every Scenario ran and passed.

A read-only test can be got past without passing it, by skipping it,
excluding it in the runner's configuration or deleting it. However it was
done, the Slice then has fewer Scenario tests that executed and passed than
Scenarios in its Context model, so the Gate counts, per Slice, the Scenarios
whose test, found by its titles (`scenario_names.py`) in a generated Scenario
test file, executed and passed, and holds that count to the Context model's.
A test renamed or moved out of its Rule's group counts for no Scenario.

A Slice a never-filled region holds, another ticket's, is counted and never
short (`scenario_ring.never_filled`). It reads the unit suite's run, shuffled
by the Diff's seed, as HAR-GATE-SCEN does, and the Context model in the work
tree. Its counts join the Evidence
report's; a hit names the Slice's file in the Context model.
"""

from collections import defaultdict
from typing import TYPE_CHECKING

from payload.programs.context_model import DIRECTORY, load_context_model
from payload.programs.gates.gate import GATE_JOB, Counted, Gate, SliceCount
from payload.programs.gates.hit import Rule
from payload.programs.gates.scenario_ring import never_filled, run_unit_tests, scenario_tests
from payload.programs.scenario_names import scenario_titles
from payload.programs.suite_report import Status

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Mapping, Sequence
    from pathlib import Path

    from payload.programs.context_model import Slice
    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.suite_report import FileResult

ROW = "HAR-GATE-TESTCOUNT"
UNRECONCILED = Rule(ROW, "count-unreconciled", ROW)
RULES = (UNRECONCILED,)
EXECUTED = frozenset({Status.PASSED, Status.FAILED})


def statuses(
    results: Sequence[FileResult], scenarios: Collection[str]
) -> Mapping[tuple[str, ...], tuple[Status, ...]]:
    """Return how each test of the Scenario test files ended, by its titles, outermost first."""
    found: defaultdict[tuple[str, ...], list[Status]] = defaultdict(list)
    for file in results:
        if file.path in scenarios:
            for outcome in file.outcomes:
                found[(*outcome.groups, outcome.title)].append(outcome.status)
    return {titles: tuple(ended) for titles, ended in found.items()}


def slice_count(slice_: Slice, ended: Mapping[tuple[str, ...], tuple[Status, ...]]) -> SliceCount:
    """Return how many of the Slice's Scenarios have a test that executed, and one that passed.

    A Scenario's test passed when every test of its titles passed.
    """
    owed = [
        scenario_titles(slice_.name, rule.name, scenario.title)
        for rule, scenario in slice_.ruled_scenarios
    ]
    runs = [ended.get(titles, ()) for titles in owed]
    return SliceCount(
        slice=slice_.name,
        executed=sum(1 for run in runs if any(status in EXECUTED for status in run)),
        passed=sum(1 for run in runs if run and all(s is Status.PASSED for s in run)),
        scenarios=len(owed),
    )


def judge(
    counts: Sequence[SliceCount], slices: Sequence[Slice], held: Collection[str] = ()
) -> list[Hit]:
    """Return a hit per Slice whose Scenario tests that executed and passed fall short of its model.

    Each hit names the Slice's file in the Context model. A Slice in `held`, a
    never-filled region's, is never short.
    """
    sources = {slice_.name: f"{DIRECTORY}/{slice_.source}" for slice_ in slices}
    return [
        UNRECONCILED.hit(
            sources[count.slice],
            f"{count.slice}: {count.executed} Scenario tests executed and {count.passed} passed "
            f"of the {count.scenarios} Scenarios in the Context model",
        )
        for count in counts
        if count.passed != count.scenarios and count.slice not in held
    ]


def gate(*, run: Callable[[Path, int | None], Sequence[FileResult]] = run_unit_tests) -> Gate:
    """Return the Gate that counts each Slice's Scenario tests at the Diff's home against its model.

    `run` runs the unit suite at a home, shuffled by the Diff's seed, and
    returns each test file's results. A Legacy context has no Scenario test,
    and the suite is not run.
    """

    def counted(diff: Diff) -> Counted:
        scenarios = scenario_tests(diff.home)
        if not scenarios:
            return Counted((), ())
        ended = statuses(run(diff.home, diff.seed), frozenset(scenarios))
        slices = load_context_model(diff.home).slices
        counts = tuple(slice_count(slice_, ended) for slice_ in slices)
        return Counted(tuple(judge(counts, slices, never_filled(diff))), counts)

    return Gate(ROW, RULES, lambda diff: counted(diff).hits, GATE_JOB, counted)


GATE = gate()
