"""What a review-feed script reads (ADR-0030): the source files a Diff touches, at its tip.

The scripts that feed a Review class its Candidate set look only at what the
change wrote: each source file the Diff touches, with the lines it adds and
the lines it deletes, and the context's glossary. A generated file is the
Code model rendered, judged at rung 1 and never by a reviewer, so it is left
out; a test file, a deleted file and a file outside `src/` are no source. A
shape is a candidate only where it spans a line the Diff adds, so code the
change did not write is never put to its reviewer. `read_changes` is the
shell, which reads the touched files and the glossary at the tip and every
source from the work tree, which the review holds clean at the tip;
`changes_of` and `shape_hits` decide.
"""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.files import parse_yaml
from payload.programs.gates.hunk import read_hunk
from payload.programs.gates.source_files import SOURCES, SourceFile, is_source, source_files
from payload.programs.generator.core import MANIFEST
from payload.programs.region_manifest import parse_region_manifest
from payload.programs.review.diff import ADDED, REMOVED
from payload.programs.review.glossary import GLOSSARY, Term, parse_glossary
from payload.programs.typescript.syntax import parse, span_of

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterator, Mapping

    from tree_sitter import Node

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit, Rule
    from payload.programs.gates.hunk import Span
    from payload.programs.review.diff import FileDiff, ReviewDiff

SOURCE_FOLDER = SOURCES.split("/", 1)[0] + "/"
TYPESCRIPT = ".ts"

type Shapes = Callable[[str, Node], Iterator[tuple[Node, str]]]
"""A finder: given a file's path and its syntax tree, each node of its shape and why it is one."""


@dataclass(frozen=True)
class ChangedFile:
    """One source file the Diff touches: its path, its text at the tip, what the Diff did to it.

    `added` numbers the lines the Diff adds, from 1; `removed` holds the
    lines it deletes, in order.
    """

    path: str
    text: str
    added: frozenset[int]
    removed: tuple[str, ...] = ()

    def touches(self, span: Span) -> bool:
        """Whether the Diff adds a line inside `span`."""
        return any(line in self.added for line in range(span.first, span.last + 1))


@dataclass(frozen=True)
class Changes:
    """What every review-feed script reads: the touched source files, and the glossary.

    `sources` is every hand-written source of the context, which a feed that
    compares the change with the rest of the code reads.
    """

    files: tuple[ChangedFile, ...]
    glossary: tuple[Term, ...] = ()
    sources: tuple[SourceFile, ...] = ()


def is_reviewed_source(path: str, generated: Collection[str]) -> bool:
    """Whether a path is a hand-written TypeScript source under `src/`, the kind a feed reads."""
    return (
        path.startswith(SOURCE_FOLDER)
        and path.endswith(TYPESCRIPT)
        and is_source(path)
        and path not in generated
    )


def changes_of(
    diff: ReviewDiff, texts: Mapping[str, str], glossary: tuple[Term, ...] = ()
) -> Changes:
    """Return the Changes of each file of `diff` that `texts` holds at the tip, in path order."""
    files = tuple(
        _changed(touched, texts[touched.path]) for touched in diff.files if touched.path in texts
    )
    return Changes(files, glossary)


def _changed(touched: FileDiff, text: str) -> ChangedFile:
    """Return one touched file with the lines its hunks add, by number, and those they delete."""
    added: set[int] = set()
    removed: list[str] = []
    for hunk in touched.hunks:
        line = hunk.start
        for marked in hunk.lines:
            if marked.startswith(REMOVED):
                removed.append(marked[1:])
                continue
            if marked.startswith(ADDED):
                added.add(line)
            line += 1
    return ChangedFile(touched.path, text, frozenset(added), tuple(removed))


def read_changes(diff: Diff, changed: ReviewDiff) -> Changes:
    """Return the Changes of `changed`, its files at the Diff's tip, with the glossary there."""
    home, tip = diff.home, diff.tip
    manifest = git.show_optional(home, tip, MANIFEST)
    generated: Collection[str] = (
        ()
        if manifest is None
        else parse_region_manifest(parse_yaml(manifest.decode("utf-8"))).generated
    )
    texts = {}
    for path in changed.paths:
        found = git.show_optional(home, tip, path) if is_reviewed_source(path, generated) else None
        if found is not None:
            texts[path] = found.decode("utf-8")
    glossary = git.show_optional(home, tip, GLOSSARY)
    terms = parse_glossary(glossary.decode("utf-8")) if glossary is not None else ()
    sources = tuple(s for s in source_files(home) if is_reviewed_source(s.path, generated))
    return replace(changes_of(changed, texts, terms), sources=sources)


def shape_hits(changes: Changes, rule: Rule, shapes: Shapes) -> list[Hit]:
    """Return a hit of `rule` per shape `shapes` finds that spans a line the Diff adds.

    The hit is on the shape's file, its lines the hunk.
    """
    hits = []
    for file in changes.files:
        for node, reason in shapes(file.path, parse(file.text.encode("utf-8"))):
            span = span_of(node)
            if file.touches(span):
                hits.append(rule.hit(file.path, reason, read_hunk(file.text, span)))
    return hits
