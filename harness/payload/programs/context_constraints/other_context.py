"""Another Context model of the repo, as far as one context's constraints read it.

Three constraints look past one context (ADR-0027, ADR-0028): an aggregate's
identity field names nothing else across the repo, no external system bears
another Context model's name, and no other context consumes an event an
external system triggers. The Translation looks past it too: a consumed event
must be one the upstream context produces, with every field it consumes
(ADR-0043). So another context is read for its name, its aggregates' and its
actors' identity fields, its consumed events and the events it produces, and
nothing else. Actors are business roles, and an identity field they share,
in one context or several, is one person's (ADR-0042).
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from payload.programs.context_model import ContextModel


@dataclass(frozen=True)
class OtherContext:
    """Another Context model of the repo: its name, identity fields and consumed events."""

    name: str
    aggregate_identities: tuple[str, ...]
    actor_identities: tuple[str, ...]
    """Each identity field its actors name, once."""
    consumed: tuple[tuple[str, str | None], ...]
    """Each consumed event's name and source."""
    produced: tuple[tuple[str, tuple[str, ...]], ...] = ()
    """Each event its aggregates record or its clock triggers, with its fields."""


def aggregate_identities(model: ContextModel) -> tuple[str, ...]:
    """Return the identity field of every aggregate that names one."""
    return tuple(a.identity for a in model.aggregates if a.identity is not None)


def actor_identities(model: ContextModel) -> tuple[str, ...]:
    """Return each identity field an actor names, once: the actors sharing one are one person's."""
    return tuple(dict.fromkeys(a.identity for a in model.actors if a.identity is not None))


def identity_fields(model: ContextModel) -> tuple[str, ...]:
    """Return the identity field of every aggregate, then each one an actor names, once."""
    return (*aggregate_identities(model), *actor_identities(model))


def summary(model: ContextModel) -> OtherContext:
    """Return what the constraints of another context read of `model`."""
    consumed = tuple((e.name, e.source) for e in model.consumed_events)
    produced = tuple(
        (e.name, e.fields)
        for e in (*(e for a in model.aggregates for e in a.events), *model.time_triggered_events)
    )
    return OtherContext(
        model.name, aggregate_identities(model), actor_identities(model), consumed, produced
    )
