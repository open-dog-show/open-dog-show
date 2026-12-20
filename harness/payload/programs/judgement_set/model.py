"""The judgement set (ADR-0046) as typed rows, parsed once from its data file.

The data file, `payload/judgement-set.yml`, is the set's only copy: the Markdown
tables and the viewer are rendered from it, the Self-test reads its SF cells
through here, the Generator core renders its Rule lines into the rule files,
and the Eval-case keys will read it once they are built. `load_judgement_set`
is the shell; `parse_judgement_set` decides, and refuses a set the schema allows
but whose rows disagree with each other.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any, cast

from payload.programs.files import PAYLOAD, read_yaml
from payload.programs.schemas import Definition, validate

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

SCHEMA = Definition("judgement-set.schema.json", "judgementSet")
DATA = PAYLOAD / "judgement-set.yml"

# A row id as the texts name one: a catalogue family or HAR, then dash-joined parts.
ROW_ID = re.compile(r"\b(?:DDD|CA|HEX|EAA|CC|WELC|RF|REV|HAR)(?:-[A-Z0-9]+)+\b")
FOOTNOTE = re.compile(r"\[\^(\d+)\]")
HARNESS_PREFIX = "HAR-"
# A Legacy carrier reading so names its stormed placement's carriers.
SAME = "the same"
# The process Gates (ADR-0036): they judge no code element the agent writes, so a
# row only they carry has no Gate line. The ledger Gate, the report-field Gates,
# the Coverage gates and regenerate-and-compare, and the Gates over the models and
# the Scenario ring, whose failure the Evidence report's row explains.
PROCESS_GATES = frozenset(
    {
        "HAR-GATE-LEDGER",
        "HAR-GATE-EVFIELDS",
        "HAR-GATE-EVCLAIMS",
        "HAR-GATE-COVER",
        "HAR-GATE-DIFFCOV",
        "HAR-GATE-DMCOV",
        "HAR-GATE-REGEN",
        "HAR-GATE-MODEL",
        "HAR-MODEL-ONEREJ",
        "HAR-GATE-SCEN",
        "HAR-GATE-TESTCOUNT",
    }
)


class JudgementSetError(Exception):
    """The set's rows disagree with each other; the message names the source and the row."""


class Section(StrEnum):
    """The table a row belongs to: a catalogue family, or a harness step."""

    DDD = "ddd"
    ARCHITECTURE = "architecture"
    CODE = "code"
    REFACTORING = "refactoring"
    REVIEW = "review"
    GATES = "gates"
    CHARTING = "charting"
    STORM = "storm"
    TRANSLATION = "translation"
    FILL = "fill"
    TICKET_REVIEW = "ticket-review"
    CLOSE = "close"
    SELF = "self"


class Rung(StrEnum):
    """A rung of the Ladder (ADR-0031), or one of the markers that stand outside it."""

    GENERATED = "1"
    GATE = "2"
    SCRIPT_FED = "3"
    PROSE = "4"
    NOT_JUDGED = "not judged"
    SUPERSEDED = "superseded"
    PROGRAM = "program"
    FREE_FORM = "free-form"
    NONE = "none"


class ReviewClass(StrEnum):
    """ADR-0030's Review class that raises a rung-3 carrier's Findings."""

    DEFECT = "defect"
    COMPLIANCE = "compliance"
    DISPOSITION = "disposition"


class ContextKind(StrEnum):
    """The context kind a harness row applies to (ADR-0029)."""

    STORMED = "stormed"
    LEGACY = "legacy"
    BOTH = "both"


class CaseKind(StrEnum):
    """What exercises a row: GS, SF, EC and RC as the set's key reads them, or a unit test."""

    GS = "GS"
    SF = "SF"
    EC = "EC"
    RC = "RC"
    UNIT_TEST = "unit test"


class Crispness(StrEnum):
    """Whether the memo's source states the rule as a checkable rule or leaves it to taste."""

    CRISP = "C"
    TASTE = "T"


