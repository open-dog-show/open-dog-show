"""What a stack's mutation tool is asked and what it reports, for the Mutation signal (ADR-0023).

The Stack profile runs its pinned mutation tool over the scope it is given
and reads the tool's report into these values once, so the signal that plants
and judges the mutants names no stack and no tool.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from payload.programs.gates.hunk import Span


@dataclass(frozen=True)
class MutationScope:
    """What one run mutates and what may kill it: lines of files from the home, operator names.

    `lines` names each run of lines mutants go into, by its file; a mutant
    goes in only when it lies wholly inside one. `tests` are the only test
    files run against them; `excluded` the operators the run leaves out, by
    the tool's names.
    """

    lines: tuple[tuple[str, Span], ...]
    tests: tuple[str, ...]
    excluded: tuple[str, ...] = ()


class MutantStatus(StrEnum):
    """How one mutant's run ended.

    Timed out is a kill, as the tool counts it: the mutant changed what the
    tests saw, so they never finished. It is kept apart so a report can show
    how many kills a slow run may have made. Invalid is a mutant the tool
    could not compile or load, which no test judged; not run is one the tool
    skipped.
    """

    KILLED = "killed"
    TIMED_OUT = "timed out"
    SURVIVED = "survived"
    INVALID = "invalid"
    NOT_RUN = "not run"


@dataclass(frozen=True)
class Mutant:
    """One mutant: its file from the home, its lines and start column, what it changed, its end.

    `column` counts from 1; `original` is the source text the operator
    replaced, `replacement` what it put there.
    """

    path: str
    span: Span
    column: int
    operator: str
    original: str
    replacement: str
    status: MutantStatus
