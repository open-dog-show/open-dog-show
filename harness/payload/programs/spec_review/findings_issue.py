"""The Findings issue (HAR-CLOSE-01, HAR-CLOSE-04, HAR-CLOSE-07, ADR-0030, ADR-0044), disposed.

The Spec review raises each hit of its three passes as one numbered item,
F1 on, under its pass's heading, which lists the named dispositions of the
pass's kind. The Feature review's heading follows them: a departure of the
running product from its signed Rules or Scenarios, raised by the human,
is numbered after every item already raised, under the three dispositions
the human debriefs it with. Whoever disposes an item writes one of them after
`Disposition:` on its line, a reason after it if they like. A marker line
names the Spec's Feature ticket, how many items were raised and main's commit
the passes read, so an item deleted from the body is missing, never disposed.
A Gate's hit carries its Suppression-list key, its tool rule and hunk
fingerprint, in a comment on its line, so an item disposed `suppressed` is
disposed only once an entry on main keys it, and is never raised again. The
issue may close only once every raised item carries one of its kind's
dispositions (HAR-CLOSE-07): whether each does is mechanical, so `undisposed`
decides it from the body and the Suppression list.
"""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.candidates.conformance import ROW as CONFORMANCE
from payload.programs.gates.clone import NO_DUPLICATION as CLONE_ROW
from payload.programs.review.dispositions import NamedDisposition, dispositions_of
from payload.programs.runner.handover import StopKind
from payload.programs.suppression_list import KeyedEntry
from payload.programs.translation.check import DRIFT_ROW

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.suppression_list import SuppressionList

MARKER = re.compile(
    r"<!-- harness:findings-issue spec=#(?P<spec>\d+) raised=(?P<raised>\d+)"
    r" commit=(?P<commit>[0-9a-f]+) -->"
)
ITEM = re.compile(r"- \*\*F(?P<number>\d+)\*\* `(?P<row>[^`]+)` `(?P<file>[^`]+)`: (?P<rest>.*)")
KEY = re.compile(r'<!-- key rule="(?P<rule>[^"]+)" hunk="(?P<hunk>sha256:[0-9a-f]+)" -->')
DISPOSED_AS = " — Disposition:"
SUPPRESSED = NamedDisposition(
    "suppressed",
    "the human rules the pair acceptable, with a reason, as a Suppression-list entry "
    "keyed by its hunk, on main before this issue closes",
    settles=True,
)
CLONE_DISPOSITIONS = (
    NamedDisposition(
        "fixed", "the block is extracted once and called from each place", settles=False
    ),
    SUPPRESSED,
    NamedDisposition(
        "stop", "removing the clone needs a broader repair: a Stop to the human", settles=False
    ),
)
DEPARTURE = "HAR-CLOSE-04"
DEPARTURE_DISPOSITIONS = (
    NamedDisposition(
        "defect in a filled region",
        "a Fill decides it wrongly: fixed on its Slice's ticket, an Escape the repair's diff "
        "attributes",
        settles=False,
    ),
    NamedDisposition(
        "defect in the generated shell or an adapter",
        "fixed on the adapter's ticket or in the generator",
        settles=False,
    ),
    NamedDisposition(
        "missing Scenario",
        "no Scenario states what the product should do: a Stop back to the Storm",
        settles=False,
        stops=StopKind.MISSING_SCENARIO,
    ),
)


@dataclass(frozen=True)
class Pass:
    """One heading of the Findings issue: its name, its kind's row, its dispositions.

    The Spec review's three passes, then the Feature review's departures.
    `empty` is the line it holds while nothing is raised under it: a pass has
    run by the time the issue opens, the Feature review not yet.
    """

    heading: str
    row: str
    dispositions: tuple[NamedDisposition, ...]
    empty: str = "No hit."


FEATURE_REVIEW = Pass("Feature review", DEPARTURE, DEPARTURE_DISPOSITIONS, "Nothing raised yet.")
PASSES = (
    Pass("Clones", CLONE_ROW, CLONE_DISPOSITIONS),
    Pass("Drift", DRIFT_ROW, dispositions_of(DRIFT_ROW)),
    Pass("Conformance", CONFORMANCE, dispositions_of(CONFORMANCE)),
    FEATURE_REVIEW,
)
BY_ROW = {found.row: found for found in PASSES}


