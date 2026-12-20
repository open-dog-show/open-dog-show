"""The Slice budget count (HAR-CLOSE-03, ADR-0044): an effort's appetite against its signed Slices.

The appetite is a number of Slices, stated in the Effort ticket's Appetite
section; the count reads each signed Spec's Slices by name, since names are
the traceability ids, and counts each distinct name of a context once:
shipped once every signed Spec that lists it has its Slice ticket closed as
completed, otherwise signed but not shipped, its tickets opened or not. A
Feature ticket not yet stormed has no Slices yet, so it is counted only as a
ticket, never estimated. Repair, re-fill, Hot spot and Legacy tickets are no
Slices and never reach the count. No Gate reads it: the human judges the room.
"""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

SLICE_COUNT = re.compile(r"\b(?P<count>\d+)\s+Slices?\b")


@dataclass(frozen=True)
class FeatureSlices:
    """One Feature ticket of the effort as the count reads it.

    `slices` are the Slices its signed Spec lists, None while it is not yet
    stormed; `shipped` those whose Slice ticket closed as completed.
    """

    context: str
    slices: tuple[str, ...] | None
    shipped: frozenset[str]


@dataclass(frozen=True)
class SliceCount:
    """The count: the budget the appetite states, the Slices shipped and signed, the unstormed.

    `signed` counts the Slices signed but not shipped; `unstormed` the Feature
    tickets with no signed Spec.
    """

    budget: int | None
    shipped: int
    signed: int
    unstormed: int

    @property
    def left(self) -> int | None:
        """Return the Slices the budget has left past every signed one, None without a budget."""
        return None if self.budget is None else self.budget - self.shipped - self.signed


def slice_budget(appetite: str) -> int | None:
    """Return the Slice budget the appetite states, `<n> Slices`, or None when it states none."""
    found = SLICE_COUNT.search(appetite)
    return None if found is None else int(found["count"])


def count(budget: int | None, features: Sequence[FeatureSlices]) -> SliceCount:
    """Return the Slice count of the effort's Feature tickets against `budget`."""
    names: dict[tuple[str, str], bool] = {}
    for feature in features:
        for slice_ in feature.slices or ():
            key = (feature.context, slice_)
            names[key] = names.get(key, True) and slice_ in feature.shipped
    shipped = sum(names.values())
    unstormed = sum(feature.slices is None for feature in features)
    return SliceCount(budget, shipped, len(names) - shipped, unstormed)
