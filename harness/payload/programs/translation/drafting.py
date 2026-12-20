"""What every part of the Draft reads: the indexed Context model, the Judge, types, examples."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.context_model import CommandWhen, Recorded

if TYPE_CHECKING:
    from payload.programs.context_constraints.board import Board
    from payload.programs.context_model import Aggregate, Slice
    from payload.programs.translation.examples import Examples
    from payload.programs.translation.field_types import FieldTypes
    from payload.programs.translation.ledger import Judge


@dataclass(frozen=True)
class Drafting:
    """One Draft's inputs: the board with the repo's other contexts, the Judge, types, examples."""

    board: Board
    judge: Judge
    types: FieldTypes
    examples: Examples

    def slice_of(self, element: str) -> Slice | None:
        """Return the Slice named by `element`, or None when it has none."""
        return next((s for s in self.board.model.slices if s.name == element), None)

    def rules_of(self, element: str) -> tuple[str, ...]:
        """Return the names of the Rules of the Slice named by `element`, in file order."""
        slice_ = self.slice_of(element)
        return () if slice_ is None else tuple(rule.name for rule in slice_.rules)

    def starting_events(self, aggregate: Aggregate) -> frozenset[str]:
        """Return the events that start an instance: marked generated, or recorded on creation."""
        creating = {c.name for c in aggregate.commands if aggregate.identity not in c.fields}
        recorded = {
            outcome.event
            for slice_ in self.board.model.slices
            for _rule, scenario in slice_.ruled_scenarios
            if isinstance(scenario.when, CommandWhen)
            and scenario.when.command in creating
            and isinstance(scenario.then, Recorded)
            for outcome in scenario.then.events
        }
        marked = {e.name for e in aggregate.events if aggregate.identity in e.id_generated}
        return frozenset(recorded | marked)
