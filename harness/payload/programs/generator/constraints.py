"""The Generator core runs the Code model's constraints before anything is planned (ADR-0048).

A model that breaks its own rules would generate a shell that compiles and
means something else, so the core refuses it, naming every broken constraint
with its tool rule. The checks are the three Code-model Gates' own
(`model_constraints/`), so a Gate and the generator never disagree on a model;
they include the Wire mapping's, that every entry names an exposed element.
"""

from typing import TYPE_CHECKING

from payload.programs.model_constraints import coverage, existence, names, rejections, shape, wire
from payload.programs.model_constraints.models import Models

if TYPE_CHECKING:
    from payload.programs.generator.core import GenerationInput
    from payload.programs.model_constraints.violation import Violation


class ModelConstraintError(Exception):
    """The Code model breaks one of its constraints; the message names each, with its rule."""


def refuse_broken(generation: GenerationInput) -> None:
    """Raise ModelConstraintError listing every constraint the Code model breaks."""
    found = broken(generation)
    if found:
        raise ModelConstraintError("\n".join(f"{v.path}: {v.reason} [{v.rule}]" for v in found))


def broken(generation: GenerationInput) -> list[Violation]:
    """Return every violation of the Code model's constraints and of its Wire mapping's."""
    models = Models(generation.code_model, generation.context_model, generation.wire_mapping)
    return [
        *names.duplicates(models.code),
        *shape.shape(models.code),
        *existence.existence_checks(models.code),
        *rejections.one_rejection(models),
        *coverage.decision_model_coverage(models),
        *wire.unexposed(models),
    ]