class Consequence(StrEnum):
    """Whether breaking the rule can give wrong results or costs only maintainability."""

    WRONG_RESULTS = "W"
    MAINTAINABILITY = "M"


class Inputs(StrEnum):
    """Whether judging the rule needs only the repo or intent from outside the code."""

    REPO = "R"
    OUTSIDE = "X"


class Scope(StrEnum):
    """Where a Rule line's element lives in the canonical layout; the Emitter spells its paths.

    `inner` is the domain and application layers together, `adapters` the
    infrastructure and interfaces layers, `source` every production file.
    """

    DOMAIN = "domain"
    APPLICATION = "application"
    INNER = "inner"
    ADAPTERS = "adapters"
    FILL = "fill"
    SOURCE = "source"
    TESTS = "tests"


class WorkKind(StrEnum):
    """What a cited work is; a paper or a web page is found by its URL."""

    BOOK = "book"
    PAPER = "paper"
    WEB = "web"


@dataclass(frozen=True)
class Work:
    """A cited book, paper or web page, named once in the works list by its key."""

    key: str
    author: str
    title: str
    year: int
    edition: str
    kind: WorkKind
    url: str


@dataclass(frozen=True)
class Page:
    """A cited page: the printed number, or the PDF's own count where `pdf` is set."""

    number: int
    pdf: bool


@dataclass(frozen=True)
class Quotation:
    """A verbatim quote from a work, and the page it is on; a web page has none."""

    work: str
    quote: str
    page: Page | None


@dataclass(frozen=True)
class ChapterCitation:
    """A whole chapter of a work, and its page range."""

    work: str
    chapter: str
    pages: str


@dataclass(frozen=True)
class WholeWork:
    """A work cited as a whole."""

    work: str


type Footnote = Quotation | ChapterCitation | WholeWork


@dataclass(frozen=True)
class Flags:
    """The memo's three flags, and its reasons beside them by flag name, where it gives any.

    Where the memo splits a flag, the value is the one it names first; the note holds the split.
    """

    crisp: Crispness
    consequence: Consequence
    inputs: Inputs
    notes: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Carrier:
    """One aspect of a rule and the rung that carries it; a rung-3 one names its Review class."""

    rung: Rung
    review_class: ReviewClass | None
    text: str


@dataclass(frozen=True)
class Placement:
    """How a catalogue rule is carried in one context kind, and what exercises it there."""

    carriers: tuple[Carrier, ...]
    cases: tuple[CaseKind, ...]


@dataclass(frozen=True)
class RuleLine:
    """How a row reads in the rule file of its scope (ADR-0036).

    A Gate row's `text` is the prohibition and `fix` what to do instead; a
    review-only row's `text` is its quotable rule and `fix` is empty.
    """

    scope: Scope
    text: str
    fix: str

    def texts(self) -> Iterator[str]:
        """Yield the line's texts."""
        yield from (self.text, self.fix)

    def sentence(self) -> str:
        """Return the line as a rule file reads it: `text.`, and `Instead, fix.` after a fix."""
        fix = f" Instead, {self.fix}." if self.fix else ""
        return f"{self.text}.{fix}"


class Carriage(StrEnum):
    """How the Gates carry a catalogue row, the strongest of its rung-2 carriers.

    `code` when some Gate judges code the agent writes: a Gate not in
    `PROCESS_GATES`, or one the carrier names no row for, such as "Gate (lint)".
    `through a row` when the strongest names another catalogue row, whose own
    Rule line carries the Gate. `process` when only process Gates carry it.
    """

    CODE = "code"
    THROUGH_ROW = "through a row"
    PROCESS = "process"
    NONE = "none"


