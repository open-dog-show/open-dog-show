"""Read models (ADR-0027): every field is carried by a Given event of its Slice's Scenarios.

A read-model field's source is the same-named field of an event the Givens of
its Slice's Scenarios give. A field none of them carries returns the Slice to
its Storm, so the strict model check holds it at the storm's close. A read
model with no Slice has no Scenarios, so none of its fields has a source; it is
reported on `context.yml`. `read_model_sources` and `unsourced` are the one
rule for it: the Draft maps a read model's sources from them, and returns the
Slice to its Storm on the first field `unsourced` names, in `no_source`'s
words.

The Translation's other returns rest on the Context model alone too, and are
not checked here: a field of a policy's issued command that none of its
triggers carries (#333), a Scenario that contradicts its aggregate's lifecycle
(#334), a lifecycle refused with two rejections or with none a Scenario names
(#335), and a Rule naming a declared constraint as its Guarantor with no
invalid-input refusal naming a field (#336). Each would be a constraint of its
own, with its tool rule, its Self-test fixture and its words in the judgement
set, and no planned ticket waits on one, so #330 builds the read model's alone.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.context_constraints.board import (
    CONTEXT_PATH,
    SliceKind,
    first_by_name,
    slice_path,
)
from payload.programs.context_model import GivenEvent
from payload.programs.model_constraints.violation import Violation

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from payload.programs.context_constraints.board import Board
    from payload.programs.context_model import ReadModel, Rule, Scenario, Slice

UNSOURCED = "read-model-field-unsourced"


def read_model_constraints(board: Board) -> list[Violation]:
    """Return a violation per read-model field no Given event of its Slice's Scenarios carries.

    A read model whose name another element holds first is the name check's,
    so it is not checked.
    """
    slices = first_by_name((s.name, s) for s in board.model.slices)
    return [
        v
        for read_model in board.read_models.values()
        if board.kinds[read_model.name] is SliceKind.READ_MODEL
        for v in _unsourced(board, read_model, slices.get(read_model.name))
    ]


@dataclass(frozen=True)
class Source:
    """An event a read model's Scenarios give, with the read model's fields it carries."""

    event: str
    fields: tuple[str, ...]


def read_model_sources(
    board: Board, read_model: ReadModel, ruled: Iterable[tuple[Rule, Scenario]]
) -> tuple[Source, ...]:
    """Return each event the Scenarios' Givens give, once, in Given order, with what it carries.

    A read-model field's source is the same-named field of one of these events;
    an event nothing declares is the Given check's, so it sources nothing.
    """
    given = dict.fromkeys(
        g.event
        for _rule, scenario in ruled
        for g in scenario.given
        if isinstance(g, GivenEvent) and g.event in board.events
    )
    return tuple(
        Source(event, tuple(f for f in read_model.fields if f in board.events[event].fields))
        for event in given
    )


def unsourced(read_model: ReadModel, sources: Iterable[Source]) -> tuple[str, ...]:
    """Return each field of the read model that none of `sources` carries, in field order."""
    carried = {name for source in sources for name in source.fields}
    return tuple(name for name in read_model.fields if name not in carried)


def no_source(field: str) -> str:
    """Return why a read-model field returns its Slice to its Storm, as the Translation says it."""
    return f"field {field!r} is carried by no Given event of its Scenarios"


def _unsourced(board: Board, read_model: ReadModel, slice_: Slice | None) -> Iterator[Violation]:
    lists = f"read model {read_model.name!r} lists"
    if slice_ is None:
        for name in read_model.fields:
            reason = f"{lists} {name!r}, but has no Slice, so no Given event carries it"
            yield Violation(UNSOURCED, CONTEXT_PATH, reason)
        return
    sources = read_model_sources(board, read_model, slice_.ruled_scenarios)
    events = ", ".join(repr(source.event) for source in sources)
    checked = f"checked: {events}" if sources else "they give no declared event"
    for name in unsourced(read_model, sources):
        reason = f"{lists} {name!r}, which no Given event of its Scenarios carries ({checked})"
        yield Violation(UNSOURCED, slice_path(slice_), reason)
