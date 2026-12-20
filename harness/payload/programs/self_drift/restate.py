"""HAR-SIG-RESTATE, the restated-listing signal (ADR-0050, ADR-0036): a copy of a lookup.

An instruction file that restates a listing a script could recompute, a
directory tree, a file list, a term list or a list of ADR or row ids, holds a
cache that goes stale. The heuristic: a run of `RUN` or more consecutive
lines, fenced blocks included, each of which is a tree line, drawn with the
box glyphs, or an item headed by one identifier of a kind: a path, an ADR id,
a row id or a glossary term. An item is a list item, a table row or a plain
line; its head is its first link, code span, bold text or word, and what
follows a `:` or a dash after the head is its gloss, which the heuristic
ignores. It has false positives, such as a skill's own worked example, so it
is rung 3: on a Payload file each hit is disposed, `fixed` or `not a listing`,
and HAR-GATE-CLOSURE holds the Self-test red until it is; on a target it is
reported, never gated.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from payload.programs.gates.hit import Rule
from payload.programs.judgement_set.model import ROW_ID

if TYPE_CHECKING:
    from collections.abc import Iterator

    from payload.programs.gates.hit import Hit
    from payload.programs.self_drift.instruction import Instruction

ROW = "HAR-SIG-RESTATE"
RESTATED = Rule(ROW, "restated-listing", ROW)
RULES = (RESTATED,)
RUN = 3
TREE = re.compile(r"[├└│]|^\s*[|`+]--")
MARKER = re.compile(r"^\s*(?:[-*+]|\d+[.)]|\|)?\s*")
HEAD = re.compile(
    r"^(?:\[(?P<text>[^\]]*)\]\((?P<target>[^)\s]+)\)"
    r"|`(?P<span>[^`]+)`|\*\*(?P<bold>[^*]+)\*\*|(?P<word>[^\s:|]+))"
)
ADR_ID = re.compile(r"^(?:ADR-\d{4}|\d{4}-[a-z0-9-]+\.md)$")
PATH = re.compile(r"^[\w.-]+(?:/[\w.<>-]*)+$|^[\w-]+\.[A-Za-z0-9]+$")


class Listed(StrEnum):
    """What one listing line lists."""

    TREE = "a directory tree"
    PATH = "paths"
    ADR = "ADR ids"
    ROW = "row ids"
    TERM = "glossary terms"


# An ADR id before a row id, and either before a path, which an ADR file name also is.
SHAPES = (
    (ADR_ID.match, Listed.ADR),
    (ROW_ID.fullmatch, Listed.ROW),
    (PATH.match, Listed.PATH),
)


@dataclass(frozen=True)
class _Line:
    """A listing line: its index and what it lists."""

    index: int
    listed: Listed


def _head(line: str) -> str | None:
    found = HEAD.match(MARKER.sub("", line, count=1))
    if found is None:
        return None
    target = found["target"]
    if target and PATH.match(target.partition("#")[0]):
        return target.partition("#")[0]
    return next(
        text
        for text in (found["text"], found["span"], found["bold"], found["word"])
        if text is not None
    )


def listed(line: str, terms: frozenset[str]) -> Listed | None:
    """Return what a line lists when it is a listing line; None for any other line."""
    if TREE.search(line):
        return Listed.TREE
    head = _head(line)
    if head is None:
        return None
    named = next((kind for shape, kind in SHAPES if shape(head)), None)
    if named is not None:
        return named
    return Listed.TERM if head in terms else None


def _runs(lines: list[_Line]) -> Iterator[list[_Line]]:
    run: list[_Line] = []
    for line in lines:
        if run and (line.index != run[-1].index + 1 or line.listed is not run[-1].listed):
            yield run
            run = []
        run.append(line)
    if run:
        yield run


def listings(instruction: Instruction, terms: frozenset[str] = frozenset()) -> list[Hit]:
    """Return a hit per run of `RUN` or more listing lines of one kind, its lines as the hunk.

    `terms` are the glossary's terms, `CONTEXT.md`'s on the side it runs on.
    """
    text = instruction.lines
    found = [
        _Line(index, kind)
        for index, line in enumerate(text)
        if (kind := listed(line, terms)) is not None
    ]
    return [
        RESTATED.hit(
            instruction.path,
            f"lines {run[0].index + 1}-{run[-1].index + 1} list {run[0].listed.value}",
            "\n".join(text[line.index] for line in run),
        )
        for run in _runs(found)
        if len(run) >= RUN
    ]
