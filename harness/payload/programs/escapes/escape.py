"""An Escape (HAR-SELF-01, ADR-0034, ADR-0044): attributed by a program, inside its window.

An Escape is a defect attributed to a merged ticket whose Ticket review
closed green, written by the source that found it. Attribution is no
judgement: a Spec review hit goes to each ticket whose merged diff holds its
file, the location; a repair, of a red Journey or Gate on main or of a
Feature-review departure, to each ticket whose Fill files its diff touches;
a Copilot thread the Verifier upholds and an issue labelled `escape` to the
tickets their pull request closes. The Spec review's and the Feature
review's sources close with the Spec; the other three thirty days after the
ticket's merge, so the last Slice of a Spec gets the exposure of the first.
Each Escape carries two flags: whether its location matches a Finding the
Verifier rejected on the ticket's pull request, a Verifier miss rather than
a reviewer's, and whether the row it breaks was among those a review prompt
offers for the ticket's diff, a reviewer miss rather than the assembler's.
"""

import hashlib
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum
from typing import TYPE_CHECKING

from payload.programs.scoreboard import Kind, Record

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Mapping, Sequence

WINDOW = timedelta(days=30)
DIGEST = 16


class Source(StrEnum):
    """The five sources that find an Escape, as the Escape record names them."""

    SPEC_REVIEW = "spec review"
    RED_ON_MAIN = "red on main"
    COPILOT_THREAD = "copilot thread"
    ESCAPE_LABEL = "escape label"
    FEATURE_REVIEW = "feature review"

    @property
    def closes_with_spec(self) -> bool:
        """Whether the source's window closes with the Spec, not thirty days after the merge."""
        return self in {Source.SPEC_REVIEW, Source.FEATURE_REVIEW}


@dataclass(frozen=True)
class Merged:
    """A merged ticket as attribution reads it.

    `merged_at` is when its last pull request merged and `merge_commit` that
    merge; `changed` every path its merged pull requests changed; `fills`
    the Fill files its Slice ticket lists, none for a ticket of no Slice;
    `tips` every commit of its pull requests, which a Finding record names;
    `text` its body, a Legacy review's intent.
    """

    ticket: int
    merged_at: str
    merge_commit: str
    changed: frozenset[str]
    fills: tuple[str, ...]
    tips: frozenset[str]
    text: str = ""


@dataclass(frozen=True)
class RejectedFinding:
    """A Finding the Verifier disproved or left unproven: the commit reviewed, its file and line."""

    tip: str
    file: str
    line: int | None


@dataclass(frozen=True)
class Escape:
    """One Escape: the ticket, its source, the row and carrier, where, by what, and at which commit.

    `line` is None where the source names a file alone, `found_at` the
    commit the source found it at.
    """

    ticket: int
    source: Source
    row: str
    carrier: str
    file: str
    line: int | None
    attributor: str
    found_at: str
    verifier_rejected: bool = False
    in_prompt: bool = False


def by_number(merged: Iterable[Merged]) -> Mapping[int, Merged]:
    """Return the merged tickets keyed by their number."""
    return {ticket.ticket: ticket for ticket in merged}


def by_location(file: str, merged: Sequence[Merged]) -> tuple[int, ...]:
    """Return each merged ticket whose merged diff holds `file`, by number, sorted."""
    return tuple(sorted(ticket.ticket for ticket in merged if file in ticket.changed))


def by_repair(changed: Collection[str], merged: Sequence[Merged]) -> tuple[tuple[int, str], ...]:
    """Return each merged ticket whose Fill files the repair's diff touches, with the first one.

    Sorted by ticket; the Fill file is the first, in path order, the repair touched.
    """
    found = []
    for ticket in merged:
        touched = sorted(fill for fill in ticket.fills if fill in changed)
        if touched:
            found.append((ticket.ticket, touched[0]))
    return tuple(sorted(found))


def inside_window(merged_at: str, found_at: str) -> bool:
    """Whether a find at `found_at` lies within thirty days of a merge at `merged_at`.

    A ticket with no merge time has merged nowhere, so no window is open.
    """
    if not merged_at:
        return False
    merged, found = _moment(merged_at), _moment(found_at)
    return merged <= found <= merged + WINDOW


def _moment(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


@dataclass(frozen=True)
class Reviewed:
    """What a ticket's Ticket review saw: the Findings its Verifier rejected, the rows offered."""

    rejected: tuple[RejectedFinding, ...]
    prompted: frozenset[str]


def reviewed(
    rejected: Sequence[RejectedFinding], merged: Merged, prompted: frozenset[str]
) -> Reviewed:
    """Return what the merged ticket's review saw: the rejected Findings on its pull requests."""
    return Reviewed(tuple(f for f in rejected if f.tip in merged.tips), prompted)


def flagged(escape: Escape, seen: Reviewed) -> Escape:
    """Return the Escape with its two flags set from what its ticket's review saw.

    A Finding or an Escape with no line matches by its file alone.
    """
    missed = any(
        finding.file == escape.file
        and (finding.line is None or escape.line is None or finding.line == escape.line)
        for finding in seen.rejected
    )
    return replace(escape, verifier_rejected=missed, in_prompt=escape.row in seen.prompted)


def record(escape: Escape) -> Record:
    """Return the Escape's record, keyed by its ticket, its source and a digest of where it is.

    The same Escape found again rewrites its own record.
    """
    where = "\n".join((escape.source, escape.row, escape.file, str(escape.line), escape.found_at))
    digest = hashlib.sha256(where.encode("utf-8")).hexdigest()[:DIGEST]
    key = f"{escape.ticket}-{escape.source.replace(' ', '-')}-{digest}"
    return Record(
        Kind.ESCAPE,
        key,
        {
            "ticket": escape.ticket,
            "source": escape.source.value,
            "row": escape.row,
            "carrier": escape.carrier,
            "file": escape.file,
            "line": escape.line,
            "attributor": escape.attributor,
            "found_at": escape.found_at,
            "verifier_rejected": escape.verifier_rejected,
            "in_prompt": escape.in_prompt,
        },
    )
