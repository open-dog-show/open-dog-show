"""Every Context-model constraint over one model, and the tool rule of each family member.

The order is the report's: names first, since every other check reads them,
then the Rules, the Scenarios, the read models' sources, the actors, the
fulfilment and colour grammar, and the lifecycles.
"""

from typing import TYPE_CHECKING

from payload.programs.context_constraints import (
    actors,
    fulfilment,
    lifecycles,
    names,
    read_models,
    rules,
    scenarios,
)
from payload.programs.context_constraints.board import Board

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.context_constraints.other_context import OtherContext
    from payload.programs.context_model import ContextModel
    from payload.programs.model_constraints.violation import Violation

RULES = (
    names.DUPLICATE,
    names.UNRESOLVED,
    names.WITHOUT_ELEMENT,
    names.IDENTITY_SHARED,
    rules.UNREFERENCED,
    rules.WITHOUT_REJECTION,
    rules.SEVERAL_REASONS,
    rules.LIFECYCLE_ONLY,
    rules.MISPLACED,
    rules.OUTCOME_REFUSES,
    rules.NO_HAPPY_PATH,
    scenarios.SHAPE,
    scenarios.UNDECLARED,
    scenarios.UNFIXED,
    scenarios.IDENTITY_MISSING,
    scenarios.SENT,
    scenarios.LIST_MIXED,
    scenarios.LIST_IN_LIST,
    read_models.UNSOURCED,
    actors.MISMATCH,
    actors.NOT_CARRIED,
    actors.DATA_INCOMPLETE,
    fulfilment.FULFILLED_TWICE,
    fulfilment.OUTBOUND,
    fulfilment.ISSUED,
    fulfilment.NAMED_AS_CONTEXT,
    fulfilment.GIVEN_UNRESOLVED,
    fulfilment.CONSUMED_ELSEWHERE,
    fulfilment.NO_SOURCE,
    fulfilment.NO_CAUSE,
    lifecycles.FOREIGN,
    lifecycles.UNREACHABLE,
    lifecycles.ALLOWED_NOWHERE,
)
"""The tool rule of every constraint, in report order."""


def check(model: ContextModel, others: Sequence[OtherContext] = ()) -> list[Violation]:
    """Return every constraint `model` breaks, read beside the repo's other Context models."""
    board = Board(model, tuple(others))
    return [
        *names.names(board),
        *rules.rules(board),
        *scenarios.scenario_constraints(board),
        *read_models.read_model_constraints(board),
        *actors.actors(board),
        *fulfilment.fulfilment(board),
        *lifecycles.lifecycles(board),
    ]
