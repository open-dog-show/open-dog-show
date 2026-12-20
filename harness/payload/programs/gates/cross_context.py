"""The cross-context Gate, HAR-GATE-XCTX (ADR-0042, ADR-0046): another context only at the edge.

There is no shared domain: a context's model stays inside it, and what one
context offers another goes through its index, the `index.ts` beside its
layer folders. Only the edge imports it: an adapter, the anticorruption
layer that translates the other context into this one's terms, or the
composition root that wires them. So two rules hold, decided from paths
alone (`typescript/places.py`), in both context kinds:

- `past-index`: an import of any file of another context but its index, in
  its domain, in another layer or beside them: in a context-first `src/` a
  sibling context's, and past the home another context home's layers;
- `index-from-inner-layer`: an import of another context's index from this
  context's domain or application, or from a file of it under no layer, its
  own index among them, which would hand the other context on.

A file under no layer folder belongs to the context whose root holds it; an
entry point no context holds may import any context. An import by a package
name or a path alias names no path, so it is not judged (#260). Each hit
carries its import statement's lines as its hunk. A Gate of the TypeScript
Stack profile; it reads the work tree (`source_files.py`).
"""

from typing import TYPE_CHECKING

from payload.programs.gates.gate import PRE_PUSH_AND_GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.gates.module_imports import edges
from payload.programs.gates.source_files import source_files
from payload.programs.judgement_set.model import ContextKind
from payload.programs.typescript.places import index_of

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.gates.module_imports import Edge

ROW = "HAR-GATE-XCTX"
PAST_INDEX = Rule(ROW, "past-index", ROW)
INDEX_FROM_INNER_LAYER = Rule(ROW, "index-from-inner-layer", ROW)
RULES = (PAST_INDEX, INDEX_FROM_INNER_LAYER)


def judge(found: Sequence[Edge]) -> list[Hit]:
    """Return a hit per import of another context past its index, or not from the edge."""
    return [hit for edge in found if (hit := edge_hit(edge)) is not None]


def edge_hit(edge: Edge) -> Hit | None:
    """Return the hit on one import of another context past its index, or not from the edge."""
    reached = edge.target_context
    if reached is None or edge.source_context in {None, reached}:
        return None
    named = f"reaches the context at `{reached}` through `{edge.found.specifier}`"
    if edge.target != index_of(reached):
        return edge.hit(PAST_INDEX, f"{named}; another context offers only its index")
    if not _at_the_edge(edge):
        return edge.hit(INDEX_FROM_INNER_LAYER, f"{named}; only an adapter or Main imports it")
    return None


def _at_the_edge(edge: Edge) -> bool:
    """Whether the importer is an adapter or the composition root, outside the inner layers."""
    place = edge.source_place
    return place is not None and not place.layer.inner


def _run(diff: Diff) -> list[Hit]:
    return judge(edges(source_files(diff.home)))


GATE = Gate(ROW, RULES, _run, PRE_PUSH_AND_GATE_JOB, context=ContextKind.BOTH)
