"""The report-field Gate, HAR-GATE-EVFIELDS (ADR-0032, ADR-0034).

The Evidence report's four agent fields, what changed, intentionally untouched,
memory and Deviations, hold intent only the agent has, so the report cannot
close with one missing: a field whose heading is absent, a field with nothing
under it, and a field the runner cannot type, an untouched path without a
reason or a memory artefact not marked with exactly one of its two options,
are each a hit on the fields file. It reads the fields file at the Diff's home
and ignores the range.
"""

from typing import TYPE_CHECKING

from payload.programs.evidence.fields import FIELDS, ProblemKind, read_fields
from payload.programs.files import read_bytes
from payload.programs.gates.gate import GATE_JOB_SLICE, Gate
from payload.programs.gates.hit import Rule
from payload.programs.judgement_set.model import ContextKind

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from payload.programs.evidence.fields import AgentFields
    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit

ROW = "HAR-GATE-EVFIELDS"
MISSING = Rule(ROW, "field-missing", ROW)
EMPTY = Rule(ROW, "field-empty", ROW)
MALFORMED = Rule(ROW, "field-malformed", ROW)
RULES = (MISSING, EMPTY, MALFORMED)
BY_KIND = {ProblemKind.MISSING: MISSING, ProblemKind.EMPTY: EMPTY, ProblemKind.MALFORMED: MALFORMED}


def read_fields_at(home: Path) -> AgentFields:
    """Return the agent's fields from the fields file at the context's home."""
    content = read_bytes(home / FIELDS)
    return read_fields(None if content is None else content.decode("utf-8"))


def check(fields: AgentFields) -> list[Hit]:
    """Return a hit on the fields file per problem in the agent's fields."""
    return [
        BY_KIND[problem.kind].hit(FIELDS, f"{problem.field}: {problem.detail}")
        for problem in fields.problems
    ]


def _run(diff: Diff) -> Sequence[Hit]:
    return check(read_fields_at(diff.home))


def gate() -> Gate:
    """Return the Gate that reads the fields file at the Diff's home; nothing is injected."""
    return Gate(ROW, RULES, _run, GATE_JOB_SLICE, context=ContextKind.BOTH)


GATE = gate()
