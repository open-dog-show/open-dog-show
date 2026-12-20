"""Names (ADR-0026, ADR-0027): each declared once, each cited one declared, each Slice an element's.

Commands, read models, policies and domain services share one namespace of
Slices, an outbound command included (ADR-0028); events share another. Rules
are unique within their Slice and Scenario titles within their Rule, since
names are the only identity. A command listed under two holders is not a
duplicate here but a second fulfiller, which the fulfilment check reports. An
aggregate's identity field names no other aggregate or actor across the repo's
Context models; actors may share one, here or in another context, as roles of
one person (ADR-0042).
"""

from collections import Counter
from typing import TYPE_CHECKING

from payload.programs.context_constraints.board import CONTEXT_PATH, first_by_name, slice_path
from payload.programs.context_constraints.other_context import (
    actor_identities,
    aggregate_identities,
    identity_fields,
)
from payload.programs.context_model import RuleCategory
from payload.programs.model_constraints.violation import Violation

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from payload.programs.context_constraints.board import Board
    from payload.programs.context_model import Slice

DUPLICATE = "name-duplicate"
UNRESOLVED = "name-unresolved"
WITHOUT_ELEMENT = "rule-without-element"
IDENTITY_SHARED = "identity-shared"


def names(board: Board) -> list[Violation]:
    """Return a violation per name declared twice, cited undeclared, or Slice with no element."""
    return [
        *_duplicates(board),
        *_unresolved(board),
        *_without_element(board),
        *_shared_identities(board),
    ]


def _twice(path: str, kind: str, names: Iterable[str]) -> Iterator[Violation]:
    for name, count in Counter(names).items():
        if count > 1:
            yield Violation(DUPLICATE, path, f"{kind} {name!r} is declared {count} times")


def _duplicates(board: Board) -> Iterator[Violation]:
    model = board.model
    elements = [
        *dict.fromkeys(board.commands),
        *(r.name for r in model.read_models),
        *(p.name for p in model.policies),
        *(s.name for s in model.domain_services),
    ]
    events = [
        *(e.name for a in model.aggregates for e in a.events),
        *(e.name for e in model.time_triggered_events),
        *(e.name for e in model.consumed_events),
        *(e.name for s in model.external_systems for e in s.triggers),
    ]
    yield from _twice(CONTEXT_PATH, "the Slice name", elements)
    yield from _twice(CONTEXT_PATH, "the event", events)
    yield from _twice(CONTEXT_PATH, "the aggregate", (a.name for a in model.aggregates))
    yield from _twice(CONTEXT_PATH, "the actor", (a.name for a in model.actors))
    yield from _twice(CONTEXT_PATH, "the external system", (s.name for s in model.external_systems))
    for aggregate in model.aggregates:
        where = f"the invariant of {aggregate.name!r}"
        yield from _twice(CONTEXT_PATH, where, (i.name for i in aggregate.invariants))
    for name, count in Counter(s.name for s in model.slices).items():
        if count > 1:
            yield Violation(DUPLICATE, CONTEXT_PATH, f"{count} Slice files name {name!r}")
    for slice_ in model.slices:
        yield from _slice_duplicates(slice_)


def _slice_duplicates(slice_: Slice) -> Iterator[Violation]:
    path = slice_path(slice_)
    yield from _twice(path, f"the Rule of {slice_.name!r}", (r.name for r in slice_.rules))
    for rule in slice_.rules:
        titles = (s.title for s in rule.scenarios)
        yield from _twice(path, f"the Scenario of {rule.name!r}", titles)


def _miss(path: str, cited: str, kind: str) -> Violation:
    return Violation(UNRESOLVED, path, f"{cited} names the {kind}, which is not declared")


def _unresolved(board: Board) -> Iterator[Violation]:
    yield from _unresolved_actors(board)
    yield from _unresolved_calls(board)
    yield from _unresolved_policy_names(board)
    for system in board.model.external_systems:
        for command in system.issues:
            if command not in board.commands:
                cited = f"external system {system.name!r} issues {command!r}; it"
                yield _miss(CONTEXT_PATH, cited, "command")
    yield from _unresolved_invariants(board)


