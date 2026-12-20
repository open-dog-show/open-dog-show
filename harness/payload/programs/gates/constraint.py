"""The one run every Constraint Gate shares: read at the home, check, and hit each break.

HAR-GATE-MODEL, HAR-MODEL-ONEREJ, HAR-GATE-DMCOV and HAR-STORM-08 each hold
a committed model to a family of constraints: the Gate reads at the Diff's
home, ignores the range, and turns each violation its check returns into a hit
of the tool rule it names. A model its reader cannot load is reported once, by
the Gate whose constraints declare `unreadable`; a Gate with nothing to check
on it stays silent. Run alone, such a Gate is green
on such a model, so the Gate runner runs the whole set (`runner/claim.py`)
for that silence to be safe.

The first three share one reader, `read_models`, over the Code model, the
Context model and the Wire mapping (`model_constraints`); HAR-STORM-08 reads the Context model's
own documents, in draft shape, beside the repo's other contexts
(`context_constraint.py`).
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.code_model import DIRECTORY, load_code_model
from payload.programs.context_model import load_context_model
from payload.programs.files import ModelFileError
from payload.programs.gates.gate import Gate, Stage
from payload.programs.judgement_set.model import ContextKind
from payload.programs.model_constraints.models import Models
from payload.programs.schemas import ModelInvalidError
from payload.programs.wire_mapping import DIRECTORY as WIRE_DIRECTORY
from payload.programs.wire_mapping import load_wire_mapping

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit, Rule
    from payload.programs.model_constraints.violation import Violation

CONTEXT_MODEL = "context-model"


class UndeclaredRuleError(Exception):
    """A check named a tool rule its Gate does not declare, so no hit could name its carrier."""


class UnreadableModelError(Exception):
    """A model a reader cannot load; `path` is relative to the home, both sides resolved."""

    def __init__(self, path: str, reason: str) -> None:
        """Hold the file and why it does not load."""
        super().__init__(f"{path}: {reason}")
        self.path = path
        self.reason = reason


def read_models(home: Path) -> Models:
    """Return the Code model, the Context model and the Wire mapping at the context's home.

    Raises:
        UnreadableModelError: a model file is missing, is not YAML or misfits its schema.
    """
    try:
        return Models(
            _read(home, DIRECTORY, load_code_model),
            _read(home, CONTEXT_MODEL, load_context_model),
            _read(home, WIRE_DIRECTORY, load_wire_mapping),
        )
    except ModelFileError as error:
        raise UnreadableModelError(error.path.relative_to(home).as_posix(), str(error)) from error


def _read[T](home: Path, directory: str, load: Callable[[Path], T]) -> T:
    try:
        return load(home)
    except ModelInvalidError as error:
        path = f"{directory}/{error.source}"
        raise UnreadableModelError(path, str(error)) from error


@dataclass(frozen=True)
class GateConstraints[T]:
    """One Gate's constraints: its row, tool rules, reader, check, and the rule a misread hits.

    `stages` marks where the Gate is to run, and `context` the context kind
    its row names (`gate.py`).
    """

    row: str
    rules: tuple[Rule, ...]
    read: Callable[[Path], T]
    check: Callable[[T], Sequence[Violation]]
    unreadable: Rule | None = None
    stages: frozenset[Stage] = frozenset()
    context: ContextKind | None = ContextKind.STORMED


def constraint_gate[T](constraints: GateConstraints[T]) -> Gate:
    """Return the Gate that reads at the Diff's home and hits each violation its check returns.

    Raises:
        UndeclaredRuleError: in the run, a violation names a tool rule the Gate does not declare.
    """
    by_name = {rule.name: rule for rule in constraints.rules}

    def run(diff: Diff) -> list[Hit]:
        try:
            value = constraints.read(diff.home)
        except UnreadableModelError as error:
            unreadable = constraints.unreadable
            return [] if unreadable is None else [unreadable.hit(error.path, error.reason)]
        return [
            _rule(by_name, constraints.row, v).hit(v.path, v.reason)
            for v in constraints.check(value)
        ]

    return Gate(
        constraints.row, constraints.rules, run, constraints.stages, context=constraints.context
    )


def _rule(rules: Mapping[str, Rule], row: str, violation: Violation) -> Rule:
    if violation.rule not in rules:
        msg = f"{row}'s check names the tool rule {violation.rule!r}, which {row} does not declare"
        raise UndeclaredRuleError(msg)
    return rules[violation.rule]
