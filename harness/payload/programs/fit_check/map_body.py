"""A wayfinder map's body: the brief's What list read, and the Fit check's ruling written back.

The map body is the forked `/wayfinder`'s: its Effort brief holds a `### What`
list of capability lines, `- **<capability>**: <example>`, each followed by
its indented lines, of which `- Context:` keys it to its contexts,
comma-separated, or to `none`, and `- Decisions:` names what shaped it; any
other indented line, a wrapped one or a note, stays in its block. The Fit
check writes its ruling twice, as the skill has it: one line under
`## Decisions so far`, and the ruling on the
`Decisions:` sub-line of each capability it ruled. Every edit keeps the rest
of the body as it is, its line endings too, since GitHub keeps a body typed
in its editor with CRLF. The check runs at two stages, charting's last act
and once more before the map closes, and each writes its own line. A map
whose Decisions so far already holds a stage's line has been checked at that
stage, and a second run would rule its items, and open their tickets, again.

The Feature cut reads the closed map whole: each capability line with its
example of use, its `- Impact:` line and what its `Decisions:` sub-line
names, and the brief's other sections as text, their HTML comments dropped.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

WHAT = "### What"
DECISIONS_SO_FAR = "## Decisions so far"
CAPABILITY = re.compile(r"^- \*\*(?P<name>.+?)\*\*")
SUB_LINE = re.compile(r"^(?P<indent>\s+)- (?P<key>\w+):[ \t]*(?P<value>.*)$")
CONTEXT_KEY, DECISIONS_KEY, IMPACT_KEY = "Context", "Decisions", "Impact"
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
NONE = "none"
# What a Decisions sub-line holds before any decision shaped its capability.
NONE_YET = re.compile(r"^(none( yet.*)?)?$", re.IGNORECASE)
INDENT = "  "
FIT_CHECK = "- Fit check"


class Stage(StrEnum):
    """When the Fit check runs: as charting's last act, or once more before the map closes."""

    CHARTING = "charting"
    CLOSE = "close"

    @property
    def label(self) -> str:
        """Return the name its Decisions-so-far line opens with."""
        return "Fit check" if self is Stage.CHARTING else "Fit check at close"


class MapBodyError(Exception):
    """The map body lacks a part the Fit check reads or writes: the What list, Decisions so far."""


@dataclass(frozen=True)
class Capability:
    """One capability line of the What list, and the contexts it is keyed to; none for `none`."""

    name: str
    contexts: tuple[str, ...]


@dataclass(frozen=True)
class CapabilityLine:
    """One capability line whole: its name, example of use, impact, contexts and Decisions.

    `decisions` is its Decisions sub-line as written, empty when it has none.
    """

    name: str
    example: str
    impact: str
    contexts: tuple[str, ...]
    decisions: str

    @property
    def capability(self) -> Capability:
        """Return the line as the Fit check reads it: its name and its contexts."""
        return Capability(self.name, self.contexts)


def what_list(body: str) -> tuple[Capability, ...]:
    """Return the What list's capabilities in list order, or raise when the body has no list."""
    return tuple(line.capability for line in capability_lines(body))


def capability_lines(body: str) -> tuple[CapabilityLine, ...]:
    """Return the What list's lines whole, in list order, or raise when the body has no list."""
    lines, _newline = _lines(body)
    start, end = _section(lines, WHAT)
    return tuple(_capability(lines, index, end) for index in _capability_lines(lines, start, end))


def section(body: str, heading: str) -> str:
    """Return the text under `heading`, its comments dropped, or raise when the body lacks it."""
    lines, _newline = _lines(body)
    start, end = _section(lines, heading)
    return COMMENT.sub("", "\n".join(lines[start:end])).strip()


def section_or_empty(body: str, heading: str) -> str:
    """Return the text under `heading` as `section` does, or empty when the body lacks it."""
    try:
        return section(body, heading)
    except MapBodyError:
        return ""


def has_fit_check(body: str, stage: Stage) -> bool:
    """Whether Decisions so far holds the stage's Fit check line; raise when it has no such section.

    The raise comes before any ticket is opened, so a map the rulings cannot be
    written to is refused while nothing has changed.
    """
    return any(line.startswith(f"- {stage.label}:") for line in fit_check_lines(body))