class FindingsIssueError(Exception):
    """A Findings issue's body cannot take the write; the message names why."""


@dataclass(frozen=True)
class Raised:
    """One hit a pass raises: its kind's row, the file it is on, and why.

    `key` is the Suppression-list key of a Gate's or a script's hit; a drift
    finding, never suppressed, has none. `carrier` is the Gate or script that
    raised it, empty for an item the human raised.
    """

    row: str
    file: str
    reason: str
    key: KeyedEntry | None = None
    carrier: str = ""


@dataclass(frozen=True)
class Departure:
    """A departure the human saw at a Feature review: the Rule or Scenario, and what they saw."""

    where: str
    seen: str


@dataclass(frozen=True)
class Review:
    """What a Findings issue reviews: the Spec's Feature ticket, the context, and main's commit."""

    spec: int
    context: str
    commit: str


@dataclass(frozen=True)
class Item:
    """One raised item as the body holds it: its number, row and file, its disposition, its key."""

    number: int
    row: str
    file: str
    disposition: str
    key: KeyedEntry | None = None


def render(review: Review, raised: Sequence[Raised]) -> str:
    """Return the Findings issue's body: the marker, the frame, then each pass and its items.

    Items are numbered from F1 in pass order, each pass's in the order raised.
    """
    lines = [
        (
            f"<!-- harness:findings-issue spec=#{review.spec} raised={len(raised)}"
            f" commit={review.commit} -->"
        ),
        (
            f"The Spec review of #{review.spec}: the cross-Slice scripts over {review.context} as "
            f"main holds it at `{review.commit}`, once every Slice ticket of the Spec has closed. "
            "Each item is disposed by writing one of its kind's dispositions after `Disposition:` "
            "on its line; the issue closes only once every item is disposed (HAR-CLOSE-07)."
        ),
    ]
    number = 0
    for found in PASSES:
        mine = [hit for hit in raised if hit.row == found.row]
        items_ = []
        for hit in mine:
            number += 1
            items_.append(_item(number, hit))
        lines += ["", *_pass_block(found, items_)]
    return "\n".join(lines) + "\n"


def departed(body: str, departure: Departure) -> tuple[str, int]:
    """Return the body with a Feature-review departure raised last, and the item's number.

    The marker's count rises with it, so HAR-CLOSE-07 holds the issue open
    until the human disposes it.

    Raises:
        FindingsIssueError: the body has lost its marker, or the departure cannot sit in an item.
    """
    where, seen = departure.where.strip(), departure.seen.strip()
    if not where or not seen or "`" in where or "\n" in where or "\n" in seen:
        msg = (
            "a departure's Rule or Scenario and what was seen are each one line, "
            f"neither empty, the first with no backtick: {where!r}"
        )
        raise FindingsIssueError(msg)
    text = body.replace("\r\n", "\n")
    marker = MARKER.search(text)
    if marker is None:
        msg = "the body has lost its marker, so no item can be raised"
        raise FindingsIssueError(msg)
    number = int(marker["raised"]) + 1
    counted = marker.group(0).replace(f" raised={marker['raised']} ", f" raised={number} ")
    lines = (text[: marker.start()] + counted + text[marker.end() :]).rstrip("\n").split("\n")
    item = _item(number, Raised(DEPARTURE, where, seen))
    return "\n".join(_with_item(lines, FEATURE_REVIEW, item)) + "\n", number


def _pass_block(found: Pass, items_: Sequence[str]) -> list[str]:
    lines = [f"## {found.heading} ({found.row})", "", "Its dispositions:", ""]
    lines += [f"- `{named.name}`: {named.meaning}" for named in found.dispositions]
    return [*lines, "", *(["Raised:", "", *items_] if items_ else [found.empty])]


