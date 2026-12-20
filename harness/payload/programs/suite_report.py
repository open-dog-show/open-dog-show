"""What a stack's test runner reports for one run: each test's title and status, and coverage.

The Stack profile reads its runner's own report into these values once, so a
Gate that judges test results, or the branches a run left unrun, names no
stack.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from payload.programs.gates.hunk import Span


class Status(StrEnum):
    """How one test ended: passed, failed, or skipped, which counts every test that did not run."""

    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class Outcome:
    """One test's outcome: its title, how it ended, and the titles of the groups it sits in.

    The groups run outermost first; a test in no group has none.
    """

    title: str
    status: Status
    groups: tuple[str, ...] = ()


@dataclass(frozen=True)
class FileResult:
    """One test file: its path from the project's root, whether it ran, and its tests' outcomes.

    A file that failed to load did not run, and holds no outcomes.
    """

    path: str
    ran: bool
    outcomes: tuple[Outcome, ...]


@dataclass(frozen=True)
class UncoveredBranch:
    """One arm of a branch in a source file that no test of the run executed.

    `kind` is the branch's kind as the coverage report names it, `if`,
    `cond-expr`, `binary-expr` or another; `arm` its arm, from 0; `span` the
    arm's lines, or the whole branch's for an arm with no source of its own,
    an `if`'s implicit else.
    """

    path: str
    kind: str
    arm: int
    span: Span


@dataclass(frozen=True)
class LineCoverage:
    """One source file's lines in a coverage run: those a statement spans, and those that ran.

    A line no statement spans, a blank line, a comment or a type, is not executable.
    """

    executable: frozenset[int]
    ran: frozenset[int]
