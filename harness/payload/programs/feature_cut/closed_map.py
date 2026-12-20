"""The closed map as the Feature cut reads it: the Effort brief, and Decisions so far by line.

The forked `/wayfinder` leaves its output on the map: the brief's Why, Who,
What, Appetite and Givens, the Out of scope section, and the Decisions-so-far
index, each line `- [<ticket>](<link>): <gist>. Grounding: <source,
prototype or say-so>[; still to check: <the check>]`, or a Fit check line.
The cut reads only these, never the ticket threads. A capability's
`Decisions:` sub-line names the tickets that shaped it, by link or `(#n)`,
and its Fit check rulings: a ticket entry is matched to the Decisions-so-far
line that links the same issue or bears the same title, and a Fit check
entry to each Fit check line that names the capability. A line whose
Decisions name no ticket is one no decision kept: the Fit check's ruling on
its boundary keeps no capability.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol

from payload.programs.fit_check.map_body import (
    DECISIONS_SO_FAR,
    NONE_YET,
    capability_lines,
    section,
    section_or_empty,
)

if TYPE_CHECKING:
    from payload.programs.fit_check.map_body import CapabilityLine
    from payload.programs.github import Issue

WHY, WHO, APPETITE, GIVENS = "### Why", "### Who", "### Appetite", "### Givens"
OUT_OF_SCOPE = "## Out of scope"
LINK = re.compile(r"\[(?P<title>[^\]]+)\]\((?P<url>[^)\s]+)\)")
ISSUE_URL = re.compile(r"/issues/(?P<number>\d+)$")
NUMBER = re.compile(r"#(?P<number>\d+)\b")
GROUNDING = re.compile(
    r"Grounding: (?P<grounding>source|prototype|say-so)"
    r"(?:; still to check: (?P<check>.+?))?\.?\s*$",
    re.IGNORECASE,
)
FIT_CHECK_ENTRY = "Fit check"
# A Fit check line names a capability whole between these, as the Fit check's labels join them.
NAME_BEFORE, NAME_AFTER = "(?:: |; |, | and |keyed by )", "(?: keyed |, | and | fits| goes to )"


class Grounding(StrEnum):
    """What a Decisions-so-far line rests on, as the line's Grounding tag names it."""

    SOURCE = "source"
    PROTOTYPE = "prototype"
    SAY_SO = "say-so"


@dataclass(frozen=True)
class DecisionLine:
    """One Decisions-so-far line: its text, what it refers to, its Grounding and its check.

    `refs` holds the issue it links, as `#<number>`, and its title, cased down;
    `grounding` is None on a line that names none, `still_to_check` empty
    where no check is left to run.
    """

    text: str
    refs: frozenset[str]
    grounding: Grounding | None
    still_to_check: str

    @property
    def fit_check(self) -> bool:
        """Whether this is a Fit check line, of either stage."""
        return self.text.startswith(FIT_CHECK_ENTRY)


@dataclass(frozen=True)
class Brief:
    """The brief's sections the tickets carry forward, each as written, comments dropped."""

    why: str
    who: str
    appetite: str
    givens: str
    out_of_scope: str


class Planned(Protocol):
    """What the cut writes a Feature ticket from: a closed map, or one `/grill-with-docs` thread."""

    @property
    def brief(self) -> Brief:
        """Return the brief: its Why, Who, Appetite, Givens and Out of scope."""
        ...

    @property
    def lines(self) -> tuple[CapabilityLine, ...]:
        """Return the What list's capability lines, in list order."""
        ...

    @property
    def decisions(self) -> tuple[DecisionLine, ...]:
        """Return the Decisions-so-far lines, in their order."""
        ...

    def shaping(self, line: CapabilityLine) -> tuple[DecisionLine, ...]:
        """Return the Decisions-so-far lines that shaped the capability line, in their order."""
        ...


