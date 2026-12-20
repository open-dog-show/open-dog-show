"""What the Translation reads from beyond its context (ADR-0027 rows 4 and 15, ADR-0043).

The upstream refusal (HAR-TR-UPSTREAM) and the consumed-event match: a
consumed event names the context it comes from, and the Translation refuses
while that context is no Context model of the repo, produces no such event, or
produces it without a field the consumer reads. Features carry no blocking
edges, so this refusal is what keeps a downstream Translation behind its
upstream storm. A consumed domain service has no place in either model yet, so
it waits for the model that first names one.

Two Holes beyond the context: a consumed event's translation into the local
event, a field mapping (HAR-TR-HCE), and each field of an event an external
system triggers that no Context model identifies, an opaque value or a foreign
identity (HAR-TR-H04). The Code model holds neither construct yet, so a
Translation that has filled them refuses to write one.
"""

from typing import TYPE_CHECKING

from payload.programs.translation.holes import EvidenceKind, Hole, HoleKind, evidence
from payload.programs.translation.refusals import UpstreamMissingError

if TYPE_CHECKING:
    from payload.programs.context_constraints.other_context import OtherContext
    from payload.programs.context_model import ContextModel
    from payload.programs.translation.drafting import Drafting

FOREIGN_IDENTITY = "foreign identity"
OPAQUE_VALUE = "opaque value"


def refuse_missing_upstream(context: ContextModel, others: tuple[OtherContext, ...]) -> None:
    """Refuse a consumed event its upstream Context model in the repo does not produce as read.

    Raises:
        UpstreamMissingError: the source context, its event or one of the fields read is missing.
    """
    upstream = {other.name: other for other in others}
    for consumed in context.consumed_events:
        named = f"consumed event {consumed.name!r} of {context.name!r}"
        source = upstream.get(consumed.source or "")
        if source is None:
            msg = f"{named} comes from {consumed.source!r}, which is no Context model of the repo"
            raise UpstreamMissingError(msg)
        produced = dict(source.produced).get(consumed.name)
        if produced is None:
            msg = f"{named}: {source.name!r} produces no event {consumed.name!r}"
            raise UpstreamMissingError(msg)
        missing = [name for name in consumed.fields if name not in produced]
        if missing:
            msg = f"{named}: {source.name!r} produces it without {missing}"
            raise UpstreamMissingError(msg)


def beyond_the_context(drafting: Drafting) -> bool:
    """Raise the consumed-event and external-field Holes; whether the context has either."""
    model = drafting.board.model
    for consumed in model.consumed_events:
        drafting.judge.choose(
            Hole(
                element=consumed.name,
                kind=HoleKind.CONSUMED_EVENT,
                options=consumed.fields,
                candidate={"event": consumed.name, "mapping": {f: f for f in consumed.fields}},
                evidence=(
                    *evidence(EvidenceKind.EVENT, [consumed.name]),
                    *evidence(EvidenceKind.FIELD, consumed.fields),
                ),
                inputs=(consumed.source or "",),
            )
        )
    triggered = [(s.name, e) for s in model.external_systems for e in s.triggers]
    for system, event in triggered:
        for name in event.fields:
            if drafting.types.is_value(name):
                drafting.judge.choose(_external_field(system, event.name, name))
    return bool(model.consumed_events or triggered)


def _external_field(system: str, event: str, name: str) -> Hole:
    return Hole(
        element=f"{event}.{name}",
        kind=HoleKind.EXTERNAL_FIELD,
        options=(OPAQUE_VALUE, FOREIGN_IDENTITY),
        candidate=OPAQUE_VALUE,
        evidence=(
            *evidence(EvidenceKind.ELEMENT, [system]),
            *evidence(EvidenceKind.EVENT, [event]),
            *evidence(EvidenceKind.FIELD, [name]),
        ),
    )
