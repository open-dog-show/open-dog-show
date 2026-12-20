"""Drift findings (HAR-TR-DRIFT, ADR-0027): what the committed Code model holds otherwise.

A re-run re-derives the Code model from the Context models and the ledger and
compares it with the committed one, declaration by declaration: a top-level
section of a `code-model/` document, or one named entry of a section that lists
named declarations, such as one command. A declaration the committed model
holds otherwise, lacks or adds is a drift finding, whether the Context model
changed under it or a hand edit changed it. The Context model wins: the re-run
writes what it derives, and the finding is reported, never suppressed.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from payload.programs.code_model import DIRECTORY

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

WHOLE_FILE = "file"


class Change(StrEnum):
    """How the committed declaration departs from the derived one."""

    CHANGED = "differs from"
    MISSING = "is missing from the committed model, though"
    EXTRA = "is in the committed model, though not in"


@dataclass(frozen=True, order=True)
class Drift:
    """One drift finding: the `code-model/` file, the declaration in it, and how it departs."""

    file: str
    declaration: str
    change: Change

    def __str__(self) -> str:
        """Return the finding as a report line, naming the file and the declaration."""
        return (
            f"{self.file}: the {self.declaration} {self.change} what the Context model"
            " and the ledger derive"
        )


def drift(derived: Mapping[str, object], committed: Mapping[str, object]) -> tuple[Drift, ...]:
    """Return every drift finding between the derived and the committed documents, sorted.

    Both are `code-model/` documents keyed by file name.
    """
    found: list[Drift] = []
    for name in sorted(derived.keys() | committed.keys()):
        file = f"{DIRECTORY}/{name}"
        if name not in committed:
            found.append(Drift(file, WHOLE_FILE, Change.MISSING))
        elif name not in derived:
            found.append(Drift(file, WHOLE_FILE, Change.EXTRA))
        else:
            found += (Drift(file, d, c) for d, c in _sections(derived[name], committed[name]))
    return tuple(sorted(found))


def _sections(derived: object, committed: object) -> Iterator[tuple[str, Change]]:
    """Yield each declaration of two documents that departs, and how."""
    if not (isinstance(derived, dict) and isinstance(committed, dict)):
        if derived != committed:
            yield WHOLE_FILE, Change.CHANGED
        return
    for key in sorted(derived.keys() | committed.keys()):
        if key not in committed:
            yield key, Change.MISSING
        elif key not in derived:
            yield key, Change.EXTRA
        else:
            yield from _section(key, derived[key], committed[key])


def _section(key: str, derived: object, committed: object) -> Iterator[tuple[str, Change]]:
    """Yield the named entries of one section that depart, or the section when it is not named."""
    ours, theirs = _named(derived), _named(committed)
    if ours is None or theirs is None:
        if derived != committed:
            yield key, Change.CHANGED
        return
    for name in sorted(ours.keys() | theirs.keys()):
        declaration = f"{key} {name!r}"
        if name not in theirs:
            yield declaration, Change.MISSING
        elif name not in ours:
            yield declaration, Change.EXTRA
        elif ours[name] != theirs[name]:
            yield declaration, Change.CHANGED


def _named(section: object) -> dict[str, Any] | None:
    """Return a section's entries by name when it lists named declarations, each named once."""
    if not isinstance(section, list) or not all(
        isinstance(entry, dict) and isinstance(entry.get("name"), str) for entry in section
    ):
        return None
    named = {entry["name"]: entry for entry in section}
    return named if len(named) == len(section) else None
