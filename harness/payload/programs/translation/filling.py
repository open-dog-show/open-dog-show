"""The Translation's model step (ADR-0027, ADR-0047): each open Hole filled, checked and verified.

The filler, on its Model assignment, answers each open Hole headless with one
option and a reason, or with no option fitting. Its answer is held to its
schema, to its kind's shape and options as a ledger entry, to the Draft,
which refuses a choice that does not fit its Hole, and to the Code model's
schema and constraints, which it may not break where the Draft without it did
not; any
misfit rejects the fill and the Hole stays open, unless the filler, asked once
more with its rejected answer and why, mends it. A fill that holds is checked
by the Verifier on another model, whose verdict rides on the entry, or by the
human at approval where the Verifier's assignment is `human`. A Hole no
option fits returns the Slices its evidence reaches to their Storm, and the
other Holes proceed.

An answer can raise further Holes: a local identity answered "value" brings
that field's value-type Holes, the pattern moves the storage candidates. So
the step fills in rounds, re-running the Draft after each until no Hole it has
not asked is open. The chain is two deep today, so `ROUNDS` leaves one round
of margin and stops a longer chain as a guard. A Hole is asked once as raised:
re-raised unchanged, after a rejection or a return, it is not asked again,
while one re-raised with a new candidate or evidence is a new question. A
refusal of the Draft, such as a context whose consumed events the Code model
cannot hold yet, stops the step with the fills made before it kept; so does an
offered option the Code model cannot hold yet, such as event sourcing, since
asking again would push the filler off what may be the right answer.
"""

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from payload.programs.code_model import schema_findings
from payload.programs.context_model import CONTEXT_FILE
from payload.programs.gates import model as model_gate
from payload.programs.headless.answer import AnswerInvalidError
from payload.programs.headless.step import ask
from payload.programs.model_constraints import models as model_constraints
from payload.programs.translation.answers import (
    NoOptionFits,
    read_fill,
    read_verification,
)
from payload.programs.translation.ledger import (
    LedgerEntry,
    LedgerInvalidError,
    Verdict,
    check_entry,
    with_entry,
)
from payload.programs.translation.prompts import (
    Briefing,
    EvidenceFile,
    Retry,
    filler_prompt,
    verifier_prompt,
)
from payload.programs.translation.reach import reached_slices
from payload.programs.translation.refusals import ChoiceInvalidError, TranslationError

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from payload.programs.code_model import CodeModel
    from payload.programs.context_model import ContextModel
    from payload.programs.headless.claude import Headless
    from payload.programs.translation.draft import Translation
    from payload.programs.translation.holes import Hole, HoleKey
    from payload.programs.translation.ledger import Ledger
    from payload.programs.translation.prompts import Grounding

ROUNDS = 3
VERIFYING_ROW = "HAR-TR-VER"


class SameModelError(Exception):
    """The Verifier is assigned the filler's model (ADR-0047, invariant 1); names the model."""


@dataclass(frozen=True)
class Models:
    """The filler's model and the Verifier's, None where the human verifies at approval."""

    filler: str
    verifier: str | None

    def __post_init__(self) -> None:
        """Refuse a Verifier on the filler's model, which would favour its own output."""
        if self.verifier == self.filler:
            msg = f"the Verifier is assigned {self.filler}, the filler's model"
            raise SameModelError(msg)


@dataclass(frozen=True)
class Sources:
    """What a Hole's prompts are built from: the Context model, its files' text, the rows' words.

    `texts` holds each file under `context-model/` by its path there; `rows`
    the Translation's judgement-set rows by id, HAR-TR-VER among them.
    """

    context: ContextModel
    texts: Mapping[str, str]
    rows: Mapping[str, Grounding]

    def briefing(self, hole: Hole, draft: CodeModel) -> Briefing:
        """Return the Hole's briefing: its row, the files its evidence reaches, `draft`'s types."""
        paths = (CONTEXT_FILE, *(s.source for s in reached_slices(self.context, hole)))
        files = tuple(EvidenceFile(path, self.texts[path]) for path in paths)
        types = (*draft.id_types, *(v.name for v in draft.value_types))
        return Briefing(self.context.name, self.rows[hole.kind.row], files, types)


