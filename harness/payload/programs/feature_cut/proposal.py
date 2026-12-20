"""The proposal file: where the Feature cut leaves its list for the human, and finds approval.

The proposal and the cut are two runs with the human between them, and the
filler's fills cannot be asked again and come back the same, so `propose`
writes them to a file the caller names: what the list is cut from, the
map, or a `/grill-with-docs` thread's file and the Effort ticket its
tickets join, if any; the mechanical features by name; and each Hole
numbered with its options, the filler's choice and reason. A thread's
single feature is proposed too: approving its list is also the human's
ruling on a line keyed to several contexts, and on where a ticket joining
an Effort ticket goes in its order. The human may change a choice to another of its options, must
choose where the filler found none fitting, and approves the list as one
act by setting `approved: true`. The header shows the list the choices
cut, in the order its Feature tickets would open: the filler's at first,
and the human's once `cut` has run on the unapproved file, which writes it
again, so the list approved is one the human has seen. The file is
scratch, never committed: the approved list is kept on the Effort ticket.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from payload.programs.feature_cut.holes import Fill, FilledHole, Hole, HoleKind, misfit
from payload.programs.files import read_yaml, yaml_text
from payload.programs.schemas import Definition, validate

PROPOSAL = Definition("feature-cut.schema.json", "proposal")
HEADER = (
    "# The Feature cut's proposal on {source}. Each Hole's choice starts as the filler's:\n"
    "# change one to another of its options, choose each `null`, and run `cut` to see the list\n"
    "# again; once it is the list you want, set `approved: true` and run `cut` to open it.\n"
    "# The list these choices cut, in the order its Feature tickets would open:\n"
)


class ProposalInvalidError(Exception):
    """The proposal file holds a choice its Hole cannot take; the message names the Hole."""


@dataclass(frozen=True)
class OnMap:
    """A proposal cut from a closed map: the map's issue number."""

    number: int

    @property
    def named(self) -> str:
        """Return the map as the header names it."""
        return f"map #{self.number}"


@dataclass(frozen=True)
class OnThread:
    """A proposal cut from one `/grill-with-docs` thread: its file, and its Effort ticket or None.

    With no Effort ticket its Feature tickets are standalone.
    """

    file: Path
    effort: int | None

    @property
    def named(self) -> str:
        """Return the thread, and where its tickets go, as the header names them."""
        where = "standalone" if self.effort is None else f"under Effort ticket #{self.effort}"
        return f"the thread {self.file.name}, {where}"


@dataclass(frozen=True)
class Proposal:
    """What the list is cut from, whether the human approved, the features and the filled Holes."""

    source: OnMap | OnThread
    approved: bool
    features: tuple[str, ...]
    holes: tuple[FilledHole, ...]


def proposal_text(proposal: Proposal, listing: tuple[str, ...]) -> str:
    """Return the proposal file, its header showing the listing the choices cut."""
    source = proposal.source
    cut_from: dict[str, object] = (
        {"map": source.number}
        if isinstance(source, OnMap)
        else {"thread": source.file.as_posix(), "effort": source.effort}
    )
    document = {
        **cut_from,
        "approved": proposal.approved,
        "features": list(proposal.features),
        "holes": [_entry(number, each) for number, each in enumerate(proposal.holes, start=1)],
    }
    shown = "".join(f"#   {line}\n" for line in listing)
    return HEADER.format(source=source.named) + shown + yaml_text(document)


def read_proposal(path: Path) -> Proposal:
    """Read the proposal file at `path`, or raise naming what is wrong with it."""
    document = read_yaml(path)
    validate(document, PROPOSAL, path.name)
    found = cast("dict[str, Any]", document)
    holes = tuple(_filled(entry, path) for entry in found["holes"])
    source = (
        OnMap(found["map"]) if "map" in found else OnThread(Path(found["thread"]), found["effort"])
    )
    return Proposal(source, found["approved"], tuple(found["features"]), holes)


def _entry(number: int, filled: FilledHole) -> dict[str, object]:
    hole, choice = filled.hole, filled.fill.choice
    written: object = None
    if choice is not None:
        written = list(choice) if hole.kind.many else choice[0]
    return {
        "number": number,
        "kind": str(hole.kind),
        "subject": hole.subject,
        "options": list(hole.options),
        "choice": written,
        "reason": filled.fill.reason,
    }


def _filled(entry: dict[str, Any], path: Path) -> FilledHole:
    hole = Hole(HoleKind(entry["kind"]), entry["subject"], tuple(entry["options"]))
    written = entry["choice"]
    if written is None:
        return FilledHole(hole, Fill(None, entry["reason"]))
    choice = tuple(written) if isinstance(written, list) else (written,)
    why = misfit(hole, choice)
    if isinstance(written, list) != hole.kind.many:
        why = f"{hole.kind} on {hole.subject} takes {'a list' if hole.kind.many else 'one option'}"
    if why:
        msg = f"{path.name}: Hole {entry['number']}: {why}"
        raise ProposalInvalidError(msg)
    return FilledHole(hole, Fill(choice, entry["reason"]))
