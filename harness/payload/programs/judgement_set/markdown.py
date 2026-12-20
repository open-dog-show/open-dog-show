"""The judgement set's Markdown tables, spliced into the prose of `docs/judgement-set.md`.

The prose around each table is written by hand; every table sits between a pair
of markers naming its section, and only what lies between them is generated. A
table shows no citation: a footnote marker links to the citation on the viewer
page beside the document, so the document carries no footnote of a row.
"""

import re
from typing import TYPE_CHECKING

from payload.programs.judgement_set.model import FOOTNOTE, Section
from payload.programs.judgement_set.tables import CATALOGUE_SECTIONS, TITLES, headings, row_cells
from payload.programs.judgement_set.viewer import VIEWER_PAGE, footnote_anchor

if TYPE_CHECKING:
    from payload.programs.judgement_set.model import JudgementSet

START = re.compile(r"<!-- generated: judgement-set (?P<section>[a-z-]+) -->\n")
END = "<!-- end generated: judgement-set -->"


class MarkerError(Exception):
    """A table's markers are missing, unknown, unclosed or repeated; the message names which."""


def _markdown_cell(text: str, row_id: str) -> str:
    linked = FOOTNOTE.sub(
        lambda marker: (
            f"[<sup>{marker[1]}</sup>]({VIEWER_PAGE}#{footnote_anchor(row_id, marker[1])})"
        ),
        text,
    )
    return linked.replace("|", r"\|")


def _line(cells: tuple[str, ...]) -> str:
    return "| " + " | ".join(cells) + " |"


def section_table(judgement_set: JudgementSet, section: Section) -> str:
    """Return one section's table as Markdown, a row per line, each footnote linked."""
    columns = headings(section)
    lines = [_line(columns), "|" + "---|" * len(columns)]
    for row in judgement_set.in_section(section):
        lines.append(_line(tuple(_markdown_cell(cell, row.id) for cell in row_cells(row))))
    return "\n".join(lines)


def _section(name: str) -> Section:
    try:
        return Section(name)
    except ValueError as unknown:
        msg = f"a marker names {name!r}, which is no section of the judgement set"
        raise MarkerError(msg) from unknown


def _end(document: str, after: int, section: Section) -> int:
    end = document.find(END, after)
    following = START.search(document, after)
    if end < 0 or (following and following.start() < end):
        msg = f"the table marker for {section} is not closed before the next one"
        raise MarkerError(msg)
    return end


def splice_tables(document: str, judgement_set: JudgementSet) -> str:
    """Return `document` with every marked table regenerated.

    Raise unless each section of the set has exactly one closed pair of markers.
    """
    parts: list[str] = []
    seen: list[Section] = []
    position = 0
    for start in START.finditer(document):
        section = _section(start["section"])
        end = _end(document, start.end(), section)
        table = section_table(judgement_set, section)
        parts.extend((document[position : start.end()], table, "\n"))
        seen.append(section)
        position = end
    parts.append(document[position:])
    _check_sections(seen)
    return "".join(parts)


def _check_sections(seen: list[Section]) -> None:
    missing = [str(section) for section in Section if section not in seen]
    repeated = sorted({str(section) for section in seen if seen.count(section) > 1})
    if missing or repeated:
        msg = f"table markers missing for {missing}, repeated for {repeated}"
        raise MarkerError(msg)


def _heading_before(document: str, position: int) -> str:
    headings = [line for line in document[:position].splitlines() if line.startswith("#")]
    return headings[-1].lstrip("#").strip() if headings else ""


def _expected_heading(judgement_set: JudgementSet, section: Section) -> str:
    if section in CATALOGUE_SECTIONS:
        return f"{TITLES[section]} ({len(judgement_set.in_section(section))})"
    return TITLES[section]


def heading_mismatches(document: str, judgement_set: JudgementSet) -> tuple[str, ...]:
    """Return each hand-written heading that disagrees with the set.

    A table sits under its section's title, a catalogue table's ending in its row count,
    and the catalogue's own heading gives the catalogue's size.
    """
    problems = []
    for start in START.finditer(document):
        section = _section(start["section"])
        heading = _heading_before(document, start.start())
        expected = _expected_heading(judgement_set, section)
        if heading != expected:
            problems.append(f"the {section} table sits under {heading!r}, not {expected!r}")
    size = sum(len(judgement_set.in_section(section)) for section in CATALOGUE_SECTIONS)
    catalogue = f"## 1. The catalogue's {size} rules"
    if catalogue not in document.splitlines():
        problems.append(f"no heading reads {catalogue!r}")
    return tuple(problems)
