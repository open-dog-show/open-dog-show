"""An aggregate's lifecycle (ADR-0053): its own names, every state reached, every command allowed.

Every command and event a lifecycle names belongs to its aggregate, and every
state it cites is one of its states. Every command of the aggregate has an
allowed-in entry naming some state: a command with none is an error, never
read as allowed everywhere. Reachability is walked through the Scenarios, which
the Code model cannot do: from the initial state, through each command allowed
in a reached state, to the state each event that command's Scenarios record
moves to. A state no walk reaches is unreachable.

The guard's judging is read here too, by the storm's Rules check and by the
Translation's lifecycle copy alike: a command Scenario finds its target in the
state its Given events of that instance reach through the moves, and the
guard's reasons are those a Scenario refuses with where that state does not
allow the command.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.context_constraints.board import CONTEXT_PATH
from payload.programs.context_model import CommandWhen, GivenEvent, Rejected, gate_refusal
from payload.programs.model_constraints.violation import Violation

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from payload.programs.context_constraints.board import Board
    from payload.programs.context_model import Aggregate, Given, Lifecycle, Scenario, Slice

FOREIGN = "lifecycle-name-foreign"
UNREACHABLE = "lifecycle-state-unreachable"
ALLOWED_NOWHERE = "lifecycle-command-allowed-nowhere"


@dataclass(frozen=True)
class Judged:
    """A command Scenario judged against its aggregate's lifecycle: the state before, if allowed."""

    slice: Slice
    scenario: Scenario
    command: str
    state: str
    allowed: bool


def lifecycles(board: Board) -> list[Violation]:
    """Return a violation per foreign name, unreached state and command allowed nowhere."""
    return [
        v
        for aggregate in board.model.aggregates
        if aggregate.lifecycle is not None
        for v in (
            *_foreign(aggregate, aggregate.lifecycle),
            *_allowed_nowhere(aggregate, aggregate.lifecycle),
            *_unreachable(board, aggregate, aggregate.lifecycle),
        )
    ]


def _foreign(aggregate: Aggregate, lifecycle: Lifecycle) -> Iterator[Violation]:
    states = [
        *((lifecycle.initial,) if lifecycle.initial else ()),
        *(s for allowed in lifecycle.allowed_in.values() for s in allowed),
        *lifecycle.moves_to.values(),
    ]
    for kind, cited, own in (
        ("command", lifecycle.allowed_in, [c.name for c in aggregate.commands]),
        ("event", lifecycle.moves_to, [e.name for e in aggregate.events]),
        ("state", states, lifecycle.states),
    ):
        for name in dict.fromkeys(n for n in cited if n not in own):
            reason = f"the lifecycle of {aggregate.name!r} names the {kind} {name!r}, not its own"
            yield Violation(FOREIGN, CONTEXT_PATH, reason)


def _allowed_nowhere(aggregate: Aggregate, lifecycle: Lifecycle) -> Iterator[Violation]:
    for command in aggregate.commands:
        if command.name not in lifecycle.allowed_in:
            reason = f"command {command.name!r} of {aggregate.name!r} has no allowed-in entry"
            yield Violation(ALLOWED_NOWHERE, CONTEXT_PATH, reason)
        elif not lifecycle.allowed_in[command.name]:
            reason = f"command {command.name!r} of {aggregate.name!r} is allowed in no state"
            yield Violation(ALLOWED_NOWHERE, CONTEXT_PATH, reason)


def reached(board: Board, aggregate: Aggregate, lifecycle: Lifecycle) -> frozenset[str]:
    """Return the states the walk reaches from the initial one through the Scenarios."""
    if lifecycle.initial is None:
        return frozenset()
    moves = _moves(board, aggregate, lifecycle)
    found = {lifecycle.initial}
    frontier = [lifecycle.initial]
    while frontier:
        for moved in moves.get(frontier.pop(), ()):
            if moved not in found:
                found.add(moved)
                frontier.append(moved)
    return frozenset(found)


def _moves(board: Board, aggregate: Aggregate, lifecycle: Lifecycle) -> dict[str, list[str]]:
    """Return, per state, the states the events its allowed commands' Scenarios record move to."""
    own = {c.name for c in aggregate.commands}
    moves: dict[str, list[str]] = {}
    for command, states in lifecycle.allowed_in.items():
        if command not in own:
            continue
        recorded = sorted(board.recorded_by(command))
        targets = [lifecycle.moves_to[e] for e in recorded if e in lifecycle.moves_to]
        for state in states:
            moves.setdefault(state, []).extend(targets)
    return moves


def _unreachable(board: Board, aggregate: Aggregate, lifecycle: Lifecycle) -> Iterator[Violation]:
    found = reached(board, aggregate, lifecycle)
    for state in lifecycle.states:
        if state not in found:
            reason = (
                f"state {state!r} of {aggregate.name!r} is reached by no walk from the initial"
                " state through the commands allowed and the events their Scenarios record"
            )
            yield Violation(UNREACHABLE, CONTEXT_PATH, reason)


def state_before(aggregate: Aggregate, when: CommandWhen, given: tuple[Given, ...]) -> str | None:
    """Return the state the When's target is in, or None when the When creates it."""
    stated = aggregate.lifecycle
    identity = aggregate.identity or ""
    target = when.data.get(identity)
    own = {e.name for e in aggregate.events}
    history = [
        g.event
        for g in given
        if isinstance(g, GivenEvent) and g.event in own and g.data.get(identity) == target
    ]
    if stated is None or target is None or not history:
        return None
    state = stated.initial or stated.states[0]
    for event in history:
        state = stated.moves_to.get(event, state)
    return state


def judge(aggregate: Aggregate, slices: Iterable[Slice]) -> tuple[Judged, ...]:
    """Return each Scenario of the aggregate's commands with a state before it, judged.

    A Scenario whose When creates the instance has no state before it and is not judged.
    """
    stated = aggregate.lifecycle
    if stated is None:
        return ()
    commands = {c.name for c in aggregate.commands}
    found = []
    for slice_ in slices:
        for _rule, scenario in slice_.ruled_scenarios:
            when = scenario.when
            if not isinstance(when, CommandWhen) or when.command not in commands:
                continue
            state = state_before(aggregate, when, scenario.given)
            if state is not None:
                allowed = state in stated.allowed_in.get(when.command, ())
                found.append(Judged(slice_, scenario, when.command, state, allowed))
    return tuple(found)


def guard_reasons(judged: Iterable[Judged]) -> frozenset[str]:
    """Return the reasons the Scenarios refuse with in a state that does not allow the command.

    The Input gate's two refusals are the gate's, never the guard's.
    """
    return frozenset(
        then.reason
        for j in judged
        if not j.allowed
        and isinstance(then := j.scenario.then, Rejected)
        and not gate_refusal(then)
    )