@dataclass(frozen=True)
class Filled:
    """A fill that held, verified where a model verifies: the ledger entry it becomes."""

    entry: LedgerEntry


@dataclass(frozen=True)
class Rejected:
    """A fill rejected, its Hole left open: why, naming the misfit."""

    hole: Hole
    why: str


@dataclass(frozen=True)
class Returned:
    """A Hole no option fits: the Slices its evidence reaches go back to their Storm."""

    hole: Hole
    slices: tuple[str, ...]
    question: str


type Outcome = Filled | Rejected | Returned


def _key(outcome: Outcome) -> HoleKey:
    return outcome.entry.hole.key if isinstance(outcome, Filled) else outcome.hole.key


@dataclass(frozen=True)
class _Asking:
    """One Hole being asked: the ledger and the Draft it is asked against, and its briefing."""

    hole: Hole
    ledger: Ledger
    draft: Translation
    briefing: Briefing


@dataclass(frozen=True)
class _Misfit:
    """A filler's answer that does not hold: its text and why."""

    answer: str
    why: str


@dataclass(frozen=True)
class Filler:
    """The model step on one Hole: its sources, the headless port, the models, and the Draft."""

    sources: Sources
    headless: Headless
    models: Models
    translate: Callable[[Ledger], Translation]

    def fill(self, hole: Hole, ledger: Ledger) -> Outcome:
        """Ask the filler for `hole` and return what came of it, checked against `ledger`.

        Raises:
            ModelUnavailableError: the filler's or the Verifier's model did not answer.
            StepFailedError: a call failed for another reason.
        """
        draft = self.translate(ledger)
        briefing = replace(self.sources.briefing(hole, draft.model), previous=ledger.previous(hole))
        asking = _Asking(hole, ledger, draft, briefing)
        found = self._answer(asking, None)
        if isinstance(found, _Misfit):
            retried = self._answer(asking, Retry(found.answer, found.why))
            if isinstance(retried, _Misfit):
                return Rejected(hole, f"{found.why}; asked again: {retried.why}")
            found = retried
        if isinstance(found, Returned):
            return found
        return self._verified(found, asking.briefing)

    def _answer(self, asking: _Asking, retry: Retry | None) -> LedgerEntry | Returned | _Misfit:
        """Ask the filler once; return the entry its answer makes, the return, or the misfit."""
        hole = asking.hole
        prompt = filler_prompt(hole, asking.briefing, retry)
        answer = ask(self.headless, self.models.filler, prompt).text
        try:
            found = read_fill(answer, hole)
        except AnswerInvalidError as invalid:
            return _Misfit(answer, str(invalid))
        if isinstance(found, NoOptionFits):
            slices = tuple(s.name for s in reached_slices(self.sources.context, hole))
            return Returned(hole, slices, found.question)
        entry = LedgerEntry(hole, found.choice, found.reason, self.models.filler)
        misfit = self._misfit(entry, asking.ledger, asking.draft)
        return entry if misfit is None else _Misfit(answer, misfit)

    def _misfit(self, entry: LedgerEntry, ledger: Ledger, draft: Translation) -> str | None:
        """Return why the ledger, the Draft, or the Code model's schema or constraints refuse it.

        None when all four take it. A misfit `draft`, the Draft from `ledger`,
        already has through another Hole's candidate is not the entry's, so a fill
        that repeats it passes here; each kind's shape keeps its candidate off the
        schema's misfits, and the program writes no Code model the schema refuses.
        """
        try:
            check_entry(entry)
            filled = self.translate(with_entry(ledger, entry))
        except (LedgerInvalidError, ChoiceInvalidError) as misfit:
            return str(misfit)
        before = self._misfits(draft)
        return "; ".join(m for m in self._misfits(filled) if m not in before) or None

    def _misfits(self, translation: Translation) -> list[str]:
        """Return each schema finding and constraint violation of `translation`'s Code model."""
        violations = model_gate.check(
            model_constraints.Models(translation.model, self.sources.context)
        )
        return [*schema_findings(translation.model), *(f"{v.path}: {v.reason}" for v in violations)]

    def _verified(self, entry: LedgerEntry, briefing: Briefing) -> Outcome:
        """Return the entry with the Verifier's verdict, as is where the human verifies."""
        verifier = self.models.verifier
        if verifier is None:
            return Filled(entry)
        prompt = verifier_prompt(entry, briefing, self.sources.rows[VERIFYING_ROW])
        answer = ask(self.headless, verifier, prompt)
        try:
            verification = read_verification(answer.text, entry.hole, verifier)
        except AnswerInvalidError as invalid:
            return Rejected(entry.hole, str(invalid))
        return Filled(replace(entry, verification=verification))


