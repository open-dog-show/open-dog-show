"""Fulfilment and the colour grammar (ADR-0028, ADR-0041): who fulfils, issues and causes what.

ADR-0028's six constraints: every command has one fulfiller, an aggregate or
an external system; a command an external system fulfils has no Slice file and
is issued by a policy, and every policy issuing it triggers on an event of an
aggregate of this context; a command an external system issues is an aggregate
command with no actor; no external system bears the name of a Context model of
the repo; every Given event resolves; and an event an external system triggers
is consumed by no other context. The colour grammar (ADR-0041's close
condition 2) adds the rest of Khononov's rule: every aggregate command has a
source, an actor, a policy or an external system, and every aggregate event
has a cause, a command whose Scenarios record it. A policy's trigger and
command are the name check's.
"""

from collections import Counter
from typing import TYPE_CHECKING

from payload.programs.context_constraints.board import (
    CONTEXT_PATH,
    EventKind,
    slice_path,
)
from payload.programs.context_model import GivenEvent
from payload.programs.model_constraints.violation import Violation

if TYPE_CHECKING:
    from collections.abc import Iterator

    from payload.programs.context_constraints.board import Board

FULFILLED_TWICE = "command-fulfilled-twice"
OUTBOUND = "outbound-command-misplaced"
ISSUED = "issued-command-misplaced"
NAMED_AS_CONTEXT = "external-named-as-context"
GIVEN_UNRESOLVED = "given-event-unresolved"
CONSUMED_ELSEWHERE = "external-event-consumed-elsewhere"
NO_CAUSE = "event-without-cause"
NO_SOURCE = "command-without-source"


def fulfilment(board: Board) -> list[Violation]:
    """Return a violation per command or event whose fulfiller, issuer or cause is amiss."""
    return [
        *_fulfilled_twice(board),
        *_outbound(board),
        *_issued(board),
        *_external_names(board),
        *_given_events(board),
        *_consumed_elsewhere(board),
        *_without_source(board),
        *_without_cause(board),
    ]


def _fulfilled_twice(board: Board) -> Iterator[Violation]:
    model = board.model
    holders = Counter(
        (
            *(c.name for a in model.aggregates for c in a.commands),
            *(c.name for s in model.external_systems for c in s.fulfils),
        )
    )
    for command, count in holders.items():
        if count > 1:
            reason = (
                f"command {command!r} is listed {count} times under aggregates and external"
                " systems; one fulfils it"
            )
            yield Violation(FULFILLED_TWICE, CONTEXT_PATH, reason)


def _outbound(board: Board) -> Iterator[Violation]:
    for command, system in board.fulfillers.items():
        if command in board.owners:
            continue
        where = f"command {command!r}, which {system.name!r} fulfils,"
        for slice_ in board.slices_of(command):
            yield Violation(OUTBOUND, slice_path(slice_), f"{where} has a Slice file")
        issuers = [p for p in board.model.policies if p.issues == command]
        if not issuers:
            yield Violation(OUTBOUND, CONTEXT_PATH, f"{where} is issued by no policy")
        for policy in issuers:
            foreign = [t for t in policy.triggers if t not in board.event_owners]
            if foreign:
                triggers = ", ".join(map(repr, foreign))
                reason = (
                    f"{where} is issued by policy {policy.name!r} on {triggers},"
                    " which no aggregate of this context records"
                )
                yield Violation(OUTBOUND, CONTEXT_PATH, reason)


def _issued(board: Board) -> Iterator[Violation]:
    for system in board.model.external_systems:
        for name in system.issues:
            command = board.commands.get(name)
            where = f"command {name!r}, which {system.name!r} issues,"
            if name in board.fulfillers and name not in board.owners:
                reason = f"{where} is not listed under an aggregate"
                yield Violation(ISSUED, CONTEXT_PATH, reason)
            elif command is not None and command.actors:
                yield Violation(ISSUED, CONTEXT_PATH, f"{where} has an actor")


def _external_names(board: Board) -> Iterator[Violation]:
    contexts = {board.model.name, *(other.name for other in board.others)}
    for system in board.model.external_systems:
        if system.name in contexts:
            reason = (
                f"external system {system.name!r} bears the name of a Context model of the repo;"
                " another context is reached by a consumed event, never as a fulfiller"
            )
            yield Violation(NAMED_AS_CONTEXT, CONTEXT_PATH, reason)


def _given_events(board: Board) -> Iterator[Violation]:
    for slice_ in board.model.slices:
        for _rule, scenario in slice_.ruled_scenarios:
            unresolved = (
                g.event
                for g in scenario.given
                if isinstance(g, GivenEvent) and g.event not in board.events
            )
            for event in unresolved:
                reason = (
                    f"Scenario {scenario.title!r} gives {event!r}, which is no event"
                    " of an aggregate, time, another context or an external system"
                )
                yield Violation(GIVEN_UNRESOLVED, slice_path(slice_), reason)


def _consumed_elsewhere(board: Board) -> Iterator[Violation]:
    name = board.model.name
    for event, known in board.events.items():
        if known.kind is not EventKind.EXTERNAL:
            continue
        for other in board.others:
            if (event, name) in other.consumed:
                reason = (
                    f"event {event!r}, which an external system triggers, is consumed by"
                    f" {other.name!r}; an aggregate of {name!r} records what the outside answered"
                )
                yield Violation(CONSUMED_ELSEWHERE, CONTEXT_PATH, reason)


def _without_source(board: Board) -> Iterator[Violation]:
    issued = {p.issues for p in board.model.policies} | {
        c for s in board.model.external_systems for c in s.issues
    }
    for aggregate in board.model.aggregates:
        for command in aggregate.commands:
            if not command.actors and command.name not in issued:
                reason = (
                    f"command {command.name!r} of {aggregate.name!r} has no source:"
                    " no actor, no policy and no external system issues it"
                )
                yield Violation(NO_SOURCE, CONTEXT_PATH, reason)


def _without_cause(board: Board) -> Iterator[Violation]:
    for aggregate in board.model.aggregates:
        recorded = {e for c in aggregate.commands for e in board.recorded_by(c.name)}
        for event in aggregate.events:
            if event.name not in recorded:
                reason = (
                    f"event {event.name!r} of {aggregate.name!r} has no cause:"
                    " no Scenario of its aggregate's commands records it"
                )
                yield Violation(NO_CAUSE, CONTEXT_PATH, reason)
