"""The import edges HAR-GATE-DEP and HAR-GATE-XCTX judge: each source file's imports, resolved.

An edge is one import of one source file (`typescript/imports.py`), with the
path a relative import resolves to, where each end sits in the layout and the
context each end belongs to (`typescript/places.py`). The contexts are those
the home's source files show by their layer folders. A hit on an edge
carries the lines its import statement spans as its hunk, read from the
importer through `hunk.py`.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.gates.hunk import read_hunk
from payload.programs.typescript.imports import find_imports, resolve
from payload.programs.typescript.places import context_of, place_of

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.gates.hit import Hit, Rule
    from payload.programs.gates.source_files import SourceFile
    from payload.programs.typescript.imports import Import
    from payload.programs.typescript.places import Place


@dataclass(frozen=True)
class Edge:
    """One import of a source file, the path it resolves to when relative, and both contexts.

    A context is None for a file no context holds, or for a package.
    """

    importer: SourceFile
    found: Import
    target: str | None
    source_context: str | None
    target_context: str | None

    @property
    def source_place(self) -> Place | None:
        """Return where the importer sits."""
        return place_of(self.importer.path)

    @property
    def target_place(self) -> Place | None:
        """Return where the imported file sits; None for a package or an unplaced file."""
        return None if self.target is None else place_of(self.target)

    def hit(self, rule: Rule, reason: str) -> Hit:
        """Return a hit of `rule` on the importer, carrying the import's lines as its hunk."""
        return rule.hit(self.importer.path, reason, read_hunk(self.importer.text, self.found.span))


def context_roots(files: Sequence[SourceFile]) -> frozenset[str]:
    """Return the root of every context a source file's layer folder shows at the home."""
    return frozenset(place.context for file in files if (place := place_of(file.path)) is not None)


def edges(files: Sequence[SourceFile]) -> list[Edge]:
    """Return every import of every source file, in file and source order, resolved."""
    sources = frozenset(file.path for file in files)
    roots = context_roots(files)
    found = []
    for file in files:
        context = context_of(file.path, roots)
        for each in find_imports(file.text.encode("utf-8")):
            target = _target(file.path, each, sources)
            target_context = None if target is None else context_of(target, roots)
            found.append(Edge(file, each, target, context, target_context))
    return found


def _target(importer: str, found: Import, sources: frozenset[str]) -> str | None:
    if not found.relative or found.specifier is None:
        return None
    return resolve(importer, found.specifier, sources)
