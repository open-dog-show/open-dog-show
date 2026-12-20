"""The regenerate-and-compare Gate, HAR-GATE-REGEN (ADR-0033).

Every generated file is committed, so the tree must stay what the generator
emits from the committed models: the Gate regenerates in memory, writing
nothing, and any difference in a generated file or the Region manifest is a
hit, so a stale shell after a model edit and a hand edit of a generated file
report the same way. Line endings are read as LF, so a checkout that turns LF
into CRLF is never a hit; in exchange, a compared file no `.gitattributes`
rule forces to LF is a hit (`line_endings.py`). Scaffolds are not compared: a Fill file is the
implementer's, and the generator only writes one where none exists.
"""

from typing import TYPE_CHECKING

from payload.programs.files import read_bytes, same_text
from payload.programs.gates import line_endings
from payload.programs.gates.gate import GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.generate import generated_tree

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.generator.core import GeneratedTree

ROW = "HAR-GATE-REGEN"
MISSING = Rule(ROW, "generated-missing", ROW)
DIFFERS = Rule(ROW, "generated-differs", ROW)
UNFORCED = line_endings.rule(ROW)
RULES = (MISSING, DIFFERS, UNFORCED)


def compare(committed: Mapping[str, bytes | None], regenerated: Mapping[str, bytes]) -> list[Hit]:
    """Return a hit per regenerated file the committed tree lacks or holds otherwise."""
    hits = []
    for path, content in sorted(regenerated.items()):
        found = committed.get(path)
        if found is None:
            hits.append(MISSING.hit(path, "generated file is missing; regenerate"))
        elif not same_text(found, content):
            hits.append(DIFFERS.hit(path, "differs from what the generator emits; regenerate"))
    return hits


def gate(*, regenerate: Callable[[Path], GeneratedTree] = generated_tree) -> Gate:
    """Return the Gate that regenerates the tree at the Diff's home and compares it.

    It reads the work tree and ignores the range. `regenerate` emits what the
    generator would from the committed models at a home, writing nothing.
    """

    def run(diff: Diff) -> list[Hit]:
        regenerated = regenerate(diff.home).generated
        committed = {path: read_bytes(diff.home / path) for path in regenerated}
        return [
            *line_endings.check(diff.home, UNFORCED, sorted(regenerated)),
            *compare(committed, regenerated),
        ]

    return Gate(ROW, RULES, run, GATE_JOB)


GATE = gate()
