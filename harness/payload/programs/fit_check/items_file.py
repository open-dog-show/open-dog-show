"""The items file: where the Fit check leaves its items for the human, and finds their rulings.

The check and the rulings are two runs with the human between them, and the
whole-map proposals cannot be asked again and come back the same, so the
check writes every item to a file the caller names, each numbered and
unruled, and the second run reads it back once every `ruling:` is filled:
fits, domain-modeling or big-picture. The file names the map it was checked
on and the stage it was checked at, so the rulings land there as that
stage's line. Its `label` is for the reader; the item is
read from its kind, capabilities, contexts and reason. The file is scratch,
never committed: the rulings are kept on the map.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from payload.programs.files import read_yaml, yaml_text
from payload.programs.fit_check.items import Item, ItemKind
from payload.programs.fit_check.map_body import Stage
from payload.programs.fit_check.rulings import Ruling
from payload.programs.schemas import Definition, validate

if TYPE_CHECKING:
    from pathlib import Path

ITEMS = Definition("fit-check.schema.json", "items")
HEADER = (
    "# The Fit check's items on map #{map}: rule each `ruling:` fits, domain-modeling or "
    "big-picture.\n"
)


@dataclass(frozen=True)
class RuledItem:
    """One item and the human's ruling on it, None while it is unruled."""

    item: Item
    ruling: Ruling | None


@dataclass(frozen=True)
class RuledItems:
    """The map and stage the items were checked at, and each item with its ruling, in file order."""

    map_number: int
    stage: Stage
    items: tuple[RuledItem, ...]

    @property
    def unruled(self) -> tuple[int, ...]:
        """Return the number of every item with no ruling yet."""
        return tuple(n for n, each in enumerate(self.items, start=1) if each.ruling is None)

    def rulings(self) -> tuple[tuple[Item, Ruling], ...]:
        """Return each item with its ruling, in file order, or raise while one is unruled."""
        if self.unruled:
            msg = f"items {self.unruled} of map #{self.map_number} are unruled"
            raise UnruledError(msg)
        return tuple((each.item, each.ruling) for each in self.items if each.ruling is not None)


class UnruledError(Exception):
    """The rulings were asked for while an item still waits for one."""


def items_text(map_number: int, stage: Stage, items: tuple[Item, ...]) -> str:
    """Return the items file for the items raised on the map at the stage, numbered and unruled."""
    document = {
        "map": map_number,
        "stage": str(stage),
        "items": [_entry(number, item) for number, item in enumerate(items, start=1)],
    }
    return HEADER.format(map=map_number) + yaml_text(document)


def read_items(path: Path) -> RuledItems:
    """Read the items file at `path` and its rulings, or raise naming what is wrong with it."""
    document = read_yaml(path)
    validate(document, ITEMS, path.name)
    found = cast("dict[str, Any]", document)
    items = tuple(_ruled(entry) for entry in found["items"])
    return RuledItems(found["map"], Stage(found["stage"]), items)


def _entry(number: int, item: Item) -> dict[str, object]:
    entry: dict[str, object] = {
        "number": number,
        "kind": str(item.kind),
        "label": item.label,
        "capabilities": list(item.capabilities),
        "contexts": list(item.contexts),
    }
    if item.reason:
        entry["reason"] = item.reason
    return {**entry, "ruling": None}


def _ruled(entry: dict[str, Any]) -> RuledItem:
    item = Item(
        ItemKind(entry["kind"]),
        tuple(entry["capabilities"]),
        tuple(entry["contexts"]),
        entry.get("reason", ""),
    )
    ruling = entry["ruling"]
    return RuledItem(item, None if ruling is None else Ruling(ruling))
