"""A Big Picture board as the timeline view lays it out (ADR-0052): swimlanes as rows.

Each event takes its own column, in timeline order, and sits in the row of
its swimlane; the rows run in the order the timeline first uses each
swimlane, and the events no swimlane holds yet share one last row, the only
row before the storm's swimlane step. A pivotal event also marks its column
across every row, so the phases it parts can be read down the board. An
event, actor, external system or swimlane an open Hot spot is about is marked
hot. The view takes the board and returns values: nothing here reads a file.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.board_view.stickies import (
    HotSpotView,
    Sticky,
    StickyKind,
    hot_names,
    hot_spot_views,
)

if TYPE_CHECKING:
    from payload.programs.big_picture_board import BigPictureBoard, BoardEvent

NO_SWIMLANE = "No swimlane yet"


@dataclass(frozen=True)
class Swimlane:
    """A row of the timeline: its swimlane's name, and whether an open Hot spot is about it."""

    name: str
    hot: bool


@dataclass(frozen=True)
class Placed:
    """An event at its place, its column in timeline order and its row each from 1.

    `stickies` is the event's own sticky, then its actors', then its external systems'.
    """

    column: int
    row: int
    pivotal: bool
    stickies: tuple[Sticky, ...]

    @property
    def name(self) -> str:
        """The event's name."""
        return self.stickies[0].name


@dataclass(frozen=True)
class Marker:
    """A pivotal event's marker over its column."""

    name: str
    column: int


@dataclass(frozen=True)
class TimelineView:
    """The timeline: its rows by swimlane, its events placed, the pivotal markers, the Hot spots."""

    storm: str
    swimlanes: tuple[Swimlane, ...]
    events: tuple[Placed, ...]
    markers: tuple[Marker, ...]
    hot_spots: tuple[HotSpotView, ...]

    @property
    def columns(self) -> int:
        """How many columns the events take: one each."""
        return len(self.events)


def timeline_view(board: BigPictureBoard) -> TimelineView:
    """Return the board's timeline, laid out for the viewer."""
    hot = hot_names(board.hot_spots)
    names = board.swimlanes
    if any(event.swimlane is None for event in board.events):
        names += (NO_SWIMLANE,)
    rows = {name: row for row, name in enumerate(names, 1)}
    events = tuple(
        Placed(
            column=column,
            row=rows[event.swimlane or NO_SWIMLANE],
            pivotal=event.pivotal,
            stickies=_stickies(event, hot),
        )
        for column, event in enumerate(board.events, 1)
    )
    return TimelineView(
        storm=board.storm,
        swimlanes=tuple(Swimlane(name, name in hot) for name in names),
        events=events,
        markers=tuple(Marker(e.name, e.column) for e in events if e.pivotal),
        hot_spots=hot_spot_views(board.hot_spots),
    )


def _stickies(event: BoardEvent, hot: frozenset[str]) -> tuple[Sticky, ...]:
    """Return the event's sticky, then one per actor and one per external system on it."""
    placed = (
        (StickyKind.EVENT, event.name),
        *((StickyKind.ACTOR, name) for name in event.actors),
        *((StickyKind.EXTERNAL_SYSTEM, name) for name in event.systems),
    )
    return tuple(Sticky(kind, name, hot=name in hot) for kind, name in placed)