def _text_carriage(text: str) -> Carriage:
    named = ROW_ID.findall(text)
    gates = [name for name in named if name.startswith(HARNESS_PREFIX)]
    if not named or any(gate not in PROCESS_GATES for gate in gates):
        return Carriage.CODE
    return Carriage.THROUGH_ROW if len(gates) < len(named) else Carriage.PROCESS


@dataclass(frozen=True)
class CatalogueRow:
    """A rule of the source-derived catalogue, with the memo's flags and source quotes.

    `rule_line` is how the row reads in a rule file. The parser requires one,
    with its fix, on a row a Gate on code carries, and one on a row a Review
    class checks; it refuses a fix on a row only process Gates carry.
    """

    id: str
    section: Section
    rule: str
    stormed: Placement
    legacy: Placement
    flags: Flags
    source: str
    footnotes: tuple[Footnote, ...]
    rule_line: RuleLine | None = None

    def texts(self) -> Iterator[str]:
        """Yield every text of the row that may name another row or a footnote."""
        yield self.rule
        for placement in (self.stormed, self.legacy):
            yield from (carrier.text for carrier in placement.carriers)
        yield from (note for _, note in self.flags.notes)
        yield self.source
        if self.rule_line:
            yield from self.rule_line.texts()

    def carriers(self) -> Iterator[Carrier]:
        """Yield every carrier of the row, stormed before Legacy."""
        yield from self.stormed.carriers
        yield from self.legacy.carriers

    def carriage(self) -> Carriage:
        """Return how the Gates carry the row, a Legacy "the same" read as its stormed carriers."""
        kinds = {_text_carriage(text) for text in self._gate_texts()}
        order = (Carriage.CODE, Carriage.THROUGH_ROW, Carriage.PROCESS)
        return next((kind for kind in order if kind in kinds), Carriage.NONE)

    def _gate_texts(self) -> Iterator[str]:
        stormed = [c.text for c in self.stormed.carriers if c.rung is Rung.GATE]
        legacy = [c.text for c in self.legacy.carriers if c.rung is Rung.GATE]
        yield from stormed
        yield from stormed if any(text.startswith(SAME) for text in legacy) else legacy

    @property
    def reviewed(self) -> bool:
        """Whether a Review class checks some aspect of the row, in either context kind."""
        return any(carrier.review_class for carrier in self.carriers())

    def review_class_in(self, kind: ContextKind) -> ReviewClass | None:
        """Return the Review class that checks the row in a context of `kind`, None if none does.

        A Legacy carrier reading "the same" brings the stormed carriers' Review
        class after the Legacy carriers' own; `both` reads the stormed placement.
        """
        return next((c.review_class for c in self._carriers_in(kind) if c.review_class), None)

    def reviewed_aspect_in(self, kind: ContextKind) -> str:
        """Return the aspect a Review class judges in `kind` beside a Gate; "" with no Gate there.

        A Gate carries the row's crisp form, and the class only what its own
        carrier names, such as "for the subtler forms".
        """
        carriers = self._carriers_in(kind)
        if not any(c.rung is Rung.GATE for c in carriers):
            return ""
        return next((c.text for c in carriers if c.review_class), "")

    def _carriers_in(self, kind: ContextKind) -> tuple[Carrier, ...]:
        carriers = self.legacy.carriers if kind is ContextKind.LEGACY else self.stormed.carriers
        if kind is ContextKind.LEGACY and any(c.text.startswith(SAME) for c in carriers):
            carriers = (*carriers, *self.stormed.carriers)
        return carriers


@dataclass(frozen=True)
class HarnessRow:
    """A harness-owned Gate, signal or pipeline judgement, grounded in its own text."""

    id: str
    section: Section
    judgement: str
    rung: Rung
    context: ContextKind | None
    rung_note: str
    where: tuple[str, ...]
    judged_by: str
    grounding: str
    footnotes: tuple[Footnote, ...]
    cases: tuple[CaseKind, ...]

    def texts(self) -> Iterator[str]:
        """Yield every text of the row that may name another row or a footnote."""
        yield from (self.judgement, self.rung_note, self.judged_by, *self.where, self.grounding)


