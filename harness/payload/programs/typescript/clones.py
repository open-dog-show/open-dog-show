"""Exact clones between TypeScript files (CC-G05, ADR-0030): one run of tokens found twice.

A file is read as the leaves of its syntax tree, comments dropped, each
compared by its text, so a clone survives a re-indent, a reflow and a moved
comment, and a renamed identifier ends it: the clumps of identical code a
script can decide. Every run of at least the threshold's tokens that occurs
twice, in two files or twice in one without overlapping, is a clone, kept
when its first side spans at least the threshold's lines; a run inside a
longer clone is that clone. The clone Gate's filter is applied while pairing,
since a generator repeats its shapes by design: two places both in the
`generated` files never pair. The threshold is Payload config
(`clone-gate.yml`), tuned from the Scoreboard. `find_renamed_clones` reads
each name and literal as its kind instead, so a block written again with
other names pairs: the subtler form the rule-compliance class judges over
its candidates (`candidates/renamed_clone.py`).
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from payload.programs.files import PAYLOAD, read_yaml
from payload.programs.gates.hunk import Span
from payload.programs.schemas import Definition, validate
from payload.programs.typescript.syntax import parse

if TYPE_CHECKING:
    from collections.abc import Collection, Iterator, Sequence
    from pathlib import Path

    from tree_sitter import Node

    from payload.programs.gates.source_files import SourceFile

CLONE_GATE = PAYLOAD / "clone-gate.yml"
COMMENT = "comment"
# The leaves a renamed clone may change: a name, and a number; a string's parts by its parent.
RENAMEABLE = frozenset(
    {
        "identifier",
        "property_identifier",
        "type_identifier",
        "shorthand_property_identifier",
        "shorthand_property_identifier_pattern",
        "number",
    }
)
LITERALS = frozenset({"string", "template_string"})


@dataclass(frozen=True)
class Threshold:
    """How long a run must be to be a clone: its tokens, and the lines its first side spans."""

    tokens: int
    lines: int


@dataclass(frozen=True)
class Side:
    """One place a clone occurs: the file, and the lines its run spans there."""

    path: str
    span: Span

    def __str__(self) -> str:
        """Return the place as `path` and its lines, such as `src/a.ts lines 3-9`."""
        return f"{self.path} lines {self.span.first}-{self.span.last}"


@dataclass(frozen=True)
class Clone:
    """One clone: the place met first, in path and token order, the other, and its tokens."""

    first: Side
    second: Side
    tokens: int


@dataclass(frozen=True)
class _Token:
    text: str
    first: int
    last: int


@dataclass(frozen=True)
class _Read:
    """The sources, and each one's tokens at the same index."""

    sources: Sequence[SourceFile]
    tokens: Sequence[Sequence[_Token]]


type _Place = tuple[int, int]
"""A token's place: the index of its file among the sources, and its index in that file."""


def load_threshold(path: Path = CLONE_GATE) -> Threshold:
    """Read and validate the clone Gate's threshold at `path`, the Payload's by default."""
    document = read_yaml(path)
    validate(document, Definition("clone-gate.schema.json", "threshold"), path.name)
    threshold = cast("dict[str, Any]", document)
    return Threshold(threshold["min_tokens"], threshold["min_lines"])


def find_clones(
    sources: Sequence[SourceFile], threshold: Threshold, generated: Collection[str]
) -> tuple[Clone, ...]:
    """Return every clone among `sources` at the threshold, sorted, no pair both `generated`."""
    read = _Read(sources, [_tokens(parse(source.text.encode("utf-8"))) for source in sources])
    return _clones(read, threshold, generated)


def find_renamed_clones(
    sources: Sequence[SourceFile], threshold: Threshold, generated: Collection[str]
) -> tuple[Clone, ...]:
    """Return every clone among `sources` read with each name and literal as its kind alone.

    A run that differs only in its names and literals pairs, so a block
    written again with other names is found; an exact clone is found too.
    """
    read = _Read(sources, [_kinds(parse(source.text.encode("utf-8"))) for source in sources])
    return _clones(read, threshold, generated)


