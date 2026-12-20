"""Where an identifier resolves: a tracked file of the layout, or a convention path (ADR-0050).

The layout is the tracked files a runtime sees, by path from the root: in the
harness's CI the installed Payload layout, the destinations the installer
writes; on a target its `git ls-files`, never the working tree, since an
ignored file exists on one disk and on no CI checkout. A link resolves from
its own file's folder, as Markdown reads it; a code span names a path in prose,
so it resolves from its file's folder or any folder above it, to the root. A
path resolves to a tracked file, or to a folder holding one.

A target-convention path is one the Payload's text names in every target,
such as `CONTEXT.md` or `docs/adr/`, which the harness cannot hold: a path
equal to one, or under a convention folder, resolves when the harness checks
its own text. A symbol resolves to a heading's anchor in a Markdown file, and
to the word anywhere in another file's text; in a file whose text the layout
does not hold, a convention's, it is not checked.
"""

import posixpath
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from payload.programs.installed_layout import MARKDOWN
from payload.programs.self_drift.instruction import anchors

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from payload.programs.self_drift.identifiers import Identifier


@dataclass(frozen=True)
class Layout:
    """The tracked files by path from the root, the texts it holds, and the convention paths."""

    files: frozenset[str]
    texts: Mapping[str, str] = field(default_factory=dict)
    conventions: tuple[str, ...] = ()

    def holds(self, path: str) -> bool:
        """Whether `path` is a tracked file or a folder holding one."""
        folder = path.rstrip("/") + "/"
        return path in self.files or any(file.startswith(folder) for file in self.files)

    def by_convention(self, path: str) -> bool:
        """Whether `path` is a convention path, or lies under a convention folder."""
        bare = path.removeprefix("./")
        return any(
            bare.rstrip("/") == convention.rstrip("/")
            or (convention.endswith("/") and bare.startswith(convention))
            for convention in self.conventions
        )


def _joined(folder: str, path: str) -> str | None:
    """Return `path` from `folder`, normalised; None when it climbs above the root."""
    joined = posixpath.normpath(posixpath.join(folder, path))
    if joined == ".." or joined.startswith("../"):
        return None
    return "" if joined == "." else joined


def _folders(installed: str, *, linked: bool) -> Iterator[str]:
    folder = posixpath.dirname(installed)
    yield folder
    while not linked and folder:
        folder = posixpath.dirname(folder)
        yield folder


def resolved(identifier: Identifier, installed: str, layout: Layout) -> str | None:
    """Return the tracked path or convention an identifier names from `installed`; None if none.

    An empty path names the instruction's own file.
    """
    if not identifier.path:
        return installed
    for folder in _folders(installed, linked=identifier.linked):
        joined = _joined(folder, identifier.path)
        if joined is not None and layout.holds(joined):
            return joined
    return identifier.path if layout.by_convention(identifier.path) else None


def has_symbol(path: str, symbol: str, layout: Layout) -> bool:
    """Whether `symbol` is in the file at `path`; true when the layout does not hold its text."""
    text = layout.texts.get(path)
    if text is None:
        return True
    if path.endswith(MARKDOWN):
        return symbol in anchors(text)
    return re.search(rf"(?<![\w]){re.escape(symbol)}(?![\w])", text) is not None
