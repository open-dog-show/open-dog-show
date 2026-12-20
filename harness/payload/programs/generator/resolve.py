"""The Generator core's name resolution (ADR-0048): every name the Code model cites is declared.

`build_plan` and the Emitter trust each cross-reference, so a name nothing
declares would reach a generated file (an actor the handler's Input gate admits
though nobody declared it) or fail late inside a template. `generate` resolves them first and
names every miss at once: the kind, the name and the place that cites it. The
check is HAR-GATE-MODEL's own (`model_constraints.names`), so the Gate and the
generator never disagree on what resolves.
"""

from typing import TYPE_CHECKING

from payload.programs.model_constraints.models import Models
from payload.programs.model_constraints.names import unresolved

if TYPE_CHECKING:
    from payload.programs.generator.core import GenerationInput


class UnresolvedNameError(Exception):
    """A name the Code model cites that nothing declares; the message names each miss."""


def resolve(generation: GenerationInput) -> None:
    """Raise UnresolvedNameError listing every name the Code model cites that nothing declares."""
    misses = unresolved_names(generation)
    if misses:
        raise UnresolvedNameError("\n".join(misses))


def unresolved_names(generation: GenerationInput) -> list[str]:
    """Return a line per name the Code model cites that nothing declares, in the model's order."""
    models = Models(generation.code_model, generation.context_model)
    return [violation.reason for violation in unresolved(models)]