type Row = CatalogueRow | HarnessRow


@dataclass(frozen=True)
class JudgementSet:
    """Every cited work and every row, in the data file's order."""

    works: tuple[Work, ...]
    rows: tuple[Row, ...]

    def work(self, key: str) -> Work:
        """Return the work a footnote names by `key`; raise if the works list has none."""
        for work in self.works:
            if work.key == key:
                return work
        msg = f"the works list has no work {key}"
        raise JudgementSetError(msg)

    def in_section(self, section: Section) -> tuple[Row, ...]:
        """Return the rows of one table, in order."""
        return tuple(row for row in self.rows if row.section is section)

    def catalogue(self) -> tuple[CatalogueRow, ...]:
        """Return the catalogue's rows, in order."""
        return tuple(row for row in self.rows if isinstance(row, CatalogueRow))


def _carrier(document: dict[str, Any]) -> Carrier:
    review_class = document.get("review_class")
    return Carrier(
        Rung(document["rung"]),
        ReviewClass(review_class) if review_class else None,
        document.get("text", ""),
    )


def _placement(document: dict[str, Any]) -> Placement:
    return Placement(
        tuple(_carrier(carrier) for carrier in document["carriers"]),
        tuple(CaseKind(case) for case in document["cases"]),
    )


def _flags(document: dict[str, Any]) -> Flags:
    flags = document["flags"]
    return Flags(
        Crispness(flags["crisp"]),
        Consequence(flags["consequence"]),
        Inputs(flags["inputs"]),
        tuple(document.get("flag_notes", {}).items()),
    )


def _work(document: dict[str, Any]) -> Work:
    return Work(
        key=document["key"],
        author=document["author"],
        title=document["title"],
        year=document["year"],
        edition=document.get("edition", ""),
        kind=WorkKind(document["kind"]),
        url=document.get("url", ""),
    )


def _page(document: dict[str, Any]) -> Page | None:
    if "page" in document:
        return Page(document["page"], pdf=False)
    if "pdf_page" in document:
        return Page(document["pdf_page"], pdf=True)
    return None


def _footnote(document: dict[str, Any]) -> Footnote:
    if "quote" in document:
        return Quotation(document["work"], document["quote"], _page(document))
    if "chapter" in document:
        return ChapterCitation(document["work"], document["chapter"], document["pages"])
    return WholeWork(document["work"])


def _footnotes(document: dict[str, Any]) -> tuple[Footnote, ...]:
    return tuple(_footnote(footnote) for footnote in document.get("footnotes", ()))


def _rule_line(document: dict[str, Any] | None) -> RuleLine | None:
    if document is None:
        return None
    return RuleLine(Scope(document["scope"]), document["text"], document.get("fix", ""))


def _catalogue_row(document: dict[str, Any]) -> CatalogueRow:
    return CatalogueRow(
        id=document["id"],
        section=Section(document["section"]),
        rule=document["rule"],
        stormed=_placement(document["stormed"]),
        legacy=_placement(document["legacy"]),
        flags=_flags(document),
        source=document["source"],
        footnotes=_footnotes(document),
        rule_line=_rule_line(document.get("rule_line")),
    )


def _harness_row(document: dict[str, Any]) -> HarnessRow:
    context = document.get("context")
    return HarnessRow(
        id=document["id"],
        section=Section(document["section"]),
        judgement=document["judgement"],
        rung=Rung(document["rung"]),
        context=ContextKind(context) if context else None,
        rung_note=document.get("rung_note", ""),
        where=tuple(document.get("where", ())),
        judged_by=document.get("judged_by", ""),
        grounding=document["grounding"],
        footnotes=_footnotes(document),
        cases=tuple(CaseKind(case) for case in document["cases"]),
    )


def _row(document: dict[str, Any]) -> Row:
    if "rule" in document:
        return _catalogue_row(document)
    return _harness_row(document)


