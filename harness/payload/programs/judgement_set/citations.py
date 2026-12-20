"""A footnote as a reader cites it, formatted as inline Markdown from its work.

The data file holds each work once and each footnote as its work's key and a
place in it; the renderings format the citation here, so every footnote of a
work names it the same way.
"""

from typing import TYPE_CHECKING

from payload.programs.judgement_set.model import ChapterCitation, Quotation, WholeWork

if TYPE_CHECKING:
    from payload.programs.judgement_set.model import Footnote, JudgementSet, Page, Row, Work


def work_label(work: Work) -> str:
    """Return a work as `Author, *Title*, 2nd ed. (year)`, its title linked when it has a URL."""
    title = f"[*{work.title}*]({work.url})" if work.url else f"*{work.title}*"
    edition = f", {work.edition} ed." if work.edition else ""
    return f"{work.author}, {title}{edition} ({work.year})"


def _page(page: Page | None) -> str:
    if page is None:
        return ""
    return f", {'PDF ' if page.pdf else ''}p. {page.number}"


def citation(footnote: Footnote, work: Work) -> str:
    """Return a footnote as its work, then the page and quote, the chapter, or nothing more."""
    label = work_label(work)
    match footnote:
        case Quotation(quote=quote, page=page):
            return f'{label}{_page(page)}. "{quote}"'
        case ChapterCitation(chapter=chapter, pages=pages):
            return f"{label}, {chapter}, pp. {pages}."
        case WholeWork():
            return f"{label}."


def row_citations(judgement_set: JudgementSet, row: Row) -> tuple[str, ...]:
    """Return a row's footnotes as citations, in marker order."""
    return tuple(
        citation(footnote, judgement_set.work(footnote.work)) for footnote in row.footnotes
    )
