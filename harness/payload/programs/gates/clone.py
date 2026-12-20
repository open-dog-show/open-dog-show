"""The clone Gate, HAR-GATE-CLONE (CC-G05, ADR-0030): a block of logic is never written twice.

It reads every source file under the home's `src/` as the work tree holds it
(`source_files.py`) and finds each clone at the Payload's threshold
(`typescript/clones.py`). A generator repeats its shapes by design, so a pair
whose sides are both generated files, those the Region manifest lists, is no
hit; a Legacy context has no manifest, so every pair is one. A clone is one
hit, on the side to change: the first side that is not generated, its lines
the hunk, so a clone the human ruled acceptable stays suppressed after a line
move. What spans Slices no single diff shows, so the Gate runs in the Spec
review alone (`Stage.SPEC_REVIEW`), over the context as main holds it once
every Slice of a Spec has merged, and never in a Claim. A Gate of the
TypeScript Stack profile.
"""

from typing import TYPE_CHECKING

from payload.programs.gates.gate import Gate, Stage
from payload.programs.gates.hit import Rule
from payload.programs.gates.hunk import read_hunk
from payload.programs.gates.source_files import source_files
from payload.programs.judgement_set.model import ContextKind
from payload.programs.region_manifest import generated_files
from payload.programs.typescript.clones import find_clones, load_threshold

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.typescript.clones import Clone

ROW = "HAR-GATE-CLONE"
NO_DUPLICATION = "CC-G05"
CLONE = Rule(ROW, "clone", NO_DUPLICATION)
RULES = (CLONE,)


def judge(
    clones: tuple[Clone, ...], texts: Mapping[str, str], generated: Collection[str]
) -> list[Hit]:
    """Return a hit per clone, on its first side no generator wrote, naming the other side."""
    hits = []
    for clone in clones:
        here, there = clone.first, clone.second
        if here.path in generated:
            here, there = there, here
        reason = f"{clone.tokens} tokens at {here} repeat {there}; extract the block once"
        hits.append(CLONE.hit(here.path, reason, read_hunk(texts[here.path], here.span)))
    return hits


def _run(diff: Diff) -> list[Hit]:
    sources = source_files(diff.home)
    generated = generated_files(diff.home)
    texts = {source.path: source.text for source in sources}
    return judge(find_clones(sources, load_threshold(), generated), texts, generated)


GATE = Gate(ROW, RULES, _run, frozenset({Stage.SPEC_REVIEW}), context=ContextKind.BOTH)
