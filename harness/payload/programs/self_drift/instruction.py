"""An instruction file the Self-drift check reads, and the Markdown it is read as (ADR-0050).

An instruction file is a skill's `SKILL.md`, a file a skill discloses beside
it, a rule file or the Always-on layer's `AGENTS.md`. It is named in a hit by
its path in the repository the check runs in, and read where a runtime reads
it, its path in the installed layout, which is where its relative links
resolve from: in the harness a skill is named under `harness/payload/skills/`
and installed under `.claude/skills/`. A fenced block is an example, not an
instruction, so the identifier grammar skips it; an anchor is a heading's
slug as GitHub writes it.
"""

import re
from dataclasses import dataclass
from enum import StrEnum

FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})")
HEADING = re.compile(r"^#{1,6}[ \t]+(?P<title>.+?)[ \t#]*$")
NOT_SLUG = re.compile(r"[^\w\- ]")


class Kind(StrEnum):
    """What an instruction file is to the runtime that loads it."""

    SKILL = "skill"
    DISCLOSED = "disclosed"
    RULE = "rule file"
    ALWAYS_ON = "Always-on"


@dataclass(frozen=True)
class Instruction:
    """An instruction file: its path in a hit, its path where installed, its kind and its text."""

    path: str
    installed: str
    kind: Kind
    text: str

    @property
    def lines(self) -> list[str]:
        """Return the text's lines, its CRLF line endings read as LF."""
        return self.text.replace("\r\n", "\n").split("\n")


def fenced(lines: list[str]) -> frozenset[int]:
    """Return the index of every line inside a fenced block, its fences included.

    A block left open runs to the end, as CommonMark reads it.
    """
    inside: set[int] = set()
    opening: str | None = None
    for index, line in enumerate(lines):
        found = FENCE.match(line)
        if opening is None and found is None:
            continue
        inside.add(index)
        if opening is None and found is not None:
            opening = found.group(1)
        elif _closes(line, opening):
            opening = None
    return frozenset(inside)


def _closes(line: str, opening: str | None) -> bool:
    """Whether `line` closes the block `opening` opened: its fence character alone, no shorter."""
    fence = line.strip()
    return opening is not None and fence.startswith(opening) and set(fence) == {opening[0]}


def slug(title: str) -> str:
    """Return a heading's anchor as GitHub writes it: lower case, no punctuation, `-` for space."""
    return NOT_SLUG.sub("", title.strip().lower()).replace(" ", "-")


def anchors(text: str) -> frozenset[str]:
    """Return the anchor of every heading outside a fenced block, a repeat suffixed `-1`, `-2`."""
    lines = text.replace("\r\n", "\n").split("\n")
    skipped = fenced(lines)
    seen: dict[str, int] = {}
    found: set[str] = set()
    for index, line in enumerate(lines):
        heading = HEADING.match(line)
        if heading is None or index in skipped:
            continue
        base = slug(heading["title"])
        count = seen.get(base, 0)
        seen[base] = count + 1
        found.add(base if count == 0 else f"{base}-{count}")
    return frozenset(found)
