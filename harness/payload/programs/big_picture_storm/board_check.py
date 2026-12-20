"""The Big Picture close's board check (HAR-BP-03): what keeps a Big Picture storm open.

The close refuses while a Hot spot on the board is open, and while the Fit
check's mechanical signals do not fit over the storm's scope: the board's
scope lines as the distillate keyed them, against the contexts on the
`CONTEXT-MAP.md` it wrote. With no context map there is nothing to fit, and a
scope with no capability fits nothing. A scope line keyed to several contexts
fits once the human ruled that it spans them. Whole-map proposals are not
asked again. The third part of the check, a `Storm-step` commit per mandatory
step, refuses nothing: a missing one is a silent Deviation, read from the
branch's history by `storm_steps`.
"""

from typing import TYPE_CHECKING

from payload.programs.fit_check.items import ItemKind, signals
from payload.programs.fit_check.map_body import Capability

if TYPE_CHECKING:
    from payload.programs.big_picture_board import BigPictureBoard, ScopeLine
    from payload.programs.context_model import HotSpot
    from payload.programs.fit_check.items import Item

NO_MAP = "no `CONTEXT-MAP.md`: the distillate writes it through `/domain-modeling`"
NO_SCOPE = "the board's scope holds no capability to fit"


def refusals(board: BigPictureBoard, contexts: tuple[str, ...] | None) -> tuple[str, ...]:
    """Return why the close refuses, each open Hot spot first; none when the storm may close.

    `contexts` are the names on the context map, None when the target has none.
    """
    return (*(_open(hot_spot) for hot_spot in board.hot_spots), *_misfits(board, contexts))


def _open(hot_spot: HotSpot) -> str:
    ticket = f" (#{hot_spot.ticket})" if hot_spot.ticket is not None else ""
    return f"Hot spot `{hot_spot.name}`{ticket} is open: {hot_spot.question}"


def _misfits(board: BigPictureBoard, contexts: tuple[str, ...] | None) -> tuple[str, ...]:
    if contexts is None:
        return (NO_MAP,)
    if not board.scope:
        return (NO_SCOPE,)
    capabilities = tuple(Capability(line.capability, line.contexts) for line in board.scope)
    spanning = {line.capability for line in board.scope if _spans(line)}
    return tuple(
        f"the Fit check's signal does not fit: {item.label}"
        for item in signals(capabilities, contexts)
        if not _ruled_to_span(item, spanning)
    )


def _spans(line: ScopeLine) -> bool:
    return line.spans and len(line.contexts) > 1


def _ruled_to_span(item: Item, spanning: set[str]) -> bool:
    return item.kind is ItemKind.SEVERAL and set(item.capabilities) <= spanning
