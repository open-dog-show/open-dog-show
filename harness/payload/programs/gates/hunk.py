"""The span-to-hunk reader: a hit on a span of lines carries those lines as its hunk.

A tool that reports where in a file it hit, a syntax tree's node or a linter's
line numbers, names a span; the Gate reads the lines it names from the file it
judged, and the hit carries them as its hunk. The Suppression list keys an
entry by the hunk's fingerprint, which survives a line move and a re-indent
(`suppression_list.fingerprint`), so a suppressed hit stays suppressed when
lines above it are added or removed. Every Gate whose tool reports a span
reads its hunk through here, and `hunk_line` finds a hunk back in its file.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Span:
    """The lines a tool reports a hit on, first to last, numbered from 1."""

    first: int
    last: int

    def __post_init__(self) -> None:
        """Refuse a span that starts before line 1 or ends before it starts."""
        if not 1 <= self.first <= self.last:
            msg = f"a span names lines {self.first}-{self.last}: lines run from 1, first to last"
            raise ValueError(msg)


def read_hunk(text: str, span: Span) -> str:
    """Return the lines `span` names in `text`, joined by LF, each line's own ending dropped.

    Raises:
        ValueError: the span runs past the text's last line.
    """
    lines = lines_of(text)
    if span.last > len(lines):
        msg = f"a span names lines {span.first}-{span.last} of a text of {len(lines)} lines"
        raise ValueError(msg)
    return "\n".join(lines[span.first - 1 : span.last])


def lines_of(text: str) -> list[str]:
    """Return `text`'s lines as a tool numbers them: split at LF alone, a CR before it dropped.

    A form feed or a Unicode line separator, which `str.splitlines` would split
    at, ends no line here, as it ends none for the parser or a linter.
    """
    return [line.removesuffix("\r") for line in text.split("\n")]


def hunk_line(text: str, hunk: str) -> int | None:
    """Return the line, from 1, where `hunk` starts in `text`, matched as the fingerprint reads it.

    Each line is stripped and blank lines dropped on both sides, so the hunk is
    found after a line move or a re-indent; the first place its lines run in
    order is the one returned, None where they run nowhere or it holds none.
    """
    wanted = [line.strip() for line in lines_of(hunk) if line.strip()]
    if not wanted:
        return None
    kept = [(n, line.strip()) for n, line in enumerate(lines_of(text), start=1) if line.strip()]
    stripped = [line for _n, line in kept]
    for index in range(len(kept) - len(wanted) + 1):
        if stripped[index : index + len(wanted)] == wanted:
            return kept[index][0]
    return None