def _with_item(lines: list[str], found: Pass, item: str) -> list[str]:
    """Return the lines with `item` last under the pass's heading, adding the pass when absent."""
    heading = f"## {found.heading} ({found.row})"
    if heading not in lines:
        return [*lines, "", *_pass_block(found, [item])]
    start = lines.index(heading) + 1
    end = next((at for at in range(start, len(lines)) if lines[at].startswith("## ")), len(lines))
    if found.empty in lines[start:end]:
        at = lines.index(found.empty, start, end)
        return [*lines[:at], "Raised:", "", item, *lines[at + 1 :]]
    held = [at for at in range(start, end) if ITEM.fullmatch(lines[at].strip())]
    if not held:
        return [*lines[:end], "", item, *lines[end:]]
    return [*lines[: held[-1] + 1], item, *lines[held[-1] + 1 :]]


def _item(number: int, hit: Raised) -> str:
    return f"- **F{number}** `{hit.row}` `{hit.file}`: {hit.reason}{_key(hit.key)}{DISPOSED_AS}"


def is_findings_issue(body: str) -> bool:
    """Whether an issue's body is a Findings issue's, by its marker."""
    return MARKER.search(body) is not None


def reviewed_spec(body: str) -> int | None:
    """Return the Feature ticket a Findings issue's marker names, or None without a marker."""
    marker = MARKER.search(body)
    return None if marker is None else int(marker["spec"])


def reviewed_commit(body: str) -> str | None:
    """Return main's commit the Spec review's passes read, or None without a marker."""
    marker = MARKER.search(body)
    return None if marker is None else marker["commit"]


def items(body: str) -> tuple[Item, ...]:
    """Return every item line of a Findings issue's body, in its order, with its disposition."""
    found = []
    for line in body.replace("\r\n", "\n").split("\n"):
        matched = ITEM.fullmatch(line.strip())
        if matched is not None:
            _reason, marker, disposition = matched["rest"].rpartition(DISPOSED_AS.strip())
            said = disposition.strip() if marker else ""
            key = KEY.search(matched["rest"])
            keyed = None if key is None else KeyedEntry(key["rule"], matched["file"], key["hunk"])
            found.append(Item(int(matched["number"]), matched["row"], matched["file"], said, keyed))
    return tuple(found)


def undisposed(body: str, suppression: SuppressionList) -> tuple[str, ...]:
    """Return why each raised item is not disposed, one line each; none when every one is.

    An item is disposed when the text after its `Disposition:` starts with one
    of its kind's named dispositions, as a word, case aside; one disposed
    `suppressed` only once `suppression`, the list on main, keys it.
    """
    marker = MARKER.search(body)
    if marker is None:
        return ("the body has lost its marker, so what was raised is unknown",)
    held = {item.number: item for item in items(body)}
    reasons = []
    for number in range(1, int(marker["raised"]) + 1):
        item = held.get(number)
        if item is None:
            reasons.append(f"F{number} was raised and is gone from the body, never disposed")
            continue
        named = disposition_of(item)
        if named is None:
            reasons.append(f"F{number} `{item.file}` awaits one of {_named(item.row)}")
        elif named == SUPPRESSED and (item.key is None or not suppression.holds(item.key)):
            reasons.append(
                f"F{number} `{item.file}` is disposed `suppressed`, "
                "but no Suppression-list entry on main keys its hunk"
            )
    return tuple(reasons)


def disposition_of(item: Item) -> NamedDisposition | None:
    """Return the named disposition the item's line starts with, or None when it names none."""
    kind = BY_ROW.get(item.row)
    if kind is None:
        return None
    said = item.disposition.casefold()
    return next(
        (
            named
            for named in kind.dispositions
            if re.match(rf"{re.escape(named.name.casefold())}\b", said)
        ),
        None,
    )


def _key(key: KeyedEntry | None) -> str:
    return "" if key is None else f' <!-- key rule="{key.rule}" hunk="{key.hunk}" -->'


def _named(row: str) -> str:
    kind = BY_ROW.get(row)
    if kind is None:
        return f"the dispositions of a kind the Spec review raises, not {row}"
    return ", ".join(f"`{named.name}`" for named in kind.dispositions)
