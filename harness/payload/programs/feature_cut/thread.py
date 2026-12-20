"""One `/grill-with-docs` thread as the Feature cut reads it: the one-session route's input.

The forked `/grill-with-docs` ends a thread that settled one small change by
writing what it settled to a file, in the map brief's own shape, so the cut
reads it as it reads a closed map: `### Why`, `### Who`, a `### What` list
holding the one capability line with its `- Impact:` and `- Context:` lines,
`### Givens` and `## Out of scope` where it has them, and `## Decisions so
far`, one line per decision the thread made, each ending with its
Grounding. The thread is about its one capability, so every decision shapes
it. The file is scratch, never committed: the Feature ticket keeps what it
says, and a Big Picture storm ticket the route opens carries it whole.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.feature_cut.closed_map import read_brief, read_decisions
from payload.programs.files import read_bytes
from payload.programs.fit_check.map_body import MapBodyError, capability_lines

if TYPE_CHECKING:
    from pathlib import Path

    from payload.programs.feature_cut.closed_map import Brief, DecisionLine
    from payload.programs.fit_check.map_body import CapabilityLine


class ThreadError(Exception):
    """The thread file is missing, is no UTF-8 text, or lacks a part the cut reads."""


@dataclass(frozen=True)
class Thread:
    """One thread: its file's text with LF line endings, its brief, What list and Decisions."""

    text: str
    brief: Brief
    lines: tuple[CapabilityLine, ...]
    decisions: tuple[DecisionLine, ...]

    def shaping(self, line: CapabilityLine) -> tuple[DecisionLine, ...]:  # noqa: ARG002 - every one
        """Return every decision of the thread: each shaped its one capability."""
        return self.decisions


def read_thread(path: Path) -> Thread:
    """Read the thread file at `path`, or raise `ThreadError` naming the file and what is wrong."""
    held = read_bytes(path)
    if held is None:
        msg = f"{path}: no such thread file"
        raise ThreadError(msg)
    try:
        text = held.decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError as broken:
        msg = f"{path}: not UTF-8 text: {broken}"
        raise ThreadError(msg) from broken
    try:
        return Thread(text, read_brief(text), capability_lines(text), read_decisions(text))
    except MapBodyError as lacking:
        msg = f"{path}: {lacking}"
        raise ThreadError(msg) from lacking
