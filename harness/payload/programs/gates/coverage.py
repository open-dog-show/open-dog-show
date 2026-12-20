"""The Coverage gate, HAR-GATE-COVER (ADR-0021, ADR-0033): the Scenario ring runs every Fill branch.

A Scenario proves its own example; what stays unproven is the body a Fill
writes beyond the examples, so every arm of every branch inside a Fill file
must be executed by some Scenario test of the context. The Scenario tests run
alone, all of them together, since a shared value type's or domain service's
branch may be reached only by another Slice's Scenario; an Inner test never
covers a branch for the Gate, and generated code is never measured. A hit is
an arm no Scenario test runs, and it leaves only through a change: a missing
Scenario, a Stop that returns the Slice to its Storm, or speculative code,
deleted.

It reads the work tree; each hit names the Fill file and carries the arm's
lines as its hunk, or the whole branch's for an `if`'s implicit else.
"""

from typing import TYPE_CHECKING

from payload.programs.gates.fill_files import fill_files
from payload.programs.gates.gate import GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.gates.hunk import read_hunk
from payload.programs.gates.scenario_ring import scenario_tests, uncovered_branches

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.suite_report import UncoveredBranch

ROW = "HAR-GATE-COVER"
UNCOVERED = Rule(ROW, "branch-uncovered", ROW)
RULES = (UNCOVERED,)


def judge(uncovered: Sequence[UncoveredBranch], fills: Mapping[str, str]) -> list[Hit]:
    """Return a hit per branch arm of a Fill file no Scenario test ran.

    `fills` holds each Fill file's text by its path, from which a hit reads its hunk.
    """
    return [
        UNCOVERED.hit(
            branch.path,
            f"arm {branch.arm + 1} of the {branch.kind} at lines "
            f"{branch.span.first}-{branch.span.last} runs under no Scenario test: "
            "a Scenario is missing, a Stop, or the branch is speculative, to delete",
            read_hunk(fills[branch.path], branch.span),
        )
        for branch in uncovered
        if branch.path in fills
    ]


def gate(
    *,
    cover: Callable[
        [Path, Sequence[str], Sequence[str]], Sequence[UncoveredBranch]
    ] = uncovered_branches,
) -> Gate:
    """Return the Gate that runs the Scenario tests alone and judges every Fill file's branches.

    `cover` runs the given test files at a home and returns each branch arm
    of the given source files they left unrun. The tests are the generated
    Scenario test files the work tree holds; a context with no Fill file has
    nothing to measure, and nothing is run.
    """

    def judged(diff: Diff) -> list[Hit]:
        fills = {fill.path: fill.text for fill in fill_files(diff.home)}
        if not fills:
            return []
        tests = [path for path in scenario_tests(diff.home) if (diff.home / path).is_file()]
        return judge(cover(diff.home, tests, sorted(fills)), fills)

    return Gate(ROW, RULES, judged, GATE_JOB)


GATE = gate()