@dataclass(frozen=True)
class ClosedMap:
    """The closed map: its issue, its brief, its capability lines, and its Decisions so far."""

    issue: Issue
    brief: Brief
    lines: tuple[CapabilityLine, ...]
    decisions: tuple[DecisionLine, ...]

    @property
    def fit_check_lines(self) -> tuple[str, ...]:
        """Return every Fit check line under Decisions so far, as the map writes it."""
        return tuple(f"- {line.text}" for line in self.decisions if line.fit_check)

    def shaping(self, line: CapabilityLine) -> tuple[DecisionLine, ...]:
        """Return the Decisions-so-far lines that shaped the capability line, in map order."""
        entries = _entries(line.decisions)
        refs = frozenset(ref for entry in entries for ref in _entry_refs(entry))
        ruled = any(entry.startswith(FIT_CHECK_ENTRY) for entry in entries)
        named = re.compile(f"{NAME_BEFORE}{re.escape(line.name)}{NAME_AFTER}")
        return tuple(
            decision
            for decision in self.decisions
            if (decision.refs & refs)
            or (ruled and decision.fit_check and named.search(decision.text) is not None)
        )


def read_closed_map(issue: Issue) -> ClosedMap:
    """Read the closed map's issue, or raise `MapBodyError` naming the part its body lacks."""
    body = issue.body
    return ClosedMap(issue, read_brief(body), capability_lines(body), read_decisions(body))


def read_brief(body: str) -> Brief:
    """Read the brief's sections, or raise `MapBodyError` when the body has no Why or no Who."""
    return Brief(
        section(body, WHY),
        section(body, WHO),
        section_or_empty(body, APPETITE),
        section_or_empty(body, GIVENS),
        section_or_empty(body, OUT_OF_SCOPE),
    )


def read_decisions(body: str) -> tuple[DecisionLine, ...]:
    """Read each Decisions-so-far line, or raise `MapBodyError` when the body has none."""
    listed = section(body, DECISIONS_SO_FAR).split("\n")
    return tuple(_decision(line[2:]) for line in listed if line.startswith("- "))


def kept(line: CapabilityLine) -> bool:
    """Whether a decision of the map kept the line: its Decisions name more than a ruling."""
    return any(not entry.startswith(FIT_CHECK_ENTRY) for entry in _entries(line.decisions))


def _entries(decisions: str) -> tuple[str, ...]:
    """Return what a Decisions sub-line names, entry by entry; none for one that names none yet."""
    if NONE_YET.match(decisions.strip()):
        return ()
    return tuple(entry.strip() for entry in decisions.split(";") if entry.strip())


def _entry_refs(entry: str) -> frozenset[str]:
    """Return what a Decisions entry refers to: each issue it links or numbers, each title."""
    refs = {_title(found.group("title")) for found in LINK.finditer(entry)}
    refs.update(_number(found.group("url")) for found in LINK.finditer(entry))
    refs.update(f"#{found.group('number')}" for found in NUMBER.finditer(entry))
    if not refs and not entry.startswith(FIT_CHECK_ENTRY):
        refs.add(_title(entry))
    return frozenset(ref for ref in refs if ref)


def _decision(text: str) -> DecisionLine:
    """Read a Decisions-so-far line: the ticket its leading link names, its Grounding, its check."""
    refs: set[str] = set()
    leading = LINK.match(text)
    if leading:
        refs.update({_title(leading.group("title")), _number(leading.group("url"))})
    grounded = GROUNDING.search(text)
    grounding = Grounding(grounded.group("grounding").lower()) if grounded else None
    check = (grounded.group("check") or "").strip() if grounded else ""
    return DecisionLine(text, frozenset(ref for ref in refs if ref), grounding, check)


def _title(title: str) -> str:
    return f"title:{title.strip().casefold()}"


def _number(url: str) -> str:
    found = ISSUE_URL.search(url)
    return f"#{found.group('number')}" if found else ""
