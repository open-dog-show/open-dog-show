"""The post-cut route (ADR-0052): a set-changing boundary Hot spot to a Big Picture storm and back.

A Design storm whose boundary Hot spot would change the set of contexts
pauses, and opens a Big Picture storm ticket under the Effort ticket, or under
its Feature ticket when that is standalone. The ticket asks the Hot spot's
question over its scope: what the Hot spot is about, the paused storm's
context, and the events one step across each edge. Where the Big Picture
storm's close re-keys a capability, the change is posted on the ticket the
storm ticket is a sub-issue of as one comment, and each capability beyond its
scope that the human accepted as a proposed Feature entry, or, on a standalone
Feature ticket, which holds no proposed list, as a line of that comment; the
next Feature review re-cuts the affected Feature tickets whose storm has not
started. Every text here is the
target's: it names no harness ADR.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.feature_review.entries import NewEntry

if TYPE_CHECKING:
    from payload.programs.big_picture_board import ProposedFeature, ScopeLine
    from payload.programs.context_model import HotSpot

ACROSS_EDGES = "- The events one step across each edge from the neighbouring contexts."
STORM_QUESTION = (
    "Run the `big-picture-storm` skill over the scope below. Its distillate goes to "
    "`CONTEXT-MAP.md` and `CONTEXT.md` through `/domain-modeling`, and what it changes in a "
    "Feature ticket's context is posted on this ticket's parent. Keep a boundary broad when "
    "in doubt."
)
ACCEPTED = "**Accepted beyond the scope**, each a Feature ticket of its own:"
RE_CUT = (
    "The next Feature review re-cuts each Feature ticket named here whose storm has not started."
)


@dataclass(frozen=True)
class Paused:
    """The Design storm a Hot spot pauses: its Feature ticket, branch, context and context file."""

    feature: int
    branch: str
    context: str
    context_file: str


@dataclass(frozen=True)
class StormTicket:
    """The Big Picture storm ticket to open: its title and its body."""

    title: str
    body: str


def storm_ticket(hot_spot: HotSpot, paused: Paused) -> StormTicket:
    """Return the Big Picture storm ticket the set-changing boundary Hot spot opens."""
    about = ", ".join(hot_spot.about)
    body = (
        f"## Question\n\n{hot_spot.question} {STORM_QUESTION}\n\n"
        f"## Scope\n\n- Hot spot: `{hot_spot.name}`, about {about}\n"
        f"- Contexts: {paused.context}\n{ACROSS_EDGES}\n\n"
        f"## Paused\n\nThe Design storm of #{paused.feature} is paused on `{paused.branch}`, "
        f"its Hot spot in `{paused.context_file}` there. It resumes at its step 0, "
        "with Where confirmed against the new map, once this storm's pull request merges.\n"
    )
    return StormTicket(f"Big Picture storm: {hot_spot.question}", body)


def marker(storm: int) -> str:
    """Return the hidden line that marks the storm's posting, so a rerun posts it once."""
    return f"<!-- big-picture-storm #{storm} -->"


def result_comment(storm: int, scope: tuple[ScopeLine, ...]) -> str:
    """Return the parent ticket's comment naming each capability the storm re-keyed, if any."""
    moved = [_moved(line) for line in scope if line.moved]
    if not moved:
        return f"{marker(storm)}\nThe Big Picture storm of #{storm} re-keyed no capability.\n"
    lines = "\n".join(moved)
    return (
        f"{marker(storm)}\n**The Big Picture storm of #{storm} re-keyed these capabilities.** "
        f"{RE_CUT}\n\n{lines}\n"
    )


def listed_entries(entries: tuple[NewEntry, ...]) -> str:
    """Return the accepted capabilities as the comment lists them where no proposed list is.

    A standalone Feature ticket holds no proposed list, so the capabilities the
    storm accepted beyond its scope are named on it, each a Feature ticket's to come.
    """
    if not entries:
        return ""
    lines = "\n".join(
        f"- {e.capability} (impact: {e.impact}; context: {e.context}; raised by {e.raised_by})"
        for e in entries
    )
    return f"\n{ACCEPTED}\n\n{lines}\n"


def new_entries(storm: int, proposed: tuple[ProposedFeature, ...]) -> tuple[NewEntry, ...]:
    """Return each accepted capability as a proposed Feature entry the storm raised."""
    raised_by = f"the Big Picture storm of #{storm}"
    return tuple(NewEntry(p.capability, p.impact, p.context, raised_by) for p in proposed)


def _moved(line: ScopeLine) -> str:
    tickets = f" ({', '.join(f'#{n}' for n in line.features)})" if line.features else ""
    was = ", ".join(line.was) or "no context"
    return f"- **{line.capability}**{tickets}: {was} → {', '.join(line.contexts)}"
