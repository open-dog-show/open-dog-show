"""The Translation ledger (ADR-0027): every filled Hole of a context, and the Judge that reads it.

One committed file per context, `code-model/translation.yml`, its shape
`payload/schemas/translation-ledger.schema.json`. An entry is the Hole as the
Draft raised it, its options, candidate, evidence names and mechanical input,
with the choice, its one-line reason and who made it, and the Verifier's
verdict when a model verified it: the human checks at approval what no model
did, and a flag rides on the entry for the human to read. The Judge answers each
Hole the Draft raises from the entry under the same key, but only while that
entry still records the Hole as raised: once the evidence or the input moves,
the entry no longer answers it and the Hole is open again.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any, cast

from payload.programs.code_model import DIRECTORY, TRANSLATION_LEDGER
from payload.programs.files import read_yaml, write_text, yaml_text
from payload.programs.schemas import Definition, ModelInvalidError, inlined, validate
from payload.programs.translation.holes import Evidence, EvidenceKind, Hole, HoleKey, HoleKind

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from payload.programs.translation.holes import Choice

SCHEMA = "translation-ledger.schema.json"
LEDGER_PATH = f"{DIRECTORY}/{TRANSLATION_LEDGER}"


class Verdict(StrEnum):
    """What the Verifier found of a filled Hole: no definite problem, or one."""

    CONFIRMED = "confirmed"
    FLAGGED = "flagged"


@dataclass(frozen=True)
class Verification:
    """The Verifier's verdict on a filled Hole: its model, the verdict, and its proof or problem."""

    by: str
    verdict: Verdict
    reason: str


@dataclass(frozen=True)
class LedgerEntry:
    """A filled Hole: the Hole as raised, the choice, the reason, who chose and who verified.

    `verification` is None where no model verified the choice.
    """

    hole: Hole
    choice: Choice
    reason: str
    by: str
    verification: Verification | None = None


@dataclass(frozen=True)
class Ledger:
    """One context's Translation ledger, its entries in file order."""

    context: str
    entries: tuple[LedgerEntry, ...] = ()

    def by_key(self) -> dict[HoleKey, LedgerEntry]:
        """Return each entry under its Hole's key."""
        return {entry.hole.key: entry for entry in self.entries}

    def previous(self, hole: Hole) -> LedgerEntry | None:
        """Return the entry `hole` re-opens: one under its key that records another Hole.

        A re-run shows it beside the open Hole (ADR-0027); None for a new or a settled Hole.
        """
        entry = self.by_key().get(hole.key)
        return entry if entry is not None and entry.hole != hole else None

    def without(self, dropped: tuple[LedgerEntry, ...]) -> Ledger:
        """Return the ledger with the `dropped` entries left out, the rest in file order."""
        return Ledger(self.context, tuple(e for e in self.entries if e not in dropped))

    def unconfirmed_since(self, before: Ledger) -> tuple[LedgerEntry, ...]:
        """Return each entry new or changed since `before` that no model confirmed, in file order.

        No model verified its choice, or the Verifier flagged it.
        """
        earlier = before.by_key()
        return tuple(
            entry
            for entry in self.entries
            if earlier.get(entry.hole.key) != entry
            and (entry.verification is None or entry.verification.verdict is Verdict.FLAGGED)
        )


@dataclass
class Judge:
    """Answers every Hole the Draft raises from the ledger, and remembers each one raised."""

    ledger: Ledger
    raised: list[Hole] = field(default_factory=list)

    def choose(self, hole: Hole) -> Choice:
        """Raise `hole` and return the ledger's choice for it, or its candidate while it is open."""
        if all(raised.key != hole.key for raised in self.raised):
            self.raised.append(hole)
        return self.ledger.by_key()[hole.key].choice if self.settled(hole) else hole.candidate

    def settled(self, hole: Hole) -> bool:
        """Whether an entry answers `hole` as raised: its choice is then the ledger's."""
        entry = self.ledger.by_key().get(hole.key)
        return entry is not None and entry.hole == hole

    @property
    def open(self) -> tuple[Hole, ...]:
        """Every Hole raised that no entry answers: none under its key, or one recording another."""
        return tuple(hole for hole in self.raised if not self.settled(hole))

    @property
    def unclaimed(self) -> tuple[LedgerEntry, ...]:
        """Every entry whose key no raised Hole has."""
        keys = {hole.key for hole in self.raised}
        return tuple(entry for entry in self.ledger.entries if entry.hole.key not in keys)


class LedgerInvalidError(ModelInvalidError):
    """The ledger does not fit its schema, keys one Hole twice or chooses outside the options."""


def parse_ledger(document: object) -> Ledger:
    """Validate the ledger's document and return it typed.

    Raises:
        LedgerInvalidError: the document misfits the schema, two entries share a key,
            or an enumerated choice is none of its Hole's options; names the entry.
    """
    try:
        validate(document, Definition(SCHEMA, "ledger"), TRANSLATION_LEDGER)
    except ModelInvalidError as error:
        raise LedgerInvalidError(str(error)) from error
    raw = cast("Mapping[str, Any]", document)
    entries = tuple(_entry(e) for e in raw["entries"])
    _refuse_twice_keyed(entries)
    for entry in entries:
        _refuse_unoffered(entry)
    return Ledger(raw["context"], entries)


