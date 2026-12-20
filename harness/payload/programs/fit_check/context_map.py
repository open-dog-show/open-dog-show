"""The target's context map, `CONTEXT-MAP.md` at its root: the names of the contexts it holds.

`/domain-modeling` writes the map, and the names sit under its `## Contexts`
heading, one per list item, bulleted or numbered, as the skill's format has it (`- [Ordering](...):
...`), its name in a link, in bold or before a colon, or one per row of a
table, in the first cell, a target's own form. Only a top-level item names a
context: a nested bullet describes one. The section runs to the next heading
of its level or higher, so a `###` group inside it is read too. The header
row and the rule under it name no context. A map whose Contexts section
names none, or that has no such section, cannot be checked against, and is
refused.

The Feature cut reads two more sections. `## Relationships` holds one list
item per relationship, kept as written, its head naming two contexts and
the direction between them: `**Ordering → Fulfillment**` has Ordering
upstream, `←` the other way, and `↔` (or `->`, `<-`, `<->`) each upstream of
the other. A head with no arrow, or naming an end that is no context on the
map, such as `(all)` or a group, gives no direction, and the reader does not
guess one. `## Pivotal events` holds the events that mark the business's
phases, in timeline order, one per list item, the event's name read as a
context's is, out of backticks too; a map without the section records none.
"""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.files import read_bytes

if TYPE_CHECKING:
    from pathlib import Path

MAP_FILE = "CONTEXT-MAP.md"
CONTEXTS = "## Contexts"
RELATIONSHIPS = "## Relationships"
PIVOTAL_EVENTS = "## Pivotal events"
LIST_ITEM = re.compile(r"^(?:[-*]|\d+\.) +(?P<item>.+)$")
LINKED = re.compile(r"^\[(?P<name>[^\]]+)\]")
BOLD = re.compile(r"^\*\*(?P<name>.+?)\*\*")
TABLE_RULE = re.compile(r"^\|?[\s:|-]*-[\s:|-]*$")
SECTION_END = re.compile(r"^#{1,2} ")
ARROW = re.compile(r"\s*(<->|↔|->|→|<-|←)\s*")
BOTH_WAYS, BACKWARD = ("<->", "↔"), ("<-", "←")


class ContextMapError(Exception):
    """The context map names no context the Fit check can read; the message says why."""


@dataclass(frozen=True)
class ContextMap:
    """The context map's text, with LF line endings, and its contexts' names in the map's order.

    `relationships` holds each relationship item as written, `pivotal_events`
    each pivotal event's name in timeline order; a map without the section has none.
    """

    text: str
    contexts: tuple[str, ...]
    relationships: tuple[str, ...] = ()
    pivotal_events: tuple[str, ...] = ()

    def relating(self, context: str) -> tuple[str, ...]:
        """Return each relationship whose head names the context at either end, as written."""
        return tuple(
            relationship
            for relationship in self.relationships
            if any(context in edge for edge in _edges(relationship))
        )

    def upstream_of(self, context: str) -> tuple[str, ...]:
        """Return the contexts a relationship puts upstream of the context, in map order."""
        upstream = (
            up
            for relationship in self.relationships
            for up, down in _edges(relationship)
            if down == context and up != context
        )
        return tuple(dict.fromkeys(upstream))

    def undirected(self) -> tuple[str, ...]:
        """Return each relationship's head that puts no context on the map upstream of another."""
        return tuple(
            _name(relationship)
            for relationship in self.relationships
            if not any(
                up in self.contexts and down in self.contexts for up, down in _edges(relationship)
            )
        )


def read_context_map(root: Path) -> ContextMap | None:
    """Return the context map at the target's root, or None when it has none."""
    found = read_bytes(root / MAP_FILE)
    if found is None:
        return None
    text = found.decode("utf-8").replace("\r\n", "\n")
    relationships = _items(_section(text, RELATIONSHIPS) or [])
    pivotal_events = tuple(_name(item) for item in _items(_section(text, PIVOTAL_EVENTS) or []))
    return ContextMap(text, context_names(text), relationships, pivotal_events)


def context_names(text: str) -> tuple[str, ...]:
    """Return the names the map's Contexts section holds, in order, or raise naming why none."""
    section = _section(text, CONTEXTS)
    if section is None:
        msg = f"{MAP_FILE} has no `{CONTEXTS}` section"
        raise ContextMapError(msg)
    names = (*(_name(item) for item in _items(section)), *_tabled(section))
    if not names:
        msg = f"{MAP_FILE}'s `{CONTEXTS}` section names no context"
        raise ContextMapError(msg)
    return names


def _section(text: str, heading: str) -> list[str] | None:
    """Return the lines under `heading` up to the next `#` or `##` heading; None without it."""
    lines = text.replace("\r\n", "\n").split("\n")
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == heading) + 1
    except StopIteration:
        return None
    section: list[str] = []
    for line in lines[start:]:
        if SECTION_END.match(line):
            break
        section.append(line.rstrip())
    return section


def _items(section: list[str]) -> tuple[str, ...]:
    """Return each top-level list item's text; a nested bullet describes one, and is left out."""
    return tuple(found.group("item") for line in section if (found := LIST_ITEM.match(line)))


def _tabled(section: list[str]) -> tuple[str, ...]:
    rows = [line for line in section if line.startswith("|") and not TABLE_RULE.match(line)]
    return tuple(_name(row.split("|")[1].strip()) for row in rows[1:])


def _name(item: str) -> str:
    """Return the name an item gives: its link or bold text, or what is before `:`, unticked."""
    found = LINKED.match(item) or BOLD.match(item)
    name = found.group("name") if found else item.split(":", 1)[0]
    return name.strip().strip("`").strip()


def _edges(relationship: str) -> tuple[tuple[str, str], ...]:
    """Return the relationship's head as (upstream, downstream) pairs; none for no arrow in it."""
    match [part.strip() for part in ARROW.split(_name(relationship), maxsplit=1)]:
        case [left, arrow, right] if arrow in BOTH_WAYS:
            return ((left, right), (right, left))
        case [left, arrow, right] if arrow in BACKWARD:
            return ((right, left),)
        case [left, _arrow, right]:
            return ((left, right),)
        case _:
            return ()
