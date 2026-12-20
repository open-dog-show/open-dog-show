"""The Context-model constraint Gate, HAR-STORM-08 (ADR-0026, ADR-0028, ADR-0040-0042, ADR-0053).

The Context model is what the Spec, the Translation and every generated test
are built from, so it must be well formed before anyone signs it. This Gate
holds the committed model to the strict mode the storm's close runs: the strict
schema, open Hot spots and ungrouped stickies included, and every constraint of
`context_constraints`, read beside the repo's other Context models. A model
that fits the draft shape is held to every constraint even while a part the
close demands is missing, so the Gate reports what the model check's draft
mode reports, and fails on it. It reads the work tree at the Diff's home and
ignores the range.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.context_constraints import constraints
from payload.programs.context_model import (
    DIRECTORY,
    check_documents,
    parse_context_model,
    read_documents,
)
from payload.programs.files import ModelFileError
from payload.programs.gates.constraint import GateConstraints, UnreadableModelError, constraint_gate
from payload.programs.gates.hit import Rule
from payload.programs.model_constraints.violation import Violation
from payload.programs.repo_contexts import read_other_contexts
from payload.programs.schemas import Mode

if TYPE_CHECKING:
    from pathlib import Path

    from payload.programs.context_constraints.other_context import OtherContext
    from payload.programs.context_model import ContextModelDocuments

ROW = "HAR-STORM-08"
INVALID = Rule(ROW, "model-invalid", ROW)
RULES = (INVALID, *(Rule(ROW, name, ROW) for name in constraints.RULES))


@dataclass(frozen=True)
class _Input:
    """The Context model's own documents, in draft shape, beside the repo's other contexts."""

    documents: ContextModelDocuments
    others: tuple[OtherContext, ...]


def _read(home: Path) -> _Input:
    try:
        documents = read_documents(home)
        others = read_other_contexts(home)
    except ModelFileError as error:
        # Another context's path is built from git's absolute top level, so both sides resolve.
        path = error.path.resolve().relative_to(home.resolve(), walk_up=True)
        raise UnreadableModelError(path.as_posix(), str(error)) from error
    return _Input(documents, others)


def _check(value: _Input) -> list[Violation]:
    misfits = [_violation(INVALID.name, m) for m in check_documents(value.documents, Mode.STRICT)]
    if check_documents(value.documents, Mode.DRAFT):
        return misfits
    model = parse_context_model(value.documents, Mode.DRAFT)
    return misfits + constraints.check(model, value.others)


def _violation(rule: str, misfit: str) -> Violation:
    """Return the violation a schema finding names: its rule, its file relative to the home, why."""
    source, reason = misfit.split(": ", 1)
    return Violation(rule, f"{DIRECTORY}/{source}", reason)


GATE = constraint_gate(GateConstraints(ROW, RULES, _read, _check, unreadable=INVALID, context=None))
