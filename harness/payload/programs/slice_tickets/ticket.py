"""A Slice ticket's body (ADR-0038, ADR-0043): identifiers only, read back by the tracker's readers.

The body names, and never restates, what the implement session loads: the
Slice and its context, its kind, its model files, the Fill files it fills,
its trust ledger entry, the Spec and the journeys it serves, and the
Definition of done it is held to. Rules and Scenarios are not rendered again;
the session reads the model. The regions that serve the Slice and that other
tickets fill are named by the ticket's blocking edges, not in its body. The
Slice-ticket job reads the Slice, the context and the Fill files back from an
open ticket, the gate job the Slice, to hold it to no skip (ADR-0074), and
the frontier the Spec, to take its Feature ticket's place in the effort.
A re-fill ticket, opened by hand until the Slice-ticket job opens it, also
names the Translation branch its pull request merges into on a line of its
own, which the implement action cuts the re-fill's branch from.
Every text here is the target's: it names no harness ADR.
"""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

    from payload.programs.context_constraints.board import SliceKind
    from payload.programs.ledger.rendering import Links

SLICE, CONTEXT, FILLS, SPEC = "- Slice: ", "- Context: ", "- Fill files: ", "- Spec: #"
TRANSLATION = "- Translation branch: "
NO_FILL = "none: no region is this Slice's to fill"
DONE = "a Slice ticket's, which the gate job holds on its pull request"
CODE = re.compile(r"`([^`]+)`")


@dataclass(frozen=True)
class SliceTicket:
    """What one Slice ticket names: its Slice, where its model and code are, what it serves.

    `model_files` are its Context-model file, then the Code-model files it
    reads, each relative to the context's home; `spec` is its Feature ticket.
    """

    slice_: str
    context: str
    kind: SliceKind
    model_files: tuple[str, ...]
    fills: tuple[str, ...]
    ledger_entry: str
    spec: int
    journeys: tuple[str, ...]


@dataclass(frozen=True)
class NamedSlice:
    """What a Slice ticket's body names of its Slice: the Slice, its context, its Fill files.

    `translation` is the Translation branch a re-fill ticket's pull request
    merges into; None for a Slice ticket, whose pull request merges into main.
    """

    slice_: str
    context: str
    fills: tuple[str, ...]
    translation: str | None = None


def body(ticket: SliceTicket, links: Links) -> str:
    """Return the Slice ticket's body, each model file linked, every other path in code."""
    fills = ", ".join(f"`{fill}`" for fill in ticket.fills) or NO_FILL
    lines = [
        f"{SLICE}{ticket.slice_}",
        f"{CONTEXT}{ticket.context}",
        f"- Kind: {ticket.kind} Slice",
        f"- Model files: {', '.join(links.at(path) for path in ticket.model_files)}",
        f"{FILLS}{fills}",
        f"- Trust ledger entry: `{ticket.ledger_entry}`",
        f"{SPEC}{ticket.spec}",
        f"- Journeys: {', '.join(ticket.journeys) or 'none named'}",
        f"- Definition of done: {DONE}",
    ]
    return "\n".join(lines) + "\n"


def named_slice(text: str) -> NamedSlice | None:
    """Return the Slice a Slice ticket's body names, or None for a body that names none."""
    lines = text.replace("\r\n", "\n").split("\n")
    slice_, context, fills, translation = (
        _value(lines, prefix) for prefix in (SLICE, CONTEXT, FILLS, TRANSLATION)
    )
    if not slice_ or not context:
        return None
    branch = translation.strip("`") if translation else None
    return NamedSlice(slice_, context, tuple(CODE.findall(fills or "")), branch)


def named_spec(text: str) -> int | None:
    """Return the Feature ticket a Slice ticket's body names as its Spec, or None for none."""
    spec = _value(text.replace("\r\n", "\n").split("\n"), SPEC)
    return int(spec) if spec and spec.isdigit() else None


def slices_named(bodies: Iterable[str], context: str) -> frozenset[str]:
    """Return each Slice of the context that one of the Slice ticket bodies names."""
    named = (named_slice(text) for text in bodies)
    return frozenset(n.slice_ for n in named if n is not None and n.context == context)


def _value(lines: list[str], prefix: str) -> str | None:
    line = next((line for line in lines if line.startswith(prefix)), None)
    return line.removeprefix(prefix).strip() if line else None
