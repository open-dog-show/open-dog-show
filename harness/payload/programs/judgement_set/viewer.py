"""The judgement set's read-only viewer: one self-contained HTML page generated from the data.

The page shows every section as a table, each rung as a coloured badge, a
catalogue row's flags and source quotes when the row is opened, and every row's
citations, formatted from the works list. It is HTML and
CSS only, no script (ADR-0054), so nothing on it writes back. The output is the
same bytes on every run: rows keep the data file's order.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup, escape

from payload.programs.judgement_set.cells import (
    CONTEXT_LABELS,
    EMPTY,
    carrier_body,
    cases_cell,
    catalogue_cases_cell,
    rule_line_cell,
)
from payload.programs.judgement_set.citations import row_citations
from payload.programs.judgement_set.model import (
    FOOTNOTE,
    ROW_ID,
    CatalogueRow,
    Consequence,
    Crispness,
    HarnessRow,
    Inputs,
    Rung,
    Section,
)
from payload.programs.judgement_set.tables import HARNESS_COLUMNS, TITLES

if TYPE_CHECKING:
    from collections.abc import Iterable
    from enum import StrEnum

    from payload.programs.judgement_set.model import Carrier, JudgementSet, Row

TEMPLATES = Path(__file__).parent / "templates"
TEMPLATE = "viewer.html.j2"
# The viewer's file name beside docs/judgement-set.md, which links its footnote markers here.
VIEWER_PAGE = "judgement-set.html"

FLAG_MEANINGS: dict[StrEnum, str] = {
    Crispness.CRISP: "crisp",
    Crispness.TASTE: "taste",
    Consequence.WRONG_RESULTS: "wrong results",
    Consequence.MAINTAINABILITY: "maintainability only",
    Inputs.REPO: "in the repo",
    Inputs.OUTSIDE: "intent outside the code",
}
OFF_LADDER = "rung-off"

CODE = re.compile(r"`([^`]+)`")
BOLD = re.compile(r"\*\*(.+?)\*\*")
ITALIC = re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])")
LINKED = re.compile(rf"\[(?P<text>[^\]]+)\]\((?P<url>https://[^)\s]+)\)|{ROW_ID.pattern}")


@dataclass(frozen=True)
class Badge:
    """A rung as the page shows it: its label, and the class that colours it."""

    label: str
    css: str


@dataclass(frozen=True)
class CarrierView:
    """One carrier: its rung's badge and its text, the Review class first."""

    badge: Badge
    text: Markup


@dataclass(frozen=True)
class FootnoteView:
    """One citation of a row, and the anchor its markers link to."""

    anchor: str
    citation: Markup


@dataclass(frozen=True)
class CatalogueView:
    """A catalogue row as its table row and its opened detail."""

    id: str
    rule: Markup
    rule_line: Markup
    stormed: tuple[CarrierView, ...]
    legacy: tuple[CarrierView, ...]
    cases: str
    flags: tuple[tuple[str, str, Markup], ...]
    source: Markup
    footnotes: tuple[FootnoteView, ...]


@dataclass(frozen=True)
class HarnessView:
    """A harness row as its table row."""

    id: str
    judgement: Markup
    badge: Badge
    context: str
    note: Markup
    third: Markup
    grounding: Markup
    footnotes: tuple[FootnoteView, ...]
    cases: str


@dataclass(frozen=True)
class SectionView:
    """One section's table: its title, a harness table's two varying headings, and its rows."""

    key: str
    title: str
    statement: str
    third: str
    catalogue: tuple[CatalogueView, ...]
    harness: tuple[HarnessView, ...]


LEGEND = (
    (Badge("1", "rung-1"), "generated"),
    (Badge("2", "rung-2"), "Gate"),
    (Badge("3", "rung-3"), "script-fed judgement"),
    (Badge("4", "rung-4"), "prose or the human"),
    (Badge("off", OFF_LADDER), "outside the Ladder: not judged, superseded, program, free-form"),
)


def footnote_anchor(row_id: str, number: int | str) -> str:
    """Return the id of a row's footnote on the viewer page, where every marker links."""
    return f"{row_id}-fn-{number}"


