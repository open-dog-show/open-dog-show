"""Actors (ADR-0026, ADR-0042): who issues a When or reads a read model, and what the Actor carries.

The actor of a When is a declared actor; outside a validation Scenario it is
one of the command's actors, and a command with no actors has a When with
none. A read-model Scenario's reader is one of its readers. A field marked as
bound from the Actor names what every allowed actor carries, its identity or
an acts-for name they share, and the actor of a When or the reader of a
Scenario gives data for its identity and every acts-for name.
"""

from typing import TYPE_CHECKING

from payload.programs.context_constraints.board import (
    CONTEXT_PATH,
    slice_path,
)
from payload.programs.context_model import FromTheActor, RuleCategory
from payload.programs.model_constraints.violation import Violation

if TYPE_CHECKING:
    from collections.abc import Iterator

    from payload.programs.context_constraints.board import Board
    from payload.programs.context_model import Actor, Command, Issuer, Rule, Scenario, Slice

MISMATCH = "actor-mismatch"
NOT_CARRIED = "actor-binding-not-carried"
DATA_INCOMPLETE = "actor-data-incomplete"


def actors(board: Board) -> list[Violation]:
    """Return a violation per When or reader amiss, per binding not carried, per data short."""
    return [
        *(v for command in board.commands.values() for v in _not_carried(board, command)),
        *(v for slice_ in board.model.slices for v in _slice(board, slice_)),
    ]


def _carries(actor: Actor) -> frozenset[str]:
    return frozenset({*((actor.identity,) if actor.identity else ()), *actor.acts_for})


def _not_carried(board: Board, command: Command) -> Iterator[Violation]:
    """Yield each binding some allowed actor does not carry, or with no actor at all.

    An actor nothing declares is the name check's, not this one's.
    """
    for field, mark in command.marks.items():
        if not isinstance(mark, FromTheActor):
            continue
        binds = f"command {command.name!r} binds {field!r} from the Actor's {mark.binds!r}"
        lacking = [
            name
            for name in command.actors
            if name in board.actors and mark.binds not in _carries(board.actors[name])
        ]
        if not command.actors:
            yield Violation(NOT_CARRIED, CONTEXT_PATH, f"{binds}, but the command has no actor")
        elif lacking:
            names = ", ".join(repr(a) for a in lacking)
            yield Violation(NOT_CARRIED, CONTEXT_PATH, f"{binds}, which {names} does not carry")


def _slice(board: Board, slice_: Slice) -> Iterator[Violation]:
    path = slice_path(slice_)
    for rule, scenario in slice_.ruled_scenarios:
        title = f"Scenario {scenario.title!r}"
        for misfit in (*_when_actor(board, rule, scenario), *_reader(board, slice_, scenario)):
            yield Violation(MISMATCH, path, f"{title} {misfit}")
        for missing in _incomplete(board, scenario):
            yield Violation(DATA_INCOMPLETE, path, f"{title} {missing}")


def _incomplete(board: Board, scenario: Scenario) -> Iterator[str]:
    """Yield each identity or acts-for value the When's actor or the reader gives no data for."""
    when = scenario.command_when
    issuers = (when.actor if when else None, scenario.reader)
    for issuer in (i for i in issuers if i is not None and i.name in board.actors):
        for missing in sorted(_carries(board.actors[issuer.name]) - issuer.data.keys()):
            yield f"gives {issuer.name!r} no {missing!r}"


def _when_actor(board: Board, rule: Rule, scenario: Scenario) -> Iterator[str]:
    when = scenario.command_when
    if when is None or when.command not in board.commands:
        return
    allowed = board.commands[when.command].actors
    actor = when.actor
    if actor is None:
        if allowed:
            yield f"issues {when.command!r} with no actor, but the command has actors"
    elif not allowed:
        yield f"names {actor.name!r}, but {when.command!r} has no actor"
    elif actor.name not in board.actors:
        yield f"names {actor.name!r}, which is not a declared actor"
    elif actor.name not in allowed and rule.category is not RuleCategory.VALIDATION:
        yield f"names {actor.name!r}, not an actor of {when.command!r}, outside a validation"


def _reader(board: Board, slice_: Slice, scenario: Scenario) -> Iterator[str]:
    reader: Issuer | None = scenario.reader
    if reader is None:
        return
    read_model = board.read_models.get(slice_.name)
    if read_model is None:
        yield "has a reader, which only a read model's Scenario has"
    elif reader.name not in read_model.readers:
        yield f"is read by {reader.name!r}, not a reader of {read_model.name!r}"
