"""A row's table cells as inline Markdown, shared by the Markdown tables and the viewer.

An empty cell is a dash, as the set has always written one.
"""

from typing import TYPE_CHECKING

from payload.programs.judgement_set.model import CatalogueRow, ContextKind, HarnessRow, Rung

if TYPE_CHECKING:
    from collections.abc import Iterable

    from payload.programs.judgement_set.model import Carrier, CaseKind, Placement

EMPTY = "\N{EN DASH}"
PUNCTUATION = frozenset(";:,")
CONTEXT_LABELS = {
    ContextKind.STORMED: "stormed",
    ContextKind.LEGACY: "Legacy",
    ContextKind.BOTH: "both",
}


def _joined(parts: Iterable[str], separator: str) -> str:
    return separator.join(parts) or EMPTY


def carrier_body(carrier: Carrier) -> str:
    """Return a carrier's Review class and text, without a space before leading punctuation.

    A text opening with punctuation reads on from the class: `compliance; the call is ...`.
    """
    review_class = carrier.review_class or ""
    if review_class and carrier.text[:1] in PUNCTUATION:
        return review_class + carrier.text
    return " ".join(part for part in (review_class, carrier.text) if part)


def carrier_cell(carrier: Carrier) -> str:
    """Return one carrier as `**rung** body`; a carrier with no rung leads with a dash."""
    lead = EMPTY if carrier.rung is Rung.NONE else f"**{carrier.rung}**"
    return " ".join(part for part in (lead, carrier_body(carrier)) if part)


def placement_cell(placement: Placement) -> str:
    """Return a context kind's carriers, one per aspect of the rule, joined by semicolons."""
    return "; ".join(carrier_cell(carrier) for carrier in placement.carriers)


def cases_cell(cases: Iterable[CaseKind]) -> str:
    """Return the case kinds joined by commas, or a dash when nothing exercises the row."""
    return _joined(cases, ", ")


def catalogue_cases_cell(row: CatalogueRow) -> str:
    """Return a catalogue row's cases as `stormed · Legacy`."""
    return f"{cases_cell(row.stormed.cases)} · {cases_cell(row.legacy.cases)}"


def rule_line_cell(row: CatalogueRow) -> str:
    """Return a row's Rule line as `**form**, scope: sentence`, or a dash when it has none.

    The form is Gate for a line with a fix and review for one without; the
    sentence is the line as its rule file reads it.
    """
    line = row.rule_line
    if line is None:
        return EMPTY
    form = "Gate" if line.fix else "review"
    return f"**{form}**, {line.scope}: {line.sentence()}"


def rung_cell(row: HarnessRow) -> str:
    """Return a harness row's rung, its context kind after a comma, its note in brackets."""
    cell = str(row.rung)
    if row.context:
        cell += f", {CONTEXT_LABELS[row.context]}"
    if row.rung_note:
        cell += f" ({row.rung_note})"
    return cell


def where_cell(row: HarnessRow) -> str:
    """Return where a harness row runs, joined by semicolons."""
    return _joined(row.where, "; ")


def judged_by_cell(row: HarnessRow) -> str:
    """Return who judges a harness row, or a dash."""
    return row.judged_by or EMPTY
