"""The Big Picture board (ADR-0052): the storm's scratch file as typed values, parsed once.

The storm commits the board batch by batch on its branch and deletes it in
the close commit, so it is read mid-storm only: every part a later step adds
may still be missing. The scope holds the capabilities framing read off the
storm's ticket, each keyed as it was then and as the distillate keys it now.
The events are listed in timeline order. The proposed features are the
capabilities beyond the scope the human accepted, for the Effort ticket.
Whether the board is complete, and whether its Hot spots are closed, is the
close's board check to decide, not this parse.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from payload.programs.context_model import HotSpot, parse_hot_spot
from payload.programs.files import read_yaml
from payload.programs.schemas import Definition, validate

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

BOARD = Definition("big-picture-board.schema.json", "board")


@dataclass(frozen=True)
class BoardEvent:
    """An event on the timeline: whether it is pivotal, its swimlane, its people and systems."""

    name: str
    pivotal: bool
    swimlane: str | None
    actors: tuple[str, ...]
    systems: tuple[str, ...]


@dataclass(frozen=True)
class ScopeLine:
    """A capability in the storm's scope: its contexts before the storm and now, and its tickets.

    `features` are the Feature tickets cut from it, none before the Feature
    cut; `spans` is the human's ruling that its several contexts are right.
    """

    capability: str
    was: tuple[str, ...]
    contexts: tuple[str, ...]
    features: tuple[int, ...] = ()
    spans: bool = False

    @property
    def moved(self) -> bool:
        """Whether the storm keyed the capability to other contexts than it found it keyed to."""
        return set(self.was) != set(self.contexts)


@dataclass(frozen=True)
class ProposedFeature:
    """A capability beyond the scope the human accepted: its impact and its context."""

    capability: str
    impact: str
    context: str


@dataclass(frozen=True)
class BigPictureBoard:
    """One Big Picture storm's board: its scope, its events in timeline order, its Hot spots."""

    storm: str
    events: tuple[BoardEvent, ...]
    hot_spots: tuple[HotSpot, ...] = ()
    scope: tuple[ScopeLine, ...] = ()
    proposed: tuple[ProposedFeature, ...] = ()

    @property
    def swimlanes(self) -> tuple[str, ...]:
        """The swimlanes named on the events, each once, in the order the timeline first uses."""
        return tuple(dict.fromkeys(e.swimlane for e in self.events if e.swimlane is not None))


def load_board(path: Path) -> BigPictureBoard:
    """Read and parse the board file at `path`, naming the file in any misfit."""
    return parse_board(read_yaml(path), path.name)


def parse_board(document: object, source: str) -> BigPictureBoard:
    """Validate the board document against its schema and return the typed board.

    Raises:
        ModelInvalidError: the document does not fit the schema; names `source`.
    """
    validate(document, BOARD, source)
    board = cast("Mapping[str, Any]", document)
    return BigPictureBoard(
        storm=board["storm"],
        events=tuple(_event(e) for e in board["events"]),
        hot_spots=tuple(parse_hot_spot(h) for h in board.get("hot_spots", ())),
        scope=tuple(_scope_line(line) for line in board.get("scope", ())),
        proposed=tuple(ProposedFeature(**entry) for entry in board.get("proposed", ())),
    )


def timeline_text(board: BigPictureBoard) -> str:
    """Return the board as text a persona reads: its open Hot spots, then each event in order.

    Each event line carries its pivotal mark, its swimlane, its actors and its systems.
    """
    hot_spots = [
        f"- {h.name} (about {', '.join(h.about)}): {h.question}" for h in board.hot_spots
    ] or ["None."]
    events = [f"{number}. {_line(event)}" for number, event in enumerate(board.events, start=1)]
    return (
        "\n".join(
            [
                f"# {board.storm}",
                "",
                "## Open Hot spots",
                "",
                *hot_spots,
                "",
                "## Timeline",
                "",
                *events,
            ]
        )
        + "\n"
    )


def _line(event: BoardEvent) -> str:
    parts = [
        event.name,
        *(["(pivotal)"] if event.pivotal else []),
        *([f"[{event.swimlane}]"] if event.swimlane else []),
        *([f"actors: {', '.join(event.actors)}"] if event.actors else []),
        *([f"systems: {', '.join(event.systems)}"] if event.systems else []),
    ]
    return " ".join(parts)


def _event(document: Mapping[str, Any]) -> BoardEvent:
    return BoardEvent(
        name=document["name"],
        pivotal=document.get("pivotal", False),
        swimlane=document.get("swimlane"),
        actors=tuple(document.get("actors", ())),
        systems=tuple(document.get("systems", ())),
    )


def _scope_line(document: Mapping[str, Any]) -> ScopeLine:
    return ScopeLine(
        capability=document["capability"],
        was=tuple(document["was"]),
        contexts=tuple(document["contexts"]),
        features=tuple(document.get("features", ())),
        spans=document.get("spans", False),
    )
