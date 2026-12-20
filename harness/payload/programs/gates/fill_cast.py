"""The Fill-file cast Gate, HAR-GATE-FILLCAST (ADR-0046, ADR-0054): no type assertion in a Fill.

A type assertion lets a Fill treat deep-readonly state as mutable, or a value
as a type it is not, so every Fill file is read for one (`typescript/casts.py`).
An `as` or angle-bracket assertion and a non-null assertion each break CC-G04,
whose stormed carrier this Gate is for a Fill file; a type guard, an
assertion by another route the catalogue rule does not name, breaks the
Gate's own row. Each hit carries the lines the assertion spans as its hunk.
A Gate of the TypeScript Stack profile; it reads the work tree
(`fill_files.py`).
"""

from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.gates.fill_files import fill_files
from payload.programs.gates.gate import PRE_PUSH_AND_GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.gates.hunk import read_hunk
from payload.programs.typescript.casts import Cast, find_casts

if TYPE_CHECKING:
    from collections.abc import Mapping

    from payload.programs.gates.fill_files import FillFile
    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit

ROW = "HAR-GATE-FILLCAST"
TYPE_ASSERTION = Rule(ROW, "type-assertion", "CC-G04")
NON_NULL_ASSERTION = Rule(ROW, "non-null-assertion", "CC-G04")
TYPE_GUARD = Rule(ROW, "type-guard", ROW)
CAST_RULES: Mapping[Cast, Rule] = MappingProxyType(
    {
        Cast.TYPE_ASSERTION: TYPE_ASSERTION,
        Cast.NON_NULL: NON_NULL_ASSERTION,
        Cast.TYPE_GUARD: TYPE_GUARD,
    }
)
RULES = tuple(CAST_RULES.values())


def judge(fill: FillFile) -> list[Hit]:
    """Return a hit per type assertion, non-null assertion and type guard in the Fill file."""
    return [
        CAST_RULES[found.kind].hit(
            fill.path,
            f"{found.kind} `{found.detail}`; a Fill file holds no type assertion",
            read_hunk(fill.text, found.span),
        )
        for found in find_casts(fill.text.encode("utf-8"))
    ]


def _run(diff: Diff) -> list[Hit]:
    return [hit for fill in fill_files(diff.home) for hit in judge(fill)]


GATE = Gate(ROW, RULES, _run, PRE_PUSH_AND_GATE_JOB)