class Inline:
    """Inline Markdown to HTML for one row, linking every row id it names.

    It marks up links, code, bold, italics and footnote markers, the forms the set's
    texts and citations use.
    """

    def __init__(self, row_id: str) -> None:
        """Hold the row whose footnotes the markers point to."""
        self.row_id = row_id

    def __call__(self, text: str) -> Markup:
        """Return `text` escaped, then marked up."""
        # Links and row ids in one pass, so a row id inside a link stays part of it; both before
        # the footnote links, which carry the row id in their href.
        html = LINKED.sub(self._link, str(escape(text)))
        html = CODE.sub(r"<code>\1</code>", html)
        html = BOLD.sub(r"<strong>\1</strong>", html)
        html = ITALIC.sub(r"<em>\1</em>", html)
        return Markup(FOOTNOTE.sub(self._footnote, html))  # noqa: S704 - escaped above

    @staticmethod
    def _link(match: re.Match[str]) -> str:
        if match["url"]:
            return f'<a href="{match["url"]}">{match["text"]}</a>'
        return f'<a href="#{match[0]}">{match[0]}</a>'

    def _footnote(self, marker: re.Match[str]) -> str:
        number = marker[1]
        return f'<sup><a href="#{footnote_anchor(self.row_id, number)}">{number}</a></sup>'


def badge(rung: Rung) -> Badge:
    """Return a rung's badge; the markers outside the Ladder share one muted colour."""
    css = f"rung-{rung}" if rung.value.isdigit() else OFF_LADDER
    return Badge(EMPTY if rung is Rung.NONE else rung.value, css)


def _carriers(carriers: Iterable[Carrier], inline: Inline) -> tuple[CarrierView, ...]:
    return tuple(
        CarrierView(
            badge(carrier.rung),
            inline(carrier_body(carrier)),
        )
        for carrier in carriers
    )


def _citations(judgement_set: JudgementSet, row: Row, inline: Inline) -> tuple[FootnoteView, ...]:
    return tuple(
        FootnoteView(footnote_anchor(row.id, number), inline(text))
        for number, text in enumerate(row_citations(judgement_set, row), 1)
    )


def catalogue_view(judgement_set: JudgementSet, row: CatalogueRow) -> CatalogueView:
    """Return a catalogue row's view, its source quotes and citations marked up."""
    inline = Inline(row.id)
    notes = dict(row.flags.notes)
    flags = (
        ("Crisp", "crisp", row.flags.crisp),
        ("Consequence", "consequence", row.flags.consequence),
        ("Inputs", "inputs", row.flags.inputs),
    )
    return CatalogueView(
        id=row.id,
        rule=inline(row.rule),
        rule_line=inline(rule_line_cell(row)),
        stormed=_carriers(row.stormed.carriers, inline),
        legacy=_carriers(row.legacy.carriers, inline),
        cases=catalogue_cases_cell(row),
        flags=tuple(
            (label, f"{value}: {FLAG_MEANINGS[value]}", inline(notes.get(name, "")))
            for label, name, value in flags
        ),
        source=inline(row.source),
        footnotes=_citations(judgement_set, row, inline),
    )


def harness_view(judgement_set: JudgementSet, row: HarnessRow) -> HarnessView:
    """Return a harness row's view; its third column is where it runs, or who judges it."""
    inline = Inline(row.id)
    third = HARNESS_COLUMNS[row.section].third_cell(row)
    return HarnessView(
        id=row.id,
        judgement=inline(row.judgement),
        badge=badge(row.rung),
        context=CONTEXT_LABELS[row.context] if row.context else "",
        note=inline(row.rung_note),
        third=inline(third),
        grounding=inline(row.grounding),
        footnotes=_citations(judgement_set, row, inline),
        cases=cases_cell(row.cases),
    )


def section_view(judgement_set: JudgementSet, section: Section) -> SectionView:
    """Return one section's table view, its rows in the data file's order."""
    rows = judgement_set.in_section(section)
    columns = HARNESS_COLUMNS.get(section)
    return SectionView(
        key=section.value,
        title=TITLES[section],
        statement=columns.statement if columns else "",
        third=columns.third if columns else "",
        catalogue=tuple(
            catalogue_view(judgement_set, r) for r in rows if isinstance(r, CatalogueRow)
        ),
        harness=tuple(harness_view(judgement_set, r) for r in rows if isinstance(r, HarnessRow)),
    )


def render_viewer(judgement_set: JudgementSet) -> str:
    """Return the viewer page for the whole set."""
    templates = Environment(
        loader=FileSystemLoader(TEMPLATES),
        undefined=StrictUndefined,
        autoescape=True,
        keep_trailing_newline=True,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    sections = tuple(section_view(judgement_set, section) for section in Section)
    return templates.get_template(TEMPLATE).render(
        sections=sections,
        catalogue_count=sum(len(section.catalogue) for section in sections),
        harness_count=sum(len(section.harness) for section in sections),
        legend=LEGEND,
    )