def fit_check_lines(body: str) -> tuple[str, ...]:
    """Return every Fit check line under Decisions so far, of either stage, in map order."""
    lines, _newline = _lines(body)
    start, end = _section(lines, DECISIONS_SO_FAR)
    return tuple(line for line in lines[start:end] if line.startswith(FIT_CHECK))


def with_decision(body: str, line: str) -> str:
    """Return the body with `line` the last line under Decisions so far."""
    lines, newline = _lines(body)
    start, end = _section(lines, DECISIONS_SO_FAR)
    last = max((i for i in range(start, end) if lines[i].strip()), default=start - 1)
    added = [line] if lines[last].startswith("- ") else ["", line]
    return newline.join([*lines[: last + 1], *added, "", *lines[end:]])


def with_capability_rulings(body: str, rulings: Mapping[str, str]) -> str:
    """Return the body with each named capability's Decisions sub-line holding its ruling.

    A Decisions line that holds no decision yet is replaced by the ruling, one
    that holds some gains it after them, and a capability with none gains one.
    """
    lines, newline = _lines(body)
    start, end = _section(lines, WHAT)
    for index in reversed(_capability_lines(lines, start, end)):
        name = _name(lines[index])
        if name in rulings:
            _rule(lines, range(index + 1, _block_end(lines, index, end)), rulings[name])
    return newline.join(lines)


def _lines(body: str) -> tuple[list[str], str]:
    """Return the body's lines and the line ending it uses."""
    newline = "\r\n" if "\r\n" in body else "\n"
    return body.replace("\r\n", "\n").split("\n"), newline


def _section(lines: list[str], heading: str) -> tuple[int, int]:
    """Return the line after `heading` and the line of the next heading as high or higher."""
    level = heading.split(" ", 1)[0]
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == heading) + 1
    except StopIteration:
        kind = "list" if level == "###" else "section"
        msg = f"the map body has no `{heading}` {kind}"
        raise MapBodyError(msg) from None
    ends = (i for i in range(start, len(lines)) if 0 < _heading_level(lines[i]) <= len(level))
    return start, next(ends, len(lines))


def _heading_level(line: str) -> int:
    """Return the level of a Markdown heading line, 0 for any other line."""
    marks = len(line) - len(line.lstrip("#"))
    return marks if marks and line[marks : marks + 1] == " " else 0


def _capability_lines(lines: list[str], start: int, end: int) -> list[int]:
    return [i for i in range(start, end) if CAPABILITY.match(lines[i])]


def _name(line: str) -> str:
    found = CAPABILITY.match(line)
    return found.group("name").strip() if found else ""


def _block_end(lines: list[str], index: int, end: int) -> int:
    """Return the line after the last indented line below the capability line at `index`."""
    after = index + 1
    while after < end and lines[after][:1].isspace() and lines[after].strip():
        after += 1
    return after


def _capability(lines: list[str], index: int, end: int) -> CapabilityLine:
    sub_lines: dict[str, str] = {}
    for sub in lines[index + 1 : _block_end(lines, index, end)]:
        found = SUB_LINE.match(sub)
        if found:
            sub_lines[found.group("key")] = found.group("value").strip()
    keyed = sub_lines.get(CONTEXT_KEY, "")
    names = (name.strip().strip("`").strip() for name in keyed.split(","))
    return CapabilityLine(
        _name(lines[index]),
        _example(lines[index]),
        sub_lines.get(IMPACT_KEY, ""),
        tuple(n for n in names if n and n.lower() != NONE),
        sub_lines.get(DECISIONS_KEY, ""),
    )


def _example(line: str) -> str:
    """Return what a capability line says after its bold name: its one-line example of use."""
    found = CAPABILITY.match(line)
    return line[found.end() :].lstrip(":").strip() if found else ""


def _rule(lines: list[str], block: range, ruling: str) -> None:
    """Write the ruling onto the Decisions sub-line in `block`, adding the line if it has none."""
    for index in block:
        found = SUB_LINE.match(lines[index])
        if found and found.group("key") == DECISIONS_KEY:
            held = found.group("value").strip()
            value = ruling if NONE_YET.match(held) else f"{held}; {ruling}"
            lines[index] = f"{found.group('indent')}- {DECISIONS_KEY}: {value}"
            return
    first = lines[block.start] if block else ""
    indent = first[: len(first) - len(first.lstrip())] or INDENT
    lines.insert(block.stop, f"{indent}- {DECISIONS_KEY}: {ruling}")
