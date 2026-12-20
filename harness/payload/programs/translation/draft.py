"""The Draft (ADR-0027, as amended): every mechanical declaration, and a typed Hole per judgement.

`translate` reads one strict Context model, the repo's other Context models
and the context's Translation ledger, and derives the Code model: each
mechanical declaration by a fixed rule, each judgement by raising its Hole and
taking the ledger's choice for it, or the Hole's candidate while it is open.
With every Hole answered the result is the Code model; with any open it is the
Draft, never written as a Code model. `draft` is the run with an empty ledger.
No model is called.

Before deriving anything it refuses what no Hole can repair: a consumed event
its upstream does not produce (HAR-TR-UPSTREAM), and a time-triggered event,
which the Code model cannot hold; a Scenario that contradicts a lifecycle, or a
read-model field or policy field no event carries, returns its Slice to its
Storm on the way.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.code_model import CodeActor, CodeModel, aggregate_file
from payload.programs.context_constraints.board import Board
from payload.programs.translation import choices
from payload.programs.translation.aggregates import EVENT_SOURCED, STATE_STORED, Aggregates
from payload.programs.translation.drafting import Drafting
from payload.programs.translation.elements import Elements
from payload.programs.translation.examples import examples
from payload.programs.translation.field_types import context_fields, field_types
from payload.programs.translation.holes import EvidenceKind, Hole, HoleKind, evidence
from payload.programs.translation.ledger import Judge, Ledger
from payload.programs.translation.refusals import NotDerivedError
from payload.programs.translation.upstream import beyond_the_context, refuse_missing_upstream
from payload.programs.translation.value_types import value_types

if TYPE_CHECKING:
    from payload.programs.code_model import ValueType
    from payload.programs.context_constraints.other_context import OtherContext
    from payload.programs.context_model import Actor, ContextModel
    from payload.programs.translation.ledger import LedgerEntry

DOMAIN_MODEL = "domain model"
EVENT_SOURCED_DOMAIN_MODEL = "event-sourced domain model"
PATTERNS = ("transaction script", "active record", DOMAIN_MODEL, EVENT_SOURCED_DOMAIN_MODEL)


@dataclass(frozen=True)
class Translation:
    """A Translation's result: the model derived, every Hole raised, and what stays undecided.

    `model` is the Code model only when `complete`; otherwise it is the Draft,
    each open Hole's candidate standing in for its choice.
    """

    model: CodeModel
    holes: tuple[Hole, ...]
    open: tuple[Hole, ...]
    unclaimed: tuple[LedgerEntry, ...]

    @property
    def complete(self) -> bool:
        """Whether every Hole is answered and every ledger entry answers one."""
        return not self.open and not self.unclaimed


def draft(context: ContextModel, others: tuple[OtherContext, ...] = ()) -> Translation:
    """Return the Draft: the Code model's mechanical part, every Hole open."""
    return translate(context, Ledger(context.name), others)


def translate(
    context: ContextModel, ledger: Ledger, others: tuple[OtherContext, ...] = ()
) -> Translation:
    """Derive the Code model from `context`, answering each Hole from `ledger`.

    Raises:
        UpstreamMissingError: a consumed event its upstream does not produce.
        SliceReturnedError: a Slice whose Context model no Hole's option can repair.
        NotDerivedError: a construct or a choice the Code model cannot hold yet.
        ChoiceInvalidError: a ledger choice its Hole cannot take.
    """
    refuse_missing_upstream(context, others)
    if context.time_triggered_events:
        msg = f"{context.name!r} has a time-triggered event, which the Draft does not derive yet"
        raise NotDerivedError(msg)
    board = Board(context, others)
    judge = Judge(ledger)
    storage = _storage(context, judge)
    types = field_types(board, judge)
    drafting = Drafting(board, judge, types, examples(context))
    model = _CodeModel(drafting, storage).model()
    if beyond_the_context(drafting) and not judge.open:
        msg = f"{context.name!r} consumes or is triggered by events the Code model cannot hold yet"
        raise NotDerivedError(msg)
    return Translation(model, tuple(judge.raised), judge.open, judge.unclaimed)


def _storage(context: ContextModel, judge: Judge) -> str:
    """Raise the pattern Hole and return the storage it implies for each aggregate."""
    hole = Hole(
        element=context.name,
        kind=HoleKind.PATTERN,
        options=PATTERNS,
        candidate=DOMAIN_MODEL,
        evidence=evidence(EvidenceKind.ELEMENT, (a.name for a in context.aggregates)),
    )
    pattern = choices.text(judge.choose(hole), hole)
    if pattern not in {DOMAIN_MODEL, EVENT_SOURCED_DOMAIN_MODEL}:
        msg = f"{context.name!r} is a {pattern}, which the Code model does not hold yet"
        raise NotDerivedError(msg)
    return EVENT_SOURCED if pattern == EVENT_SOURCED_DOMAIN_MODEL else STATE_STORED


@dataclass(frozen=True)
class _CodeModel:
    drafting: Drafting
    storage: str

    def model(self) -> CodeModel:
        context = self.drafting.board.model
        types = self.drafting.types
        values = value_types(
            self.drafting, [f for f in context_fields(context) if types.is_value(f)]
        )
        deriving = Aggregates(self.drafting, self.storage)
        # In the order `code-model/` lists their files, so the model equals the one read back.
        aggregates = tuple(
            sorted(
                (deriving.aggregate(a) for a in context.aggregates),
                key=lambda a: aggregate_file(a.name),
            )
        )
        elements = Elements(self.drafting)
        read_models = tuple(elements.read_model(r) for r in context.read_models)
        policies = tuple(elements.policy(p) for p in context.policies)
        conditions = tuple(c for _p, c in policies if c is not None)
        used = (*context_fields(context), *(f for a in context.actors for f in _actor_fields(a)))
        member_identities = (m.identity.field for a in aggregates for m in a.members)
        return CodeModel(
            context=context.name,
            actors=tuple(
                CodeActor(a.name, types.of(a.identity or ""), types.all_of(a.acts_for))
                for a in context.actors
            ),
            id_types=types.id_types((*used, *member_identities)),
            value_types=_merged(values, tuple(c.result for c in conditions)),
            ports=elements.ports(),
            aggregates=aggregates,
            domain_services=(*elements.domain_services(), *(c.service for c in conditions)),
            read_models=read_models,
            policies=tuple(p for p, _c in policies),
        )


def _actor_fields(actor: Actor) -> tuple[str, ...]:
    return (*((actor.identity,) if actor.identity else ()), *actor.acts_for)


def _merged(values: tuple[ValueType, ...], results: tuple[ValueType, ...]) -> tuple[ValueType, ...]:
    """Return the value types and the condition results, one per name, sorted by name."""
    found: dict[str, ValueType] = {}
    for value_type in (*values, *results):
        found.setdefault(value_type.name, value_type)
    return tuple(found[name] for name in sorted(found))
