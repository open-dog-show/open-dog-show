"""The Fill-file mutation Gate, HAR-GATE-FILLMUT (ADR-0046, ADR-0054).

A Fill that changed what it was given would change the aggregate's state
outside the generated evolve, the one place that changes it. So every Fill
file is read for an assignment to, or a mutating method of, anything it did
not create, and for a `-readonly` mapped type (`typescript/mutations.py`),
and each is a hit carrying the lines it spans as its hunk. A Gate of the
TypeScript Stack profile; it reads the work tree (`fill_files.py`).
"""

from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.gates.fill_files import fill_files
from payload.programs.gates.gate import PRE_PUSH_AND_GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.gates.hunk import read_hunk
from payload.programs.typescript.mutations import Mutation, find_mutations

if TYPE_CHECKING:
    from collections.abc import Mapping

    from payload.programs.gates.fill_files import FillFile
    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.typescript.syntax import Finding

ROW = "HAR-GATE-FILLMUT"
ASSIGNMENT = Rule(ROW, "assignment", ROW)
MUTATING_CALL = Rule(ROW, "mutating-call", ROW)
READONLY_STRIPPED = Rule(ROW, "readonly-stripped", ROW)
MUTATION_RULES: Mapping[Mutation, Rule] = MappingProxyType(
    {
        Mutation.ASSIGNMENT: ASSIGNMENT,
        Mutation.MUTATING_CALL: MUTATING_CALL,
        Mutation.READONLY_STRIPPED: READONLY_STRIPPED,
    }
)
RULES = tuple(MUTATION_RULES.values())


def reason(found: Finding[Mutation]) -> str:
    """Return why a mutation is a hit, naming what it writes."""
    match found.kind:
        case Mutation.ASSIGNMENT:
            return f"assigns to `{found.detail}`, which the Fill did not create"
        case Mutation.MUTATING_CALL:
            return f"`{found.detail}` mutates what the Fill did not create"
        case Mutation.READONLY_STRIPPED:
            return f"`{found.detail}` strips readonly from a type"


def judge(fill: FillFile) -> list[Hit]:
    """Return a hit per write in the Fill file to what it did not create, and per `-readonly`."""
    return [
        MUTATION_RULES[found.kind].hit(fill.path, reason(found), read_hunk(fill.text, found.span))
        for found in find_mutations(fill.text.encode("utf-8"))
    ]


def _run(diff: Diff) -> list[Hit]:
    return [hit for fill in fill_files(diff.home) for hit in judge(fill)]


GATE = Gate(ROW, RULES, _run, PRE_PUSH_AND_GATE_JOB)
