"""A Hole (ADR-0027, ADR-0031): one judgement the Context model bounds but does not decide.

A Hole is keyed by the element it sits on and its kind, and carries its
options, its candidate where one exists, the evidence it rests on as names,
and the mechanical input the candidate was computed from. Each kind belongs to
one row of the judgement set's Translation table; a row with several
judgements, such as HAR-TR-H01's base primitive, constraints, attributes and
a list's item type,
has one kind per judgement, so one element can hold a Hole of each.
"""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

type Choice = bool | int | str | list[Choice] | dict[str, Choice] | None
"""A candidate or a chosen option, as the ledger's YAML holds it."""


class HoleKind(StrEnum):
    """What a Hole decides; `row` names its judgement-set row."""

    BASE_PRIMITIVE = "base primitive"
    ATTRIBUTES = "attributes"
    ITEM_TYPE = "item type"
    CONSTRAINTS = "constraints"
    DATA_BOUNDARY = "data boundary"
    LOCAL_IDENTITY = "local identity"
    EXTERNAL_FIELD = "external event field"
    DECISION_KEY = "decision key"
    READ_MODEL_KEY = "read model key"
    POLICY_FORM = "policy form"
    CONDITION = "condition"
    PATTERN = "pattern"
    STORAGE = "storage"
    EXPOSURE = "exposure"
    GUARANTOR = "guarantor"
    CONSUMED_EVENT = "consumed event"

    @property
    def row(self) -> str:
        """The judgement-set row this kind of Hole is placed in."""
        return _ROWS[self]

    @property
    def enumerated(self) -> bool:
        """Whether the choice is exactly one of the Hole's options."""
        return self in _ENUMERATED


_ROWS = MappingProxyType(
    {
        HoleKind.BASE_PRIMITIVE: "HAR-TR-H01",
        HoleKind.ATTRIBUTES: "HAR-TR-H01",
        HoleKind.ITEM_TYPE: "HAR-TR-H01",
        HoleKind.CONSTRAINTS: "HAR-TR-H01",
        HoleKind.DATA_BOUNDARY: "HAR-TR-H03",
        HoleKind.LOCAL_IDENTITY: "HAR-TR-H04",
        HoleKind.EXTERNAL_FIELD: "HAR-TR-H04",
        HoleKind.DECISION_KEY: "HAR-TR-H06",
        HoleKind.READ_MODEL_KEY: "HAR-TR-H10",
        HoleKind.POLICY_FORM: "HAR-TR-H11",
        HoleKind.CONDITION: "HAR-TR-H11",
        HoleKind.PATTERN: "HAR-TR-H13",
        HoleKind.STORAGE: "HAR-TR-H13",
        HoleKind.EXPOSURE: "HAR-TR-H15",
        HoleKind.GUARANTOR: "HAR-TR-HGU",
        HoleKind.CONSUMED_EVENT: "HAR-TR-HCE",
    }
)

_ENUMERATED = frozenset(
    {
        HoleKind.BASE_PRIMITIVE,
        HoleKind.LOCAL_IDENTITY,
        HoleKind.EXTERNAL_FIELD,
        HoleKind.POLICY_FORM,
        HoleKind.PATTERN,
        HoleKind.STORAGE,
        HoleKind.EXPOSURE,
    }
)


class EvidenceKind(StrEnum):
    """What an evidence name names."""

    SLICE = "slice"
    RULE = "rule"
    SCENARIO = "scenario"
    FIELD = "field"
    EVENT = "event"
    ELEMENT = "element"


@dataclass(frozen=True, order=True)
class Evidence:
    """One name a Hole's choice depends on: a Slice, Rule, Scenario, field, event or element."""

    kind: EvidenceKind
    name: str


def evidence(kind: EvidenceKind, names: Iterable[str]) -> tuple[Evidence, ...]:
    """Return one Evidence of `kind` per distinct name in `names`, in first-named order."""
    return tuple(Evidence(kind, name) for name in dict.fromkeys(names))


@dataclass(frozen=True)
class HoleKey:
    """What a Hole is keyed by: the element it sits on and its kind."""

    element: str
    kind: HoleKind


@dataclass(frozen=True)
class Hole:
    """One judgement: its options, candidate, evidence names and mechanical input.

    `candidate` is the Draft's proposal in the shape a choice takes, or None
    where the Context model proposes nothing.
    """

    element: str
    kind: HoleKind
    options: tuple[str, ...]
    candidate: Choice
    evidence: tuple[Evidence, ...]
    inputs: tuple[str, ...] = ()

    @property
    def key(self) -> HoleKey:
        """The element and kind the Hole is keyed by."""
        return HoleKey(self.element, self.kind)

    @property
    def named(self) -> str:
        """The Hole as a report names it: its kind, its element and its row."""
        return f"the {self.kind} of {self.element!r} ({self.kind.row})"
