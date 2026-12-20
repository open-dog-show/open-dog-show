"""The conformance script (HAR-SIG-CONFORM, ADR-0030): a type the Code model does not declare.

Every type in a stormed context's `domain/` and `application/` should exist in
the Code model, or the code holds design the approved model does not. The
generated files are the Code model rendered, so the types they declare there
are the model's; each type a Fill file or a hand-written file declares at its
top level in those two layers under another name is a candidate, on its
file, its declaration the hunk. The check runs one way only: a model type no
code uses is never a hit. A hit may be fixed in the code or show that the
model needs a change, which only a Storm or a Translation makes, so it is a
candidate for its two dispositions, fix or stop, never a Gate's failure. A
Legacy context has no Code model and no candidate. The script reads the work
tree, and runs in the gate job and at the Spec review.
"""

from typing import TYPE_CHECKING

from payload.programs.candidates.script import CandidateScript
from payload.programs.gates.hit import Rule
from payload.programs.gates.hunk import read_hunk
from payload.programs.gates.source_files import source_files
from payload.programs.region_manifest import generated_files
from payload.programs.typescript.declared_types import declared_types
from payload.programs.typescript.places import Layer, place_of

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.gates.source_files import SourceFile

ROW = "HAR-SIG-CONFORM"
OUTSIDE_MODEL = Rule(ROW, "outside-code-model", ROW)
MODELLED = frozenset({Layer.DOMAIN, Layer.APPLICATION})


def is_modelled(path: str) -> bool:
    """Whether a source file sits in `domain/` or `application/`, the layers the model declares."""
    place = place_of(path)
    return place is not None and place.layer in MODELLED


def conformance(sources: Sequence[SourceFile], generated: Collection[str]) -> list[Hit]:
    """Return a candidate per type a file no generator wrote declares that no generated one does."""
    modelled = [source for source in sources if is_modelled(source.path)]
    declared = {
        found.name
        for source in modelled
        if source.path in generated
        for found in declared_types(source.text.encode("utf-8"))
    }
    return [
        OUTSIDE_MODEL.hit(
            source.path,
            f"type `{found.name}` is not in the Code model: fix the code, or stop for the model",
            read_hunk(source.text, found.span),
        )
        for source in modelled
        if source.path not in generated
        for found in declared_types(source.text.encode("utf-8"))
        if found.name not in declared
    ]


def _run(diff: Diff) -> list[Hit]:
    generated = generated_files(diff.home)
    if not generated:
        return []
    return conformance(source_files(diff.home), generated)


SCRIPT = CandidateScript(ROW, (OUTSIDE_MODEL,), _run)
