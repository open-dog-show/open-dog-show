"""A repository's Contract test cases, named once for every stack (ADR-0021, ADR-0024, ADR-0046).

A repository's fake simulates its adapter, so the generator emits one Contract
test per repository and runs it against the fake and the real adapter alike.
Its cases are fixed here, stack-neutral: the Emitter titles each test by its
case and groups them under the aggregate's Contract title, and
HAR-GATE-CONTRACT reads a test's case back from its title and its aggregate
from its group, so the two cannot drift apart.

Every half runs the cases its adapter shares with the fake: round-trip, not
found, stale version, the outbox append, and one conditional save per event
each Decision model of the aggregate's commands reads, so a hit names the
event an adapter's read or condition misses. A save that lost a race is the
conflict, never a failure (ADR-0064). A real adapter's half also runs the
failed save, twice over one staged failure: the state the failed save left,
and the outbox row it left, so a hit says which of the two survived. Only a
store that can be made to fail runs them: a fake never fails a save other
than by conflict, so its half has nothing to assert there.

An event store's append-only case (ADR-0046, DDD-EVT-03) is not among them
yet: the Code model's schema declares no event-sourced aggregate, so no
repository is an event store. The outbox append already asserts every earlier
event unchanged; the event store's case joins with the ticket that first
emits an event-sourced aggregate (#254).
"""

from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

    from payload.programs.code_model import CodeAggregate, CodeCommand, DecisionEvent

SEPARATOR = ": "


class ContractCase(StrEnum):
    """One case of a repository's Contract test."""

    ROUND_TRIP = "round-trip"
    NOT_FOUND = "not found"
    STALE_VERSION = "stale version"
    OUTBOX_APPEND = "outbox append"
    CONDITIONAL_SAVE = "conditional save"
    FAILED_SAVE_STATE = "failed save: state"
    FAILED_SAVE_OUTBOX = "failed save: outbox"


CASE_NAMES = frozenset(case.value for case in ContractCase)
# The cases every half runs once, in order, before a conditional save per Decision model.
EVERY_HALF = (
    ContractCase.ROUND_TRIP,
    ContractCase.NOT_FOUND,
    ContractCase.STALE_VERSION,
    ContractCase.OUTBOX_APPEND,
)
# The cases a real adapter's half runs besides, over one staged failed save.
REAL_HALF = (ContractCase.FAILED_SAVE_STATE, ContractCase.FAILED_SAVE_OUTBOX)


def contract_title(aggregate: str) -> str:
    """Return the title a repository's Contract test groups its cases under."""
    return f"{aggregate} repository contract"


def case_title(case: ContractCase) -> str:
    """Return the test title of a case run once per half."""
    return case.value


def conditional_title(decision_model: str, event: str) -> str:
    """Return a conditional save's test title: the Decision model it is on, and the event read."""
    return f"{ContractCase.CONDITIONAL_SAVE.value}{SEPARATOR}{decision_model}, {event}"


def case_of(title: str) -> ContractCase | None:
    """Return the case a test title names, or None for a title no case gives."""
    if title in CASE_NAMES:
        return ContractCase(title)
    head = title.split(SEPARATOR, 1)[0]
    return ContractCase.CONDITIONAL_SAVE if head == ContractCase.CONDITIONAL_SAVE else None


def decision_events(root: CodeAggregate) -> Iterator[tuple[CodeCommand, DecisionEvent]]:
    """Yield each command of `root` with a Decision model, with each event it reads, in order."""
    for command in root.commands:
        if command.decision_model is not None:
            for read in command.decision_model.events:
                yield command, read


def every_half_titles(root: CodeAggregate) -> tuple[str, ...]:
    """Return the titles of the cases every half of `root`'s Contract test runs, in order."""
    conditional = (conditional_title(c.name, read.event) for c, read in decision_events(root))
    return (*(case_title(case) for case in EVERY_HALF), *conditional)


def real_half_titles(root: CodeAggregate) -> tuple[str, ...]:
    """Return the titles of the cases a real adapter's half of `root`'s Contract runs, in order."""
    return (*every_half_titles(root), *(case_title(case) for case in REAL_HALF))
