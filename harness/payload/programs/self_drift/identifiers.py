"""The identifiers an instruction file names: its paths and its `file#symbol`s (ADR-0050, ADR-0036).

Naming a file is how an instruction reaches a document, so a name is no
fault; a name that does not resolve is. The grammar is this module's, fixed
for every instruction file:

- a Markdown link's target is a path, unless it is a URL, or has no folder,
  no extension and no anchor, which names no file (a template's `(link)`);
  `#anchor` on it is its symbol, and a bare `#anchor` is one in its own file;
- a code span is a path when it holds no space, has a `/` and ends in a
  folder's `/` or a file's extension, so `origin/main` and a bare file name,
  which names a file wherever the text places it, are not; a `#symbol` on it
  is its symbol, and one starting with `/`, `~` or `-` is a command;
- a path with a `<placeholder>` segment, a `$` variable or a glob character
  is a pattern, not an identifier, and is skipped;
- nothing inside a fenced block is an identifier: the block is an example.
"""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.self_drift.instruction import fenced

if TYPE_CHECKING:
    from collections.abc import Iterator

LINK = re.compile(r"(?<!!)\[[^\]]*\]\((?P<target>[^)\s]+)(?:\s+\"[^\"]*\")?\)")
SPAN = re.compile(r"(?<!`)`(?P<text>[^`\s]+)`(?!`)")
URL = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
EXTENSION = re.compile(r"\.[A-Za-z0-9]+$")
PATTERN = re.compile(r"[<>$*?\[\]{}]")
COMMAND_START = ("/", "~", "-")


@dataclass(frozen=True)
class Identifier:
    """A path an instruction names, its symbol or None, its line, and whether a link named it.

    An empty path names the instruction's own file, as a bare `#anchor` does.
    """

    path: str
    symbol: str | None
    line: int
    linked: bool

    def __str__(self) -> str:
        """Return the identifier as written: `path`, or `path#symbol`."""
        return self.path if self.symbol is None else f"{self.path}#{self.symbol}"


def _split(text: str) -> tuple[str, str | None]:
    path, hashed, symbol = text.partition("#")
    return path, symbol if hashed else None


def _link(target: str, line: int) -> Identifier | None:
    path, symbol = _split(target)
    if URL.match(target) or PATTERN.search(path):
        return None
    if symbol is None and "/" not in path and not EXTENSION.search(path):
        return None
    return Identifier(path, symbol or None, line, linked=True)


def _span(text: str, line: int) -> Identifier | None:
    path, symbol = _split(text)
    if text.startswith(COMMAND_START) or URL.match(text) or PATTERN.search(text):
        return None
    if "/" not in path or not (path.endswith("/") or EXTENSION.search(path)):
        return None
    return Identifier(path, symbol or None, line, linked=False)


def _on_line(text: str, line: int) -> Iterator[Identifier | None]:
    for link in LINK.finditer(text):
        yield _link(link["target"], line)
    for span in SPAN.finditer(LINK.sub("", text)):
        yield _span(span["text"], line)


def identifiers(lines: list[str]) -> tuple[Identifier, ...]:
    """Return every identifier the lines name outside a fenced block, in line order, 1-based."""
    skipped = fenced(lines)
    found = (
        named
        for index, text in enumerate(lines)
        if index not in skipped
        for named in _on_line(text, index + 1)
    )
    return tuple(named for named in found if named is not None)
