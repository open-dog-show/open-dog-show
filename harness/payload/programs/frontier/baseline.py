"""The baseline path read (ADR-0041, ADR-0043): each Slice's place, from its storm's write-up.

The Design storm writes its Slices up in baseline-path order, the branches'
Slices after the path's, and the first batch of each Slice adds its file under
a `Storm-step` trailer naming the write-up. So a Slice's place is where the
first commit carrying that trailer adds its file, in commit order, parents
first; files one commit adds take their names' order. A Slice no such commit
added, a model written by hand or a storm squashed past its trailers, has no
place read, and the frontier orders it by its ticket instead. A place is only
compared with another Slice of the same Feature ticket, so where two storms
of one context fall in the history does not matter.
"""

from typing import TYPE_CHECKING

from payload.programs.context_model import DIRECTORY
from payload.programs.names import kebab
from payload.programs.slice_tickets.ticket import named_slice
from payload.programs.storm_steps import DESIGN_STORM

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from payload.programs.git import Addition
    from payload.programs.github import TrackedIssue

WRITE_UP = next(step.trailer for step in DESIGN_STORM.steps if step.name == "write-up")
SLICE_FILES = f"**/{DIRECTORY}/slices/*.yml"


def places(additions: Sequence[Addition]) -> dict[str, int]:
    """Return each Slice file's place, from 0, by the write-up commits that add it, oldest first."""
    found: dict[str, int] = {}
    for addition in additions:
        if WRITE_UP in addition.trailers:
            for path in addition.paths:
                found.setdefault(path, len(found))
    return found


def slice_path(home: str, slice_: str) -> str:
    """Return the Slice's file, relative to the root, in the context whose home is `home`."""
    folder = f"{home}/" if home else ""
    return f"{folder}{DIRECTORY}/slices/{kebab(slice_)}.yml"


def baseline(
    tickets: Sequence[TrackedIssue], homes: Mapping[str, str], placed: Mapping[str, int]
) -> dict[int, int]:
    """Return each Slice ticket's place, by number, where its Slice's place was read.

    `homes` gives each context's home by its name, relative to the root; a
    ticket naming no Slice, or a context `homes` lacks, has none. The Slice's
    file is found by its name in kebab case, as the storm names it, so a file
    named otherwise has no place.
    """
    found: dict[int, int] = {}
    for ticket in tickets:
        named = named_slice(ticket.body)
        if named is None or named.context not in homes:
            continue
        path = slice_path(homes[named.context], named.slice_)
        if path in placed:
            found[ticket.number] = placed[path]
    return found
