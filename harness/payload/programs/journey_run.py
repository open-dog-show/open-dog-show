"""One Journey test's run against its own instance (ADR-0022): what the two Journey Gates judge.

The integration workflow starts one instance of the target per Journey test,
sends the test's requests to it through a recording proxy, and stops it
(`instance.py`). A run holds the test file's results and what the instance
did: each line it logged, each response it answered, and its exit status when
it ended before it was stopped. HAR-GATE-JOURNEY judges the results and
HAR-GATE-CRASH, the crash script, the instance, over the same runs, so a crash
belongs to the journey whose run it happened in.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from payload.programs.suite_report import FileResult


@dataclass(frozen=True)
class Answered:
    """One response the instance answered: the request's method and path as sent, its status."""

    method: str
    path: str
    status: int

    def __str__(self) -> str:
        """Return the response as `POST /bookings 500`."""
        return f"{self.method} {self.path} {self.status}"


@dataclass(frozen=True)
class InstanceRun:
    """What one instance did while a Journey test ran against it.

    `exited` is the exit status of an instance that ended before it was
    stopped; None for one that ran until the test was done.
    """

    log: tuple[str, ...]
    answered: tuple[Answered, ...]
    exited: int | None = None


@dataclass(frozen=True)
class JourneyRun:
    """One Journey test file run against its own instance: its results, and the instance's run."""

    test: str
    result: FileResult
    instance: InstanceRun
