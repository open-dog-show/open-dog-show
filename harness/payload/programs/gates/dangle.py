"""HAR-GATE-DANGLE, the dangling-identifier Gate (ADR-0050): every path named resolves.

An instruction reaches a document by naming its path, so the name is no
fault; a name that no longer resolves sends the agent to something that is
not there. Every path and `file#symbol` an instruction file names, in the
grammar of `self_drift/identifiers.py`, must resolve to a tracked file of the
layout or to a target-convention path the Payload declares, and its symbol
to an anchor or a word of that file (`self_drift/layout.py`). In the harness's
CI it is a Gate on the Payload's own text against the installed layout; on a
target it is reported, for the target's own lines and for each declared
convention path the target lacks.
"""

from typing import TYPE_CHECKING

from payload.programs.gates.hit import Rule
from payload.programs.self_drift.identifiers import identifiers
from payload.programs.self_drift.layout import has_symbol, resolved

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from payload.programs.gates.hit import Hit
    from payload.programs.self_drift.identifiers import Identifier
    from payload.programs.self_drift.instruction import Instruction
    from payload.programs.self_drift.layout import Layout

ROW = "HAR-GATE-DANGLE"
UNRESOLVED_PATH = Rule(ROW, "unresolved-path", ROW)
UNRESOLVED_SYMBOL = Rule(ROW, "unresolved-symbol", ROW)
MISSING_CONVENTION = Rule(ROW, "convention-missing", ROW)
RULES = (UNRESOLVED_PATH, UNRESOLVED_SYMBOL, MISSING_CONVENTION)


def _hit(instruction: Instruction, named: Identifier, layout: Layout) -> Hit | None:
    hunk = instruction.lines[named.line - 1]
    path = resolved(named, instruction.installed, layout)
    if path is None:
        reason = f"line {named.line} names `{named}`, which resolves to no tracked file"
        return UNRESOLVED_PATH.hit(instruction.path, reason, hunk)
    if named.symbol is not None and not has_symbol(path, named.symbol, layout):
        reason = f"line {named.line} names `{named}`, whose `{named.symbol}` is not in {path}"
        return UNRESOLVED_SYMBOL.hit(instruction.path, reason, hunk)
    return None


def _hits(instruction: Instruction, layout: Layout) -> Iterator[Hit]:
    for named in identifiers(instruction.lines):
        found = _hit(instruction, named, layout)
        if found is not None:
            yield found


def check(instructions: Sequence[Instruction], layout: Layout) -> list[Hit]:
    """Return a hit per identifier an instruction file names that does not resolve in `layout`."""
    return [hit for instruction in instructions for hit in _hits(instruction, layout)]


def missing_conventions(
    conventions: Sequence[str], files: frozenset[str], declared: str
) -> list[Hit]:
    """Return a hit, on the list `declared`, per convention path no tracked file of `files` holds.

    A convention path may sit at a context's home, so a path holding it at
    the root or under any folder counts.
    """
    return [
        MISSING_CONVENTION.hit(declared, f"declares `{convention}`, which the tree lacks")
        for convention in conventions
        if not _held(convention, files)
    ]


def _held(convention: str, files: frozenset[str]) -> bool:
    bare = convention.rstrip("/")
    folder = convention.endswith("/")
    return any(
        (f"/{file}".endswith(f"/{bare}") and not folder) or f"/{bare}/" in f"/{file}"
        for file in files
    )