def _entry(document: Mapping[str, Any]) -> LedgerEntry:
    hole = Hole(
        element=document["element"],
        kind=HoleKind(document["kind"]),
        options=tuple(document["options"]),
        candidate=document["candidate"],
        evidence=tuple(
            Evidence(EvidenceKind(kind), name)
            for named in document["evidence"]
            for kind, name in named.items()
        ),
        inputs=tuple(document.get("inputs", ())),
    )
    return LedgerEntry(
        hole,
        document["choice"],
        document["reason"],
        document["by"],
        _verification(document.get("verification")),
    )


def _verification(document: Mapping[str, str] | None) -> Verification | None:
    if document is None:
        return None
    return Verification(document["by"], Verdict(document["verdict"]), document["reason"])


def _refuse_twice_keyed(entries: tuple[LedgerEntry, ...]) -> None:
    seen: set[HoleKey] = set()
    for entry in entries:
        key = entry.hole.key
        if key in seen:
            msg = f"{TRANSLATION_LEDGER}: the {key.kind} of {key.element!r} has two entries"
            raise LedgerInvalidError(msg)
        seen.add(key)


def check_entry(entry: LedgerEntry) -> None:
    """Refuse an entry the ledger could not hold: off its kind's shape, or outside its options.

    Raises:
        LedgerInvalidError: names the entry's path in the schema, or the unoffered choice.
    """
    try:
        validate(_entry_document(entry), Definition(SCHEMA, "entry"), TRANSLATION_LEDGER)
    except ModelInvalidError as error:
        raise LedgerInvalidError(str(error)) from error
    _refuse_unoffered(entry)


def entry_problem(document: object) -> str | None:
    """Return why one entry's document is off its Hole kind's shape or options; None if it fits."""
    try:
        validate(document, Definition(SCHEMA, "entry"), TRANSLATION_LEDGER)
        _refuse_unoffered(_entry(cast("Mapping[str, Any]", document)))
    except ModelInvalidError as error:
        return str(error)
    return None


def _refuse_unoffered(entry: LedgerEntry) -> None:
    hole = entry.hole
    if hole.kind.enumerated and entry.choice not in hole.options:
        msg = (
            f"{TRANSLATION_LEDGER}: the {hole.kind} of {hole.element!r} chooses {entry.choice!r},"
            f" none of its options {list(hole.options)}"
        )
        raise LedgerInvalidError(msg)


def choice_schema(kind: HoleKind) -> dict[str, Any]:
    """Return the JSON Schema a choice of `kind` must fit, every reference in it inlined."""
    definitions: dict[str, Any] = Definition(SCHEMA, "entry").load()["$defs"]
    for shape in definitions["entry"]["allOf"]:
        kinds = shape["if"]["properties"]["kind"]
        if kind.value in kinds.get("enum", [kinds.get("const")]):
            return cast(
                "dict[str, Any]", inlined(shape["then"]["properties"]["choice"], definitions)
            )
    msg = f"{SCHEMA} shapes no choice of the kind {kind.value!r}"
    raise LedgerInvalidError(msg)


def ledger_document(ledger: Ledger) -> dict[str, object]:
    """Return the ledger as its YAML document."""
    return {"context": ledger.context, "entries": [_entry_document(e) for e in ledger.entries]}


def _entry_document(entry: LedgerEntry) -> dict[str, object]:
    document = hole_document(entry.hole) | {
        "choice": entry.choice,
        "reason": entry.reason,
        "by": entry.by,
    }
    verification = entry.verification
    if verification is not None:
        document["verification"] = {
            "by": verification.by,
            "verdict": verification.verdict.value,
            "reason": verification.reason,
        }
    return document


def with_entry(ledger: Ledger, entry: LedgerEntry) -> Ledger:
    """Return the ledger with `entry` in place of the one under its key, or appended."""
    key = entry.hole.key
    if key not in ledger.by_key():
        return Ledger(ledger.context, (*ledger.entries, entry))
    entries = tuple(entry if e.hole.key == key else e for e in ledger.entries)
    return Ledger(ledger.context, entries)


def hole_document(hole: Hole) -> dict[str, object]:
    """Return a Hole as a ledger entry holds it, before its choice."""
    document: dict[str, object] = {
        "element": hole.element,
        "kind": hole.kind.value,
        "options": list(hole.options),
        "candidate": hole.candidate,
        "evidence": [{e.kind.value: e.name} for e in hole.evidence],
    }
    if hole.inputs:
        document["inputs"] = list(hole.inputs)
    return document


def load_ledger(home: Path, context: str) -> Ledger:
    """Read the ledger at the context's home; an empty one for `context` when there is none.

    Raises:
        LedgerInvalidError: the ledger does not parse, or is another context's.
    """
    path = home / LEDGER_PATH
    if not path.is_file():
        return Ledger(context)
    ledger = parse_ledger(read_yaml(path))
    if ledger.context != context:
        msg = f"{TRANSLATION_LEDGER}: the ledger of {ledger.context!r}, not of {context!r}"
        raise LedgerInvalidError(msg)
    return ledger


def write_ledger(home: Path, ledger: Ledger) -> None:
    """Write the ledger at the context's home."""
    write_text(home / LEDGER_PATH, yaml_text(ledger_document(ledger)))
