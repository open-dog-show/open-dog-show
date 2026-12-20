"""The Legacy layout Gate, HAR-GATE-LAYOUT (ADR-0031, ADR-0046): rules read from the layout.

A Legacy context has no Code model, so the rules a generator keeps in a
stormed context keep a Gate here wherever a script can find the element from
the canonical layout alone (`typescript/places.py`), behind the context's
baseline. Four rules:

- `value-object-mutable-field` (DDD-VO-01): a field not marked `readonly` in
  a value-object file, one under a `value-objects/` folder of a `domain/`;
- `value-object-without-equality` (DDD-VO-02): a class there with no
  `equals` method (`typescript/value_objects.py`);
- `update-without-version` (DDD-AGG-10): an SQL `UPDATE` with no version
  predicate in a file under an `infrastructure/` layer's `persistence/`
  folder; an aggregate no command mutates is never updated, which is the
  immutable-aggregate filter (`typescript/updates.py`);
- `index-type-not-plain` (CA-BND-01): a type an adapter of one context
  imports from another context's index that does not resolve to primitives
  and records of them (`typescript/boundary.py`), followed through the
  index's re-exports to the file that declares it. Only an adapter is
  judged, since it is what translates the other context into this one's
  terms; the composition root wires, and what it imports from another
  context's index is a consumed domain service it injects, which the
  downstream declares by importing it there: a function or a class, which
  passes. A function or a constant is no type and is not judged. A name the
  index does not resolve to a declaration is a hit, failing closed.

Each hit carries the lines its element spans as its hunk, the import's for
an index type. It reads the work tree (`source_files.py`); a Gate of the
TypeScript Stack profile, run in a Legacy context alone.
"""

from typing import TYPE_CHECKING

from payload.programs.gates.gate import PRE_PUSH_AND_GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.gates.hunk import read_hunk
from payload.programs.gates.module_imports import edges
from payload.programs.gates.source_files import source_files
from payload.programs.judgement_set.model import ContextKind
from payload.programs.typescript.boundary import Resolver, imported_names
from payload.programs.typescript.places import Layer, index_of, place_of
from payload.programs.typescript.updates import find_unversioned_updates
from payload.programs.typescript.value_objects import ValueObjectBreak, find_value_object_breaks

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.gates.module_imports import Edge
    from payload.programs.gates.source_files import SourceFile

ROW = "HAR-GATE-LAYOUT"
MUTABLE_FIELD = Rule(ROW, "value-object-mutable-field", "DDD-VO-01")
NO_EQUALITY = Rule(ROW, "value-object-without-equality", "DDD-VO-02")
UNVERSIONED_UPDATE = Rule(ROW, "update-without-version", "DDD-AGG-10")
NOT_PLAIN = Rule(ROW, "index-type-not-plain", "CA-BND-01")
RULES = (MUTABLE_FIELD, NO_EQUALITY, UNVERSIONED_UPDATE, NOT_PLAIN)
VALUE_OBJECTS = "/value-objects/"
PERSISTENCE = "/persistence/"
VO_RULES = {
    ValueObjectBreak.MUTABLE_FIELD: MUTABLE_FIELD,
    ValueObjectBreak.NO_EQUALITY: NO_EQUALITY,
}


def is_value_object_file(path: str) -> bool:
    """Whether a source file is a value-object file: under `value-objects/` in a `domain/` layer."""
    place = place_of(path)
    return place is not None and place.layer is Layer.DOMAIN and VALUE_OBJECTS in path


def is_persistence_file(path: str) -> bool:
    """Whether a source file is a persistence adapter: under `persistence/` in `infrastructure/`."""
    place = place_of(path)
    return place is not None and place.layer is Layer.INFRASTRUCTURE and PERSISTENCE in path


def value_object_hits(source: SourceFile) -> list[Hit]:
    """Return a hit per mutable field and per class without `equals` in a value-object file."""
    return [
        VO_RULES[found.kind].hit(
            source.path,
            f"{found.kind} `{found.detail}`: a value object is immutable and compared by value",
            read_hunk(source.text, found.span),
        )
        for found in find_value_object_breaks(source.text.encode("utf-8"))
    ]


def update_hits(source: SourceFile) -> list[Hit]:
    """Return a hit per SQL `UPDATE` with no version predicate in a persistence file."""
    return [
        UNVERSIONED_UPDATE.hit(
            source.path,
            f"{found.kind}: `{found.detail}` overwrites a concurrent commit unseen",
            read_hunk(source.text, found.span),
        )
        for found in find_unversioned_updates(source.text.encode("utf-8"))
    ]


def boundary_hits(files: Sequence[SourceFile]) -> list[Hit]:
    """Return a hit per type an adapter imports from another context's index that is not plain."""
    texts = {file.path: file.text for file in files}
    return [hit for edge in edges(files) if _judged(edge) for hit in _edge_hits(edge, texts)]


def _judged(edge: Edge) -> bool:
    """Whether an import reaches another context's index from an adapter, not the root."""
    reached = edge.target_context
    if reached is None or edge.source_context in {None, reached}:
        return False
    place = edge.source_place
    adapter = place is not None and not place.layer.inner and not place.main
    return adapter and edge.target == index_of(reached)


def _edge_hits(edge: Edge, texts: Mapping[str, str]) -> Iterator[Hit]:
    specifier = edge.found.specifier or ""
    index = Resolver(texts)
    for name in imported_names(edge.importer.text.encode("utf-8"), specifier):
        reason = index.not_plain(name, edge.target or "")
        if reason is not None:
            yield edge.hit(NOT_PLAIN, f"`{name}` from `{specifier}` {reason}")


def judge(files: Sequence[SourceFile]) -> list[Hit]:
    """Return every hit of the four rules over a home's source files, in file order."""
    hits: list[Hit] = []
    for source in files:
        if is_value_object_file(source.path):
            hits += value_object_hits(source)
        if is_persistence_file(source.path):
            hits += update_hits(source)
    return [*hits, *boundary_hits(files)]


def _run(diff: Diff) -> list[Hit]:
    return judge(source_files(diff.home))


GATE = Gate(ROW, RULES, _run, PRE_PUSH_AND_GATE_JOB, context=ContextKind.LEGACY)
