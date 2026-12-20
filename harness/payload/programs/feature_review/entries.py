"""The Effort ticket's proposed Feature entries and its Deferred list (ADR-0041, ADR-0044).

An accepted capability, from a storm or a Feature review, waits on the
Effort ticket as a proposed Feature entry, one numbered line, E1 on, under
`## Proposed Feature entries`: its capability, the impact it serves, its
context and who raised it. A Feature review decides it once, against the
Slice budget: built now, which leaves it marked built for the Feature cut's
`/grill-with-docs` route; deferred past the budget, which moves it under
`## Deferred`, the list the next effort's charting reads; or struck, which
leaves it struck through with its reason. The Feature cut writes the two
sections empty; every entry is written and decided here, so the Review sheet
reads the lines in one format.
"""

import re
from dataclasses import dataclass, replace
from enum import StrEnum

from payload.programs.fit_check.map_body import section_or_empty

PROPOSED = "## Proposed Feature entries"
DEFERRED = "## Deferred"
APPETITE = "## Appetite"
NONE_YET = "None yet."
DECIDED_AS = " — "


class Decision(StrEnum):
    """What a Feature review decides of a proposed Feature entry, once."""

    BUILT = "built"
    DEFERRED = "deferred"
    STRUCK = "struck"


ENTRY = re.compile(
    r"- (?P<struck>~~)?\*\*E(?P<number>\d+)\*\* (?P<capability>.+?) \(impact: (?P<impact>.*?); "
    r"context: (?P<context>.*?); raised by (?P<raised_by>.*?)\)(?:~~)?"
    rf"(?:{DECIDED_AS}(?P<decision>{'|'.join(Decision)}): (?P<reason>.*))?"
)


class EntryError(Exception):
    """The Effort ticket cannot take the write: no such section or entry, or one decided already."""


@dataclass(frozen=True)
class NewEntry:
    """A capability accepted onto the Effort ticket: its line, impact, context and raiser."""

    capability: str
    impact: str
    context: str
    raised_by: str


@dataclass(frozen=True)
class Ruling:
    """A Feature review's decision of one entry, by its number, with its reason."""

    entry: int
    decision: Decision
    reason: str


@dataclass(frozen=True)
class Entry:
    """A proposed Feature entry as the Effort ticket holds it; `decision` None while it is open."""

    number: int
    capability: str
    impact: str
    context: str
    raised_by: str
    decision: Decision | None = None
    reason: str = ""

    @property
    def described(self) -> str:
        """Return the capability with its impact, context and raiser, as its line holds it."""
        return (
            f"{self.capability} (impact: {self.impact}; context: {self.context}; "
            f"raised by {self.raised_by})"
        )


def appetite(body: str) -> str:
    """Return the Effort ticket's appetite, its Appetite section's text, empty when it has none."""
    return section_or_empty(body.replace("\r\n", "\n"), APPETITE)


def entries(body: str) -> tuple[Entry, ...]:
    """Return every entry the Effort ticket holds: the proposed list's, then the Deferred list's."""
    lines = _lines(body)
    return tuple(
        entry
        for heading in (PROPOSED, DEFERRED)
        for entry in _parsed(lines, _bounds(lines, heading))
    )


def open_entries(body: str) -> tuple[Entry, ...]:
    """Return the entries no Feature review has decided yet, in their order."""
    return tuple(entry for entry in entries(body) if entry.decision is None)


def has_proposed_list(body: str) -> bool:
    """Whether the body holds a proposed Feature entries list, as an Effort ticket's does."""
    return _bounds(_lines(body), PROPOSED) is not None


def proposed(body: str, new: NewEntry) -> tuple[str, Entry]:
    """Return the body with `new` numbered after every entry it holds, and the entry as written.

    Raises:
        EntryError: the body has no proposed list.
    """
    number = max((entry.number for entry in entries(body)), default=0) + 1
    entry = Entry(number, new.capability, new.impact, new.context, new.raised_by)
    return _joined(_appended(_lines(body), PROPOSED, _line(entry))), entry


