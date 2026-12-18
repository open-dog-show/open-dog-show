"""The Evidence report's four typed fields the agent fills (ADR-0032, ADR-0034, ADR-0036).

The agent writes them under four fixed headings, the same section that rides
in the pull request's body, into `FIELDS` at the context's home, a file git
ignores; CI copies the body's section there before it runs the Gate runner.
*What changed* is one free paragraph; *Intentionally untouched* a list of paths,
each with a reason; *Memory* a Hole over the fixed list of artefacts a future
session reads, each marked updated in this diff or confirmed unchanged; and
*Deviations* each instruction the agent could not follow as written. `none` is
a value of the untouched and Deviations fields; an empty field is a problem, as
is a field the reader cannot type, which HAR-GATE-EVFIELDS reports.
"""

import re
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

RUNNER_FOLDER = ".gate-runner"
FIELDS = f"{RUNNER_FOLDER}/evidence-fields.md"
WHAT_CHANGED = "What changed"
UNTOUCHED = "Intentionally untouched"
MEMORY = "Memory"
DEVIATIONS = "Deviations"
HEADINGS = (WHAT_CHANGED, UNTOUCHED, MEMORY, DEVIATIONS)
NONE = "none"
_HEADING = re.compile(r"^## +(.+?) *$", re.MULTILINE)
_ITEM = re.compile(r"^[-*] +(.*)$")
_UNTOUCHED_ITEM = re.compile(r"^[-*] +`?([^`\s][^`]*?)`?: +(\S.*)$")
_MEMORY_ITEM = re.compile(r"^[-*] +(.+?): +(.+?) *$")


class Mark(StrEnum):
    """The two options of the memory Hole for one artefact."""

    UPDATED = "updated"
    UNCHANGED = "confirmed unchanged"


class ProblemKind(StrEnum):
    """How a field fails: its heading absent, nothing under it, or text it cannot be typed from."""

    MISSING = "missing"
    EMPTY = "empty"
    MALFORMED = "malformed"


@dataclass(frozen=True)
class Artefact:
    """A memory artefact by name, and where it lives at the context's home; `/` ends a folder."""

    name: str
    location: str


MEMORY_ARTEFACTS = (
    Artefact("CONTEXT.md", "CONTEXT.md"),
    Artefact("ADRs", "docs/adr/"),
    Artefact("rule files", ".claude/rules/"),
    Artefact("Context model", "context-model/"),
    Artefact("Code model", "code-model/"),
)


@dataclass(frozen=True)
class Untouched:
    """A path the agent left untouched on purpose, relative to the context's home, and why."""

    path: str
    reason: str


@dataclass(frozen=True)
class MemoryMark:
    """One memory artefact and the mark the agent gave it."""

    artefact: Artefact
    mark: Mark


@dataclass(frozen=True)
class Problem:
    """One field that is missing, empty or malformed, and what the reader found."""

    field: str
    kind: ProblemKind
    detail: str


@dataclass(frozen=True)
class AgentFields:
    """The four fields as typed, each one's text as written, and every problem found in them."""

    sections: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    what_changed: str = ""
    untouched: tuple[Untouched, ...] = ()
    memory: tuple[MemoryMark, ...] = ()
    deviations: tuple[str, ...] = ()
    problems: tuple[Problem, ...] = ()


def sections_of(text: str) -> dict[str, str]:
    """Return the text under each `## ` heading of `text`, stripped, by heading."""
    text = text.replace("\r\n", "\n")
    found = list(_HEADING.finditer(text))
    ends = [match.start() for match in found[1:]] + [len(text)] if found else []
    return {
        match.group(1): text[match.end() : end].strip()
        for match, end in zip(found, ends, strict=True)
    }


def read_fields(text: str | None) -> AgentFields:
    """Return the agent's fields read from the fields file's text; `text` None means no file."""
    if text is None:
        return AgentFields(
            problems=tuple(Problem(h, ProblemKind.MISSING, "no fields file") for h in HEADINGS)
        )
    sections = sections_of(text)
    untouched, untouched_problems = _untouched(sections.get(UNTOUCHED, ""))
    memory, memory_problems = _memory(sections.get(MEMORY, ""))
    problems = [
        *_presence(sections),
        *(untouched_problems if sections.get(UNTOUCHED) else []),
        *(memory_problems if sections.get(MEMORY) else []),
    ]
    return AgentFields(
        sections=MappingProxyType({h: sections[h] for h in HEADINGS if h in sections}),
        what_changed=sections.get(WHAT_CHANGED, ""),
        untouched=untouched,
        memory=memory,
        deviations=_deviations(sections.get(DEVIATIONS, "")),
        problems=tuple(sorted(problems, key=lambda p: HEADINGS.index(p.field))),
    )


def _presence(sections: Mapping[str, str]) -> Iterator[Problem]:
    for heading in HEADINGS:
        if heading not in sections:
            yield Problem(heading, ProblemKind.MISSING, f"no '## {heading}' heading")
        elif not sections[heading]:
            yield Problem(heading, ProblemKind.EMPTY, "nothing under the heading")


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _is_none(text: str) -> bool:
    return text.strip().lower() == NONE


def _untouched(text: str) -> tuple[tuple[Untouched, ...], list[Problem]]:
    if _is_none(text):
        return (), []
    items: list[Untouched] = []
    problems: list[Problem] = []
    for line in _lines(text):
        match = _UNTOUCHED_ITEM.match(line)
        if match is None:
            detail = f"{line!r} is not '- <path>: <reason>'"
            problems.append(Problem(UNTOUCHED, ProblemKind.MALFORMED, detail))
        else:
            items.append(Untouched(match.group(1).removeprefix("./"), match.group(2)))
    return tuple(items), problems


def _memory(text: str) -> tuple[tuple[MemoryMark, ...], list[Problem]]:
    by_name = {artefact.name: artefact for artefact in MEMORY_ARTEFACTS}
    marks: list[MemoryMark] = []
    problems: list[Problem] = []
    for line in _lines(text):
        match = _MEMORY_ITEM.match(line)
        artefact = by_name.get(match.group(1)) if match else None
        if match is None or artefact is None:
            detail = f"{line!r} names no memory artefact"
            problems.append(Problem(MEMORY, ProblemKind.MALFORMED, detail))
        elif match.group(2) not in set(Mark):
            detail = f"{line!r} is not one of the two marks"
            problems.append(Problem(MEMORY, ProblemKind.MALFORMED, detail))
        else:
            marks.append(MemoryMark(artefact, Mark(match.group(2))))
    return tuple(marks), [*problems, *_unmarked(marks)]


def _unmarked(marks: list[MemoryMark]) -> Iterator[Problem]:
    for artefact in MEMORY_ARTEFACTS:
        count = sum(1 for mark in marks if mark.artefact == artefact)
        if count == 0:
            yield Problem(MEMORY, ProblemKind.MALFORMED, f"{artefact.name} is not marked")
        elif count > 1:
            yield Problem(
                MEMORY, ProblemKind.MALFORMED, f"{artefact.name} is marked more than once"
            )


def _deviations(text: str) -> tuple[str, ...]:
    """Return each Deviation, one per list item, its continued lines joined; none for `none`."""
    if _is_none(text):
        return ()
    items: list[list[str]] = []
    for line in _lines(text):
        match = _ITEM.match(line)
        if match or not items:
            items.append([match.group(1) if match else line])
        else:
            items[-1].append(line)
    return tuple(" ".join(item) for item in items)