@dataclass(frozen=True)
class Filling:
    """What the step did: the ledger it leaves, each outcome in order, its rounds, and the cap.

    `refusal` names why the Draft stopped the step, None when it did not.
    """

    ledger: Ledger
    outcomes: tuple[Outcome, ...]
    rounds: int
    capped: bool
    refusal: str | None = None

    @property
    def final(self) -> tuple[Outcome, ...]:
        """The last outcome per Hole key, in the order each key was first asked."""
        found: dict[HoleKey, Outcome] = {}
        for outcome in self.outcomes:
            found[_key(outcome)] = outcome
        return tuple(found.values())

    @property
    def settled(self) -> bool:
        """Whether every Hole asked ended filled, before the cap, and nothing stopped the step."""
        filled = all(isinstance(o, Filled) for o in self.final)
        return filled and not self.capped and self.refusal is None


@dataclass
class _Step:
    """The step under way: the ledger so far, every Hole asked, each outcome, the rounds run."""

    ledger: Ledger
    asked: list[Hole] = field(default_factory=list)
    outcomes: list[Outcome] = field(default_factory=list)
    rounds: int = 0

    def unasked(self, filler: Filler) -> list[Hole]:
        """Return each Hole the Draft from the ledger so far leaves open and none has asked."""
        return [hole for hole in filler.translate(self.ledger).open if hole not in self.asked]

    def round(self, filler: Filler) -> bool:
        """Ask every open Hole not asked yet, each fill entered as it holds; whether any was."""
        new = self.unasked(filler)
        if not new:
            return False
        self.rounds += 1
        for hole in new:
            self.asked.append(hole)
            outcome = filler.fill(hole, self.ledger)
            self.outcomes.append(outcome)
            if isinstance(outcome, Filled):
                self.ledger = with_entry(self.ledger, outcome.entry)
        return True

    def filling(self, *, capped: bool, refusal: str | None = None) -> Filling:
        """Return what the step did."""
        return Filling(self.ledger, tuple(self.outcomes), self.rounds, capped, refusal)


def fill_rounds(filler: Filler, ledger: Ledger) -> Filling:
    """Fill every open Hole of the Draft from `ledger`, round by round, up to `ROUNDS`.

    A refusal of the Draft stops the step and keeps the fills made before it.
    """
    step = _Step(ledger)
    try:
        for _round in range(ROUNDS):
            if not step.round(filler):
                return step.filling(capped=False)
        return step.filling(capped=bool(step.unasked(filler)))
    except TranslationError as refused:
        return step.filling(capped=False, refusal=str(refused))


def report(filling: Filling) -> tuple[str, ...]:
    """Return the step's report: how much it filled, then each rejection, return and flag."""
    final = filling.final
    filled = sum(isinstance(o, Filled) for o in final)
    lines = [f"filled {_count(filled, 'Hole')} in {_count(filling.rounds, 'round')}"]
    lines += [line for outcome in final if (line := _line(outcome)) is not None]
    if filling.capped:
        lines.append(f"stopped after {ROUNDS} rounds with Holes still open")
    if filling.refusal is not None:
        lines.append(f"stopped: {filling.refusal}")
    return tuple(lines)


def _line(outcome: Outcome) -> str | None:
    if isinstance(outcome, Rejected):
        return f"{outcome.hole.named} is rejected: {outcome.why}"
    if isinstance(outcome, Returned):
        slices = ", ".join(repr(s) for s in outcome.slices)
        one = len(outcome.slices) == 1
        returned = "Slice {} returns to its Storm" if one else "Slices {} return to their Storm"
        return f"{returned.format(slices)} over {outcome.hole.named}: {outcome.question}"
    verification = outcome.entry.verification
    if verification is not None and verification.verdict is Verdict.FLAGGED:
        return f"the Verifier flagged {outcome.entry.hole.named}: {verification.reason}"
    return None


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"