def decided(body: str, ruling: Ruling) -> str:
    """Return the body with the ruled entry decided: marked built, moved to Deferred, or struck.

    Raises:
        EntryError: the body holds no such entry, or it is already decided.
    """
    lines = _lines(body)
    at, entry = _find(lines, ruling.entry)
    if entry.decision is not None:
        msg = f"E{ruling.entry} is already decided: {entry.decision}"
        raise EntryError(msg)
    written = _line(replace(entry, decision=ruling.decision, reason=ruling.reason))
    if ruling.decision is not Decision.DEFERRED:
        return _joined([*lines[:at], written, *lines[at + 1 :]])
    without = _none_yet_if_empty([*lines[:at], *lines[at + 1 :]], PROPOSED)
    return _joined(_appended(without, DEFERRED, written))


def _line(entry: Entry) -> str:
    text = f"**E{entry.number}** {entry.described}"
    if entry.decision is Decision.STRUCK:
        text = f"~~{text}~~"
    decided_as = "" if entry.decision is None else f"{DECIDED_AS}{entry.decision}: {entry.reason}"
    return f"- {text}{decided_as}"


def _parsed(lines: list[str], bounds: tuple[int, int] | None) -> tuple[Entry, ...]:
    if bounds is None:
        return ()
    return tuple(
        _entry(matched)
        for line in lines[bounds[0] : bounds[1]]
        if (matched := ENTRY.fullmatch(line.strip())) is not None
    )


def _entry(matched: re.Match[str]) -> Entry:
    decision = matched["decision"]
    return Entry(
        int(matched["number"]),
        matched["capability"],
        matched["impact"],
        matched["context"],
        matched["raised_by"],
        None if decision is None else Decision(decision),
        matched["reason"] or "",
    )


def _find(lines: list[str], number: int) -> tuple[int, Entry]:
    for heading in (PROPOSED, DEFERRED):
        bounds = _bounds(lines, heading)
        for at in range(*bounds) if bounds else ():
            matched = ENTRY.fullmatch(lines[at].strip())
            if matched is not None and int(matched["number"]) == number:
                return at, _entry(matched)
    msg = f"the Effort ticket holds no entry E{number}"
    raise EntryError(msg)


def _appended(lines: list[str], heading: str, line: str) -> list[str]:
    """Return new lines with `line` last in the section's list, its None yet placeholder dropped."""
    bounds = _bounds(lines, heading)
    if bounds is None:
        msg = f"the Effort ticket has no {heading} section"
        raise EntryError(msg)
    start, end = bounds
    kept = [at for at in range(start, end) if lines[at].strip() not in ("", NONE_YET)]
    if kept:
        return [*lines[: kept[-1] + 1], line, *lines[kept[-1] + 1 :]]
    return [*lines[:start], *_spaced(line, followed=end < len(lines)), *lines[end:]]


def _none_yet_if_empty(lines: list[str], heading: str) -> list[str]:
    """Return new lines with the section reading None yet again when it holds no line."""
    bounds = _bounds(lines, heading)
    if bounds is None or any(lines[at].strip() for at in range(*bounds)):
        return lines
    start, end = bounds
    return [*lines[:start], *_spaced(NONE_YET, followed=end < len(lines)), *lines[end:]]


def _spaced(line: str, *, followed: bool) -> list[str]:
    return ["", line, ""] if followed else ["", line]


def _bounds(lines: list[str], heading: str) -> tuple[int, int] | None:
    """Return the section's lines below its heading, to the next heading or a line outside lists."""
    if heading not in lines:
        return None
    start = lines.index(heading) + 1
    end = start
    while end < len(lines) and not lines[end].startswith("## "):
        end += 1
    while end > start and lines[end - 1].strip() and not _in_list(lines[end - 1]):
        end -= 1
    return start, end


def _in_list(line: str) -> bool:
    return line.startswith("- ") or line.strip() == NONE_YET


def _lines(body: str) -> list[str]:
    return body.replace("\r\n", "\n").rstrip("\n").split("\n")


def _joined(lines: list[str]) -> str:
    return "\n".join(lines) + "\n"