def _repeated(keys: list[str]) -> list[str]:
    return sorted(key for key in set(keys) if keys.count(key) > 1)


def _disagreements(judgement_set: JudgementSet) -> Iterator[str]:
    keys = [work.key for work in judgement_set.works]
    yield from (f"the work {key} is listed more than once" for key in _repeated(keys))
    ids = [row.id for row in judgement_set.rows]
    yield from (f"{row_id} is used more than once" for row_id in _repeated(ids))
    for row in judgement_set.rows:
        for named in sorted({name for text in row.texts() for name in ROW_ID.findall(text)}):
            if named not in ids:
                yield f"{row.id} names {named}, which is not a row"
        for cited in sorted({footnote.work for footnote in row.footnotes} - set(keys)):
            yield f"{row.id} cites {cited}, which is not in the works list"
        yield from _footnote_disagreements(row)
        if isinstance(row, CatalogueRow):
            yield from _rule_line_disagreements(row)


def _missing_line(row: CatalogueRow) -> Iterator[str]:
    if row.carriage() is Carriage.CODE:
        yield f"{row.id} is carried by a Gate on code, so it needs a Rule line with a fix"
    elif row.reviewed:
        yield f"{row.id} is checked by a Review class, so it needs a Rule line"


def _misplaced_fix(row: CatalogueRow, line: RuleLine) -> Iterator[str]:
    carriage = row.carriage()
    if line.fix and carriage not in {Carriage.CODE, Carriage.THROUGH_ROW}:
        yield f"{row.id}'s Rule line gives a fix, but no Gate on code carries the row"
    if not line.fix and carriage is Carriage.CODE:
        yield f"{row.id}'s Rule line has no fix, but a Gate on code carries the row"
    elif not line.fix and not row.reviewed:
        yield f"{row.id}'s Rule line has no fix, but no Review class checks the row"


def _rule_line_disagreements(row: CatalogueRow) -> Iterator[str]:
    line = row.rule_line
    if line is None:
        yield from _missing_line(row)
        return
    yield from _misplaced_fix(row, line)
    if any(FOOTNOTE.search(text) for text in line.texts()):
        yield f"{row.id}'s Rule line carries a footnote marker, which no rule file resolves"


def _footnote_disagreements(row: Row) -> Iterator[str]:
    used = {int(number) for text in row.texts() for number in FOOTNOTE.findall(text)}
    if used != set(range(1, len(row.footnotes) + 1)):
        markers = ", ".join(f"[^{number}]" for number in sorted(used))
        yield (
            f"{row.id} uses the footnote markers {markers}: {len(used)} footnotes are used, "
            f"{len(row.footnotes)} are given"
        )


def parse_judgement_set(document: object, source: str) -> JudgementSet:
    """Return the set in `document`, read from `source`; raise if its rows fail the schema.

    It also refuses what the schema cannot see across records: a work or a row id listed
    twice, a text naming a row the set lacks, a footnote citing a work the list lacks,
    a row's footnote markers and footnotes out of step, a footnote marker in a Rule
    line, and a Rule line out of step with the row's carriers: a row a Gate on code
    carries needs one with a fix, a row a Review class checks needs one, a fix needs a
    Gate on code, direct or through another row, and a line without one a Review class.
    """
    validate(document, SCHEMA, source)
    parsed = cast("dict[str, Any]", document)
    judgement_set = JudgementSet(
        tuple(_work(work) for work in parsed["works"]),
        tuple(_row(row) for row in parsed["rows"]),
    )
    problems = list(_disagreements(judgement_set))
    if problems:
        msg = f"{source}: " + "; ".join(problems)
        raise JudgementSetError(msg)
    return judgement_set


def load_judgement_set(path: Path) -> JudgementSet:
    """Read and parse the judgement set's data file at `path`."""
    return parse_judgement_set(read_yaml(path), str(path))
