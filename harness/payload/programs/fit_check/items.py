"""What the Fit check raises for the human to rule (ADR-0052), and the signals a program computes.

An item is a mechanical signal (HAR-CHART-02) or a whole-map proposal
(HAR-CHART-03). The signals are what a script sees on the What list against
the context map: no map at all, which is the only signal then, since nothing
is left to rule against; a capability keyed to no context; one keyed to
several; and a context name the map does not hold, raised once with every
capability keyed to it. Each capability's own signals come first, in list
order, then each unknown name's, in the order the list first uses it, so the
same inputs raise the same items in the same order. The human rules each item
(`rulings.py`).
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from payload.programs.fit_check.map_body import Capability


class ItemKind(StrEnum):
    """What an item says is wrong, as the items file writes it."""

    NO_MAP = "no context map"
    NO_CONTEXT = "no context"
    SEVERAL = "several contexts"
    NOT_ON_MAP = "not on the map"
    SPLIT = "split"
    MERGE = "merge"
    NEW = "new context"
    RETIRED = "retired context"


@dataclass(frozen=True)
class Item:
    """One item: its kind, the capabilities and contexts it names, and a proposal's reason."""

    kind: ItemKind
    capabilities: tuple[str, ...]
    contexts: tuple[str, ...]
    reason: str = ""

    @property
    def label(self) -> str:
        """Return the item as a short phrase a Decisions-so-far line and a title can hold."""
        capabilities, contexts = joined(self.capabilities), joined(self.contexts)
        labels = {
            ItemKind.NO_MAP: "no context map",
            ItemKind.NO_CONTEXT: f"{capabilities} keyed to no context",
            ItemKind.SEVERAL: f"{capabilities} keyed to {contexts}",
            ItemKind.NOT_ON_MAP: f"{contexts}, keyed by {capabilities}, not on the map",
            ItemKind.SPLIT: f"split {contexts}",
            ItemKind.MERGE: f"merge {contexts}",
            ItemKind.NEW: f"new context {contexts}",
            ItemKind.RETIRED: f"retire {contexts}",
        }
        return labels[self.kind]


def signals(
    capabilities: tuple[Capability, ...], contexts: tuple[str, ...] | None
) -> tuple[Item, ...]:
    """Return the signals the What list raises against the map's contexts, None for no map.

    An empty list raises nothing: with no capability there is no boundary to find.
    """
    if not capabilities:
        return ()
    if contexts is None:
        return (Item(ItemKind.NO_MAP, (), ()),)
    return (*_per_capability(capabilities), *_unknown_names(capabilities, contexts))


def _per_capability(capabilities: tuple[Capability, ...]) -> tuple[Item, ...]:
    found: list[Item] = []
    for capability in capabilities:
        if not capability.contexts:
            found.append(Item(ItemKind.NO_CONTEXT, (capability.name,), ()))
        elif len(capability.contexts) > 1:
            found.append(Item(ItemKind.SEVERAL, (capability.name,), capability.contexts))
    return tuple(found)


def _unknown_names(
    capabilities: tuple[Capability, ...], contexts: tuple[str, ...]
) -> tuple[Item, ...]:
    unknown = dict.fromkeys(
        name for capability in capabilities for name in capability.contexts if name not in contexts
    )
    return tuple(
        Item(
            ItemKind.NOT_ON_MAP,
            tuple(capability.name for capability in capabilities if name in capability.contexts),
            (name,),
        )
        for name in unknown
    )


def joined(names: tuple[str, ...]) -> str:
    """Return the names as prose: `A`, `A and B`, `A, B and C`."""
    if len(names) < 2:  # noqa: PLR2004 - one name needs no joining word
        return "".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"
