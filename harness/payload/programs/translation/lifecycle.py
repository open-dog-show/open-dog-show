"""The lifecycle copy and its Scenario check (HAR-TR-LIFECYCLE, ADR-0053).

The Design storm states an aggregate's lifecycle, so the Draft copies it into
the Code model with no Hole: its states, initial state, allowed-in per command
and moves-to per event, held in the state field `status`. What the copy adds
is the allowed-in guard's one rejection, which a Scenario names when it shows a
command refused in a state the lifecycle does not allow. The fields that exist
only in one state are the data-boundary Hole's (HAR-TR-H03).

The check replays each command Scenario's Given events of the instance the When
targets through the moves, starting from the initial state, and returns the
Slice to its Storm when a Scenario contradicts the lifecycle: it expects the
command to succeed in a state where it is not allowed, or expects the guard's
refusal in one where it is, or two Scenarios name the guard's refusal apart.
The rejection is the domain's word, since it reaches the wire: a guard that
refuses some command in some state, with no Scenario showing a refusal, also
returns that command's Slice, and only a guard that never refuses is given a
default name.
A Scenario whose When creates the instance has no state before it to judge.
"""

from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.code_model import Lifecycle
from payload.programs.context_constraints.lifecycles import Judged, guard_reasons, judge
from payload.programs.context_model import Recorded, Rejected
from payload.programs.translation.refusals import SliceReturnedError

if TYPE_CHECKING:
    from collections.abc import Mapping

    from payload.programs.context_model import Aggregate, Slice

STATUS_FIELD = "status"


def copy_lifecycle(
    aggregate: Aggregate, slices: tuple[Slice, ...], only_in: Mapping[str, tuple[str, ...]]
) -> Lifecycle | None:
    """Return the aggregate's lifecycle copied, with its guard's rejection; None when it has none.

    Raises:
        SliceReturnedError: a Scenario contradicts the stated lifecycle.
    """
    stated = aggregate.lifecycle
    if stated is None:
        return None
    judged = judge(aggregate, slices)
    return Lifecycle(
        field=STATUS_FIELD,
        states=stated.states,
        initial=stated.initial or stated.states[0],
        rejection=_rejection(aggregate, judged),
        allowed_in=MappingProxyType(dict(stated.allowed_in)),
        moves_to=MappingProxyType(dict(stated.moves_to)),
        only_in=MappingProxyType(dict(only_in)),
    )


def _rejection(aggregate: Aggregate, judged: tuple[Judged, ...]) -> str:
    """Return the guard's rejection the Scenarios name, after refusing any that contradict."""
    refused = [j for j in judged if not j.allowed and isinstance(j.scenario.then, Rejected)]
    reasons = set(guard_reasons(judged))
    for j in judged:
        where = f"while {aggregate.name!r} is {j.state}"
        if not j.allowed and isinstance(j.scenario.then, Recorded):
            _return_slice(
                j, f"expects {j.command!r} to succeed {where}, which the lifecycle does not allow"
            )
        if j.allowed and isinstance(j.scenario.then, Rejected) and _reason(j) in reasons:
            _return_slice(
                j, f"expects the lifecycle's refusal of {j.command!r} {where}, which it allows"
            )
    if len(reasons) > 1:
        question = (
            f"the lifecycle of {aggregate.name!r} refuses with one rejection, not {sorted(reasons)}"
        )
        raise SliceReturnedError(refused[0].slice.name, question)
    return reasons.pop() if reasons else _unshown(aggregate)


def _unshown(aggregate: Aggregate) -> str:
    """Return the default rejection of a guard that never refuses; return a Slice that refuses.

    The rejection reaches the wire, so it is the domain's to name: where a
    command is not allowed in some state and no Scenario shows the refusal,
    that command's Slice returns to its Storm for the missing Scenario.
    """
    stated = aggregate.lifecycle
    states = () if stated is None else stated.states
    # A command that creates the instance meets no guard: there is no state before it.
    targeting = (c for c in aggregate.commands if aggregate.identity in c.fields)
    for command in targeting:
        allowed = () if stated is None else stated.allowed_in.get(command.name, ())
        refused = [state for state in states if state not in allowed]
        if refused:
            question = (
                f"{command.name!r} is not allowed while {aggregate.name!r} is {refused[0]},"
                " but no Scenario shows the lifecycle's refusal, so nothing names its rejection"
            )
            raise SliceReturnedError(command.name, question)
    return f"{aggregate.name} not in an allowed state"


def _reason(judged: Judged) -> str:
    then = judged.scenario.then
    return then.reason if isinstance(then, Rejected) else ""


def _return_slice(judged: Judged, expectation: str) -> None:
    question = f"Scenario {judged.scenario.title!r} {expectation}"
    raise SliceReturnedError(judged.slice.name, question)