def _clones(read: _Read, threshold: Threshold, generated: Collection[str]) -> tuple[Clone, ...]:
    sources = read.sources
    starts = _paired_windows(read.tokens, threshold.tokens, _generated(sources, generated))
    found = []
    for first, second in sorted(starts):
        if ((first[0], first[1] - 1), (second[0], second[1] - 1)) in starts:
            continue
        windows = _run_length(starts, (first, second), threshold.tokens)
        clone = _clone(read, (first, second), windows + threshold.tokens - 1)
        if clone.first.span.last - clone.first.span.first + 1 >= threshold.lines:
            found.append(clone)
    return tuple(sorted(found, key=_order))


def _order(clone: Clone) -> tuple[str, int, str, int]:
    """Return a clone's place in the report: its first side's path and line, then its second's."""
    return (clone.first.path, clone.first.span.first, clone.second.path, clone.second.span.first)


def _generated(sources: Sequence[SourceFile], generated: Collection[str]) -> frozenset[int]:
    """Return the index of each source that is a generated file."""
    return frozenset(index for index, source in enumerate(sources) if source.path in generated)


def _tokens(root: Node) -> list[_Token]:
    """Return the leaves under `root` in source order, comments dropped, with their lines."""
    return [
        _Token(node.text.decode("utf-8"), node.start_point[0] + 1, node.end_point[0] + 1)
        for node in _leaves(root)
        if node.text is not None
    ]


def _kinds(root: Node) -> list[_Token]:
    """Return the leaves under `root` as `_tokens` does, a name or a literal read as its kind."""
    return [
        _Token(_kind(node), node.start_point[0] + 1, node.end_point[0] + 1)
        for node in _leaves(root)
        if node.text is not None
    ]


def _kind(leaf: Node) -> str:
    """Return a leaf's type where it is a name or part of a literal, else its text."""
    in_literal = leaf.parent is not None and leaf.parent.type in LITERALS
    if leaf.type in RENAMEABLE or in_literal:
        return leaf.type
    return leaf.text.decode("utf-8") if leaf.text is not None else ""


def _leaves(node: Node) -> Iterator[Node]:
    if node.type == COMMENT:
        return
    if node.child_count == 0:
        yield node
        return
    for child in node.children:
        yield from _leaves(child)


def _paired_windows(
    tokens: Sequence[Sequence[_Token]], size: int, generated: frozenset[int]
) -> set[tuple[_Place, _Place]]:
    """Return each pair of places whose next `size` tokens read alike, the earlier place first.

    Two places in one file pair only when their windows do not overlap, and two
    in generated files never pair.
    """
    seen: dict[tuple[str, ...], list[_Place]] = {}
    for file, held in enumerate(tokens):
        texts = [token.text for token in held]
        for start in range(len(texts) - size + 1):
            seen.setdefault(tuple(texts[start : start + size]), []).append((file, start))
    pairs: set[tuple[_Place, _Place]] = set()
    for places in seen.values():
        for index, first in enumerate(places):
            pairs.update(
                (first, second)
                for second in places[index + 1 :]
                if not {first[0], second[0]} <= generated and _apart(first, second, size)
            )
    return pairs


def _apart(first: _Place, second: _Place, size: int) -> bool:
    """Whether the windows of `size` tokens at two places, the earlier first, do not overlap."""
    return first[0] != second[0] or second[1] >= first[1] + size


def _run_length(starts: set[tuple[_Place, _Place]], pair: tuple[_Place, _Place], size: int) -> int:
    """Return how many windows of `size` in a row pair from the two places on.

    In one file the run stops before its two sides would overlap, as a periodic
    run's would: each side then ends before the other starts.
    """
    first, second = pair
    one_file = first[0] == second[0]
    length = 1
    while ((first[0], first[1] + length), (second[0], second[1] + length)) in starts:
        if one_file and first[1] + length + size > second[1]:
            break
        length += 1
    return length


def _clone(read: _Read, places: tuple[_Place, _Place], length: int) -> Clone:
    """Return the clone whose two runs of `length` tokens start at `places`."""
    first, second = (_side(read, place, length) for place in places)
    return Clone(first, second, length)


def _side(read: _Read, place: _Place, length: int) -> Side:
    file, start = place
    tokens = read.tokens[file]
    return Side(read.sources[file].path, Span(tokens[start].first, tokens[start + length - 1].last))
