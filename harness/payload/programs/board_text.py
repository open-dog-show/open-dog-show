"""The board's text rendering (ADR-0041): what `--render` prints and the persona pass reads.

It is the board as the board view lays it out, in Markdown. The open Hot
spots come first, as blockers. Then the board: each group under its title,
with its notes, such as an aggregate's invariants, and its flows read left
to right, the stickies stacked at one step parted by commas. Each sticky,
and each Slice a flow names after it, is written by name, then in brackets
its kind, `hot` when an open Hot spot is about it, and the lines under it,
so the name stands apart from every mark as a persona must quote it. Then
each Slice, in the Gherkin vocabulary of `gherkin`. So a board mid-storm,
with no Slice written yet, still shows its stickies. The same model renders
the same text on every run.
"""

from typing import TYPE_CHECKING

from payload.programs.board_view.board import board_view
from payload.programs.gherkin import hot_spot_sentence, slice_blocks

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from payload.programs.board_view.board import BoardView, Column, Flow, Group, SliceView
    from payload.programs.board_view.stickies import Sticky
    from payload.programs.context_model import ContextModel, HotSpot

BOARD_HEADING = "## The board"
EMPTY = "No sticky is on the board yet."
# The board's groups sit under its heading; each Slice is headed at level 2, under the context's.
GROUP_LEVEL, SLICE_LEVEL = 3, 2


def render(model: ContextModel) -> str:
    """Return the model's rendering: Markdown blocks parted by blank lines, one final newline."""
    board = board_view(model)
    blocks = [f"# {model.name}", *_hot_spots(model.hot_spots), BOARD_HEADING, *_board(board)]
    for slice_ in model.slices:
        blocks += slice_blocks(slice_, model, SLICE_LEVEL)
    return "\n\n".join(blocks) + "\n"


def _hot_spots(hot_spots: Sequence[HotSpot]) -> list[str]:
    if not hot_spots:
        return []
    lines = ["> **Open Hot spots.** Each blocks the storm's close and the Spec's signature.", ">"]
    lines += [f"> - **{h.name}** {hot_spot_sentence(h)}" for h in hot_spots]
    return ["\n".join(lines)]


def _board(view: BoardView) -> list[str]:
    blocks = [] if view.groups else [EMPTY]
    for group in view.groups:
        blocks += _group(group)
    if view.loose_slices:
        blocks.append(_listed("Slices that name no element", map(_slice, view.loose_slices)))
    return blocks


def _group(group: Group) -> list[str]:
    heading = f"{'#' * GROUP_LEVEL} {group.title}"
    notes = [_listed(note.label, note.items) for note in group.notes]
    return [heading, *notes, _listed("Flows", map(_flow, group.flows))]


def _listed(label: str, items: Iterable[str]) -> str:
    return "\n".join([f"{label}:", *(f"- {item}" for item in items)])


def _flow(flow: Flow) -> str:
    line = " → ".join(_column(column) for column in flow.columns)
    return f"{line} — {_slice(flow.slice)}" if flow.slice else line


def _column(column: Column) -> str:
    return ", ".join(_sticky(sticky) for sticky in column)


def _sticky(sticky: Sticky) -> str:
    return _named(sticky.name, _marks(sticky.kind, hot=sticky.hot), sticky.lines)


def _slice(slice_: SliceView) -> str:
    return _named(slice_.name, _marks("Slice", hot=slice_.hot))


def _marks(kind: str, *, hot: bool) -> str:
    return f"{kind}, hot" if hot else kind


def _named(name: str, marks: str, lines: Sequence[str] = ()) -> str:
    """Return `name (marks[: line; line])`."""
    written = f": {'; '.join(lines)}" if lines else ""
    return f"{name} ({marks}{written})"
