"""The debriefs file (ADR-0041): every persona's debrief, written for the facilitator's triage.

It holds each debrief in the briefs' order: the persona's role, mission and
obstacles, its Walk when it walked, and each proposal by rank beside the Hot
spot it would be, in the Hot spot's own field order with `raised` left for
the facilitator to set. Each persona that gave no debrief follows, with why.
"""

from dataclasses import asdict
from typing import TYPE_CHECKING, Any

from payload.programs.files import yaml_text

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.persona_pass.debrief import Debrief, Proposal
    from payload.programs.persona_pass.wave import Unanswered


def debriefs_text(
    feature: int, debriefs: Sequence[Debrief], unanswered: Sequence[Unanswered]
) -> str:
    """Return the debriefs file: each debrief, then each persona that gave none, in brief order."""
    document: dict[str, Any] = {
        "feature": feature,
        "debriefs": [_debrief_document(debrief) for debrief in debriefs],
    }
    if unanswered:
        document["unanswered"] = [{"role": u.role, "why": u.why} for u in unanswered]
    return yaml_text(document)


def hot_spot_document(proposal: Proposal) -> dict[str, Any]:
    """Return the Hot spot a proposal would be, its fields in the Hot spot's order, no rank."""
    fields = asdict(proposal)
    del fields["rank"]
    fields["about"] = list(proposal.about)
    return fields


def _debrief_document(debrief: Debrief) -> dict[str, Any]:
    document: dict[str, Any] = {
        "role": debrief.role,
        "mission": debrief.mission,
        "proposals": [
            {"rank": p.rank, "hot_spot": hot_spot_document(p)} for p in debrief.proposals
        ],
        "obstacles": debrief.obstacles,
    }
    if debrief.walk:
        document["walk"] = list(debrief.walk)
    return document
