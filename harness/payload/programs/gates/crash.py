"""The crash script, HAR-GATE-CRASH (ADR-0022, ADR-0073): no instance fault in any Journey run.

Barr's implicit oracle: a fault blatant whatever the input needs no expected
result. The integration workflow on main starts one instance per Journey test
and runs the test against it through a recording proxy (`instance.py`); the
script reads what each instance did, whether or not the journey's own Then
passed. Each is a hit of its own tool rule, on the Journey test whose run it
happened in:
- a line the instance logged with the crash marker, an exception escaping a
  Filled region or a generated guard, or a generated assertion failing;
- a response of a server error, 5xx, but the declared not-implemented
  outcome an unfilled Slice's command returns (ADR-0033);
- the instance ending before it was stopped, as an unhandled rejection or an
  uncaught exception ends a Node process.

A crash has no lines of its own, so a hit's hunk is its site: where the
crash marker says it crashed, the response, or the exit status.
"""

from typing import TYPE_CHECKING

from payload.programs.gates.gate import ON_MAIN, Gate
from payload.programs.gates.hit import Rule
from payload.programs.generator.crash_marker import parse_crash
from payload.programs.generator.openapi import NOT_IMPLEMENTED
from payload.programs.instance import run_journey_set

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence
    from pathlib import Path

    from payload.programs.gates.hit import Hit
    from payload.programs.journey_run import JourneyRun

ROW = "HAR-GATE-CRASH"
MARKED = Rule(ROW, "crash-marked", ROW)
SERVER_ERROR = Rule(ROW, "server-error", ROW)
EXITED = Rule(ROW, "instance-exited", ROW)
RULES = (MARKED, SERVER_ERROR, EXITED)
SERVER_ERRORS = range(500, 600)


def _run_hits(run: JourneyRun) -> Iterator[Hit]:
    """Yield a hit per crash line, per server error and for an early exit of the run's instance."""
    for line in run.instance.log:
        crash = parse_crash(line.strip())
        if crash is not None:
            reason = f"the instance crashed in {crash.where}: {crash.error}"
            yield MARKED.hit(run.test, reason, crash.where)
    for answered in run.instance.answered:
        if answered.status in SERVER_ERRORS and answered.status != NOT_IMPLEMENTED:
            yield SERVER_ERROR.hit(run.test, f"the instance answered {answered}", str(answered))
    exited = run.instance.exited
    if exited is not None:
        reason = f"the instance ended with status {exited} before the journey was done"
        yield EXITED.hit(run.test, reason, f"exit {exited}")


def judge(runs: Sequence[JourneyRun]) -> list[Hit]:
    """Return the hits on the Journey runs, each on the Journey test whose run it happened in."""
    return [hit for run in runs for hit in _run_hits(run)]


def gate(*, run: Callable[[Path], Sequence[JourneyRun]] = run_journey_set) -> Gate:
    """Return the crash script as a Gate over the Journey runs at the Diff's home.

    `run` runs every Journey test at a home, each against its own instance;
    the integration program passes the runs HAR-GATE-JOURNEY judged, so the
    set runs once.
    """
    return Gate(ROW, RULES, lambda diff: judge(run(diff.home)), ON_MAIN)


GATE = gate()
