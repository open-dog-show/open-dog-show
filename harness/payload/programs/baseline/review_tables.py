"""The review tables of a v1 pull request's body (ADR-0034): its Ticket review's findings.

A review table is a Markdown table whose header names a Finding and a
Resolution. A row's resolution is the text its cell opens with: its bold
text, or else its text up to a dash, lower-cased. A resolution is a
Disposition, an operational label and not a verdict, so it is read no finer
than fixed or not: one opening with `fixed` is fixed, any other is not fixed,
and a row resolved `no findings` is an axis that found none, so no finding. A
`|` inside a code span, or escaped, stays in its cell. A body with no such
table has no findings to count, which the v1 record reads as `unknown`, never
zero.
"""

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator

ROW = re.compile(r"\s*\|(.*)\|\s*")
SEPARATOR = re.compile(r"\s*:?-{3,}:?\s*")
BOLD = re.compile(r"\*\*(.+?)\*\*")
# A dash between spaces: an em dash, an en dash or a hyphen, written by their code points.
DASH = re.compile(r"\s+[\u2014\u2013-]\s+")
FINDING, RESOLUTION = "finding", "resolution"
FIXED, NOT_FIXED, NO_FINDINGS = "fixed", "not fixed", "no findings"
# A table's header row and its separator row, before the first row of findings.
HEAD = 2
TICK, ESCAPE, PIPE = "`", "\\", "|"


def findings(body: str) -> dict[str, int] | None:
    """Return the review tables' findings, how many fixed and how many not; None with no table."""
    tables = list(review_tables(body))
    if not tables:
        return None
    resolved = [row for table in tables for row in table if row != NO_FINDINGS]
    fixed = sum(1 for row in resolved if row.startswith(FIXED))
    return {FIXED: fixed, NOT_FIXED: len(resolved) - fixed}


def review_tables(body: str) -> Iterator[list[str]]:
    """Yield each review table of the body as the resolution of each of its rows."""
    rows: list[list[str]] = []
    for line in [*body.splitlines(), ""]:
        matched = ROW.fullmatch(line)
        if matched is not None:
            rows.append(cells(matched.group(1)))
            continue
        table = _resolutions(rows)
        if table is not None:
            yield table
        rows = []


def cells(inner: str) -> list[str]:
    """Return a row's cells, split at each `|` outside a code span and not escaped, stripped."""
    found: list[str] = []
    current: list[str] = []
    in_code = escaped = False
    for char in inner:
        if char == PIPE and not in_code and not escaped:
            found.append("".join(current).strip())
            current = []
        else:
            current.append(char)
        in_code = in_code != (char == TICK and not escaped)
        escaped = char == ESCAPE and not escaped
    return [*found, "".join(current).strip()]


def resolution(cell: str) -> str:
    """Return the resolution a cell opens with: its bold text, or its text up to a dash."""
    bold = BOLD.search(cell)
    named = bold.group(1) if bold is not None else DASH.split(cell, maxsplit=1)[0]
    return named.strip(" .:").lower() or "none"


def _resolutions(rows: list[list[str]]) -> list[str] | None:
    if len(rows) < HEAD or not all(SEPARATOR.fullmatch(cell) for cell in rows[1]):
        return None
    header = [cell.lower() for cell in rows[0]]
    if FINDING not in header or RESOLUTION not in header:
        return None
    column = header.index(RESOLUTION)
    return [resolution(row[column]) for row in rows[HEAD:] if len(row) > column]
