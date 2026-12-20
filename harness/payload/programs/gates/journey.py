"""The Journey Gate, HAR-GATE-JOURNEY (ADR-0022, ADR-0032, ADR-0073): the Journey set is green.

A Journey test executes one accepted journey through the product's real
outside; once it passes it is a regression test, and a red one on main blocks
deployment and opens a repair ticket. The integration workflow on main runs
every Journey test, each against an instance of its own (`instance.py`), and
the Gate judges each file's results: a test that fails, a test that skips
itself, and a file that fails to load each break the row. A Journey test
deleted over the Diff's range breaks it too, since its journey keeps its test,
and one moved or renamed is kept.

Every Journey test present is in the set: the first slice's is hand-written
and runnable, and a set that tells work in progress apart waits for the
generated Journey tests. Its hits name the test file, and the test in their
reason.
"""

from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.gates.gate import ON_MAIN, Gate
from payload.programs.gates.hit import Rule
from payload.programs.instance import run_journey_set
from payload.programs.scenario_names import full_name
from payload.programs.suite_report import Status
from payload.programs.target_config import Stack, load_target_config
from payload.programs.typescript import profile

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping, Sequence
    from pathlib import Path

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.journey_run import JourneyRun

ROW = "HAR-GATE-JOURNEY"
FAILED = Rule(ROW, "journey-failed", ROW)
SKIPPED = Rule(ROW, "journey-skipped", ROW)
UNLOADED = Rule(ROW, "journey-unloaded", ROW)
DELETED = Rule(ROW, "journey-deleted", ROW)
RULES = (FAILED, SKIPPED, UNLOADED, DELETED)
STATUS_RULES: Mapping[Status, Rule] = MappingProxyType(
    {Status.FAILED: FAILED, Status.SKIPPED: SKIPPED}
)


def _run_hits(run: JourneyRun) -> Iterator[Hit]:
    """Yield a hit per test of the Journey test file that did not pass; one if it did not load."""
    if not run.result.ran:
        yield UNLOADED.hit(run.test, "did not run: the file failed to load")
        return
    for outcome in run.result.outcomes:
        if outcome.status is not Status.PASSED:
            test = full_name((*outcome.groups, outcome.title))
            yield STATUS_RULES[outcome.status].hit(run.test, f"{test!r} {outcome.status}")


def judge(runs: Sequence[JourneyRun]) -> list[Hit]:
    """Return the hits on the Journey runs: each Journey test that did not pass, by its file."""
    return [hit for run in runs for hit in _run_hits(run)]


def _deleted_journey_tests(diff: Diff) -> list[str]:
    """Return the Journey test files deleted over the Diff's range, a moved one kept."""
    deleted = git.deleted_paths(diff.home, diff.base, diff.tip)
    if not deleted:
        return []
    match load_target_config(diff.home).stack:
        case Stack.TYPESCRIPT:
            return [path for path in deleted if profile.is_journey_test(path)]


def deletion_hits(diff: Diff) -> list[Hit]:
    """Return a hit per Journey test deleted over the Diff's range."""
    reason = "a Journey test was deleted; its journey keeps its test"
    return [DELETED.hit(path, reason) for path in _deleted_journey_tests(diff)]


def gate(*, run: Callable[[Path], Sequence[JourneyRun]] = run_journey_set) -> Gate:
    """Return the Gate that judges every Journey test's run at the Diff's home, and its range.

    `run` runs every Journey test at a home, each against its own instance;
    the integration program passes the runs it ran once for both Journey Gates.
    """
    return Gate(ROW, RULES, lambda diff: [*judge(run(diff.home)), *deletion_hits(diff)], ON_MAIN)


GATE = gate()
