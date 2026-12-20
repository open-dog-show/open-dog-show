"""The judgement set's tables: each section's title, column headings and a row's cells.

The Markdown tables and the viewer both lay a section out from here, so the two
show the same columns under the same headings.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.judgement_set.cells import (
    cases_cell,
    catalogue_cases_cell,
    judged_by_cell,
    placement_cell,
    rule_line_cell,
    rung_cell,
    where_cell,
)
from payload.programs.judgement_set.model import CatalogueRow, Section

if TYPE_CHECKING:
    from collections.abc import Callable

    from payload.programs.judgement_set.model import HarnessRow, Row

TITLES = {
    Section.DDD: "1.1 DDD",
    Section.ARCHITECTURE: "1.2 Architecture",
    Section.CODE: "1.3 Code",
    Section.REFACTORING: "1.4 Refactoring",
    Section.REVIEW: "1.5 Review literature",
    Section.GATES: "2. Harness-owned Gates and signals",
    Section.CHARTING: "3.1 Effort to Feature ticket",
    Section.STORM: "3.2 Design storm and Spec",
    Section.TRANSLATION: "3.3 Translation",
    Section.FILL: "3.5 Logic fill-in and the verification loop",
    Section.TICKET_REVIEW: "3.6 Ticket review",
    Section.CLOSE: "3.7 Integration, Spec close and Feature review",
    Section.SELF: "3.8 Scoreboard, self-improvement and install",
}
CATALOGUE_HEADINGS = ("Id", "Rule", "Rule line", "Stormed context", "Legacy context", "Cases")


@dataclass(frozen=True)
class HarnessColumns:
    """A harness section's two varying columns: what its rows state, and where or by whom."""

    statement: str
    third: str
    third_cell: Callable[[HarnessRow], str]

    def headings(self) -> tuple[str, ...]:
        """Return the section's column headings."""
        return ("Id", self.statement, "Rung", self.third, "Grounding", "Cases")

    def cells(self, row: HarnessRow) -> tuple[str, ...]:
        """Return a row's cells under these headings, as inline Markdown."""
        return (
            row.id,
            row.judgement,
            rung_cell(row),
            self.third_cell(row),
            row.grounding,
            cases_cell(row.cases),
        )


GATES = HarnessColumns("Check", "Where it runs", where_cell)
STEPS = HarnessColumns("Judgement", "Judge", judged_by_cell)
HARNESS_COLUMNS = {
    Section.GATES: GATES,
    Section.CHARTING: STEPS,
    Section.STORM: STEPS,
    Section.TRANSLATION: HarnessColumns("Hole or check", "Judge", judged_by_cell),
    Section.FILL: STEPS,
    Section.TICKET_REVIEW: STEPS,
    Section.CLOSE: STEPS,
    Section.SELF: STEPS,
}
CATALOGUE_SECTIONS = tuple(section for section in Section if section not in HARNESS_COLUMNS)


def headings(section: Section) -> tuple[str, ...]:
    """Return a section's column headings: the catalogue's, or its harness columns'."""
    columns = HARNESS_COLUMNS.get(section)
    return columns.headings() if columns else CATALOGUE_HEADINGS


def row_cells(row: Row) -> tuple[str, ...]:
    """Return a row's cells under its section's headings, as inline Markdown."""
    if isinstance(row, CatalogueRow):
        return (
            row.id,
            row.rule,
            rule_line_cell(row),
            placement_cell(row.stormed),
            placement_cell(row.legacy),
            catalogue_cases_cell(row),
        )
    return HARNESS_COLUMNS[row.section].cells(row)