def _unresolved_actors(board: Board) -> Iterator[Violation]:
    for command in board.commands.values():
        for actor in command.actors:
            if actor not in board.actors:
                yield _miss(CONTEXT_PATH, f"command {command.name!r}", f"actor {actor!r}")
    for read_model in board.model.read_models:
        for reader in read_model.readers:
            if reader not in board.actors:
                yield _miss(CONTEXT_PATH, f"read model {read_model.name!r}", f"actor {reader!r}")


def _unresolved_calls(board: Board) -> Iterator[Violation]:
    """Yield each service a command calls that is no domain service of its context (ADR-0063)."""
    services = {s.name for s in board.model.domain_services}
    for command in board.commands.values():
        for service in command.calls:
            if service not in services:
                cited = f"command {command.name!r}"
                yield _miss(CONTEXT_PATH, cited, f"domain service {service!r}")


def _unresolved_policy_names(board: Board) -> Iterator[Violation]:
    for policy in board.model.policies:
        cited = f"policy {policy.name!r}"
        for trigger in policy.triggers:
            if trigger not in board.events:
                yield _miss(CONTEXT_PATH, cited, f"trigger event {trigger!r}")
        if policy.issues is not None and policy.issues not in board.commands:
            yield _miss(CONTEXT_PATH, cited, f"command {policy.issues!r}")
        if policy.consults is not None and policy.consults not in board.read_models:
            yield _miss(CONTEXT_PATH, cited, f"read model {policy.consults!r}")


def _unresolved_invariants(board: Board) -> Iterator[Violation]:
    """Yield each invariant Rule whose invariant is not one of its command's aggregate.

    A Slice of no aggregate command is the Slice check's, or the category check's.
    """
    for slice_ in board.model.slices:
        owner = board.owners.get(slice_.name)
        if owner is None:
            continue
        stated = {i.name for i in owner.invariants}
        for rule in slice_.rules:
            invariant = rule.invariant
            if rule.category is RuleCategory.INVARIANT and invariant and invariant not in stated:
                cited = f"invariant Rule {rule.name!r}"
                where = f"invariant {invariant!r} of the command's aggregate"
                yield _miss(slice_path(slice_), cited, where)


def _without_element(board: Board) -> Iterator[Violation]:
    """Yield each Slice that names no aggregate command, read model, policy or domain service.

    A Slice named by an outbound command is the fulfilment check's.
    """
    for slice_ in board.model.slices:
        if board.kind(slice_) is None and slice_.name not in board.fulfillers:
            reason = (
                f"Slice {slice_.name!r} names no command of an aggregate, read model,"
                " policy or domain service, so its Rules sit under no element"
            )
            yield Violation(WITHOUT_ELEMENT, slice_path(slice_), reason)


def _shared_identities(board: Board) -> Iterator[Violation]:
    """Yield each identity field two aggregates, or one and an actor, name, here or elsewhere.

    Two actors naming one, in this context or another, are one person's roles.
    """
    own = identity_fields(board.model)
    for identity, count in Counter(own).items():
        if count > 1:
            reason = f"the identity field {identity!r} names {count} aggregates or actors"
            yield Violation(IDENTITY_SHARED, CONTEXT_PATH, reason)
    yield from _shared_elsewhere(board)


def _shared_elsewhere(board: Board) -> Iterator[Violation]:
    """Yield each identity field another context names, unless an actor names it in both."""
    others = board.others
    aggregates = first_by_name((i, o.name) for o in others for i in o.aggregate_identities)
    everything = first_by_name(
        (i, o.name) for o in others for i in (*o.aggregate_identities, *o.actor_identities)
    )
    clashes = (
        *((i, everything) for i in aggregate_identities(board.model)),
        *((i, aggregates) for i in actor_identities(board.model)),
    )
    for identity, elsewhere in clashes:
        if identity in elsewhere:
            reason = (
                f"the identity field {identity!r} is also an identity field"
                f" of the Context model {elsewhere[identity]!r}"
            )
            yield Violation(IDENTITY_SHARED, CONTEXT_PATH, reason)
