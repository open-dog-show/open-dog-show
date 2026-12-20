"""The report-claims Gate, HAR-GATE-EVCLAIMS (ADR-0032).

Two of the agent's fields make claims the diff can contradict: a path named
intentionally untouched must have no hunk over the Diff's range, and a memory
artefact marked updated must have one. Each contradicted claim is a hit on the
path or artefact it names. Whether *what changed* is true needs judgement and
is the review classes'. A field the runner cannot type is HAR-GATE-EVFIELDS's
hit, so this Gate holds only what was typed.
"""

from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.evidence.fields import Mark
from payload.programs.gates.evidence_fields import read_fields_at
from payload.programs.gates.gate import GATE_JOB_SLICE, Gate
from payload.programs.gates.hit import Rule
from payload.programs.judgement_set.model import ContextKind

if TYPE_CHECKING:
    from collections.abc import Collection

    from payload.programs.evidence.fields import AgentFields
    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit

ROW = "HAR-GATE-EVCLAIMS"
UNTOUCHED_CHANGED = Rule(ROW, "untouched-changed", ROW)
UPDATED_UNCHANGED = Rule(ROW, "updated-unchanged", ROW)
RULES = (UNTOUCHED_CHANGED, UPDATED_UNCHANGED)


def _under(location: str, changed: Collection[str]) -> bool:
    """Whether a changed path is the location, or lies under it when it names a folder."""
    folder = location.rstrip("/") + "/"
    return any(path == location or path.startswith(folder) for path in changed)


def check(fields: AgentFields, changed: Collection[str]) -> list[Hit]:
    """Return a hit per untouched path with a hunk and per updated artefact without one."""
    untouched = [
        UNTOUCHED_CHANGED.hit(item.path, "named intentionally untouched, yet the diff changes it")
        for item in fields.untouched
        if _under(item.path, changed)
    ]
    updated = [
        UPDATED_UNCHANGED.hit(
            mark.artefact.location, f"{mark.artefact.name} marked updated, yet the diff leaves it"
        )
        for mark in fields.memory
        if mark.mark is Mark.UPDATED and not _under(mark.artefact.location, changed)
    ]
    return [*untouched, *updated]


def _run(diff: Diff) -> list[Hit]:
    """Hold the fields file at the Diff's home against the paths its range changes."""
    return check(read_fields_at(diff.home), git.changed_paths(diff.home, diff.base, diff.tip))


def gate() -> Gate:
    """Return the Gate that reads the fields file and the Diff's range; nothing is injected."""
    return Gate(ROW, RULES, _run, GATE_JOB_SLICE, context=ContextKind.BOTH)


GATE = gate()
