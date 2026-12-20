"""What both of the viewer's pages draw: Brandolini's stickies, and the open Hot spots marking them.

A sticky is hot when an open Hot spot is about its name; the page outlines it
and lists the Hot spot above the board.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from payload.programs.gherkin import hot_spot_sentence

if TYPE_CHECKING:
    from collections.abc import Iterable

    from payload.programs.context_model import HotSpot


class StickyKind(StrEnum):
    """What a sticky is on the board; the page colours each kind as Brandolini does."""

    ACTOR = "actor"
    COMMAND = "command"
    AGGREGATE = "aggregate"
    EVENT = "event"
    POLICY = "policy"
    READ_MODEL = "read model"
    EXTERNAL_SYSTEM = "external system"
    DOMAIN_SERVICE = "domain service"

    @property
    def css(self) -> str:
        """The class the page colours the kind by."""
        return self.value.replace(" ", "-")


@dataclass(frozen=True)
class Sticky:
    """One sticky: its kind, its name, the short lines written under it, and whether it is hot."""

    kind: StickyKind
    name: str
    lines: tuple[str, ...] = ()
    hot: bool = False


@dataclass(frozen=True)
class HotSpotView:
    """An open Hot spot as the page lists it: its name, and what it asks of whom."""

    name: str
    sentence: str


def hot_spot_views(hot_spots: Iterable[HotSpot]) -> tuple[HotSpotView, ...]:
    """Return each open Hot spot as the page lists it, in the order it was written."""
    return tuple(HotSpotView(h.name, hot_spot_sentence(h)) for h in hot_spots)


def hot_names(hot_spots: Iterable[HotSpot]) -> frozenset[str]:
    """Return every name an open Hot spot is about."""
    return frozenset(name for h in hot_spots for name in h.about)
