"""HAR-INST-03, the Always-on cap check (ADR-0036): the Payload's contribution under its cap.

What every session loads before its first prompt costs tokens on every request,
so the Payload's contribution to the Always-on layer is capped, a Payload
config value. In the harness's CI the check runs in the Self-test, on the
Payload's own contribution; its twin on a target reads the layer as installed
there (`always_on.installed_contribution`), which the Install check's workflow
runs (#181). A hit names every part with its tokens, so the placement
review a hit forces starts from the largest.
"""

from typing import TYPE_CHECKING

from payload.programs.always_on import total
from payload.programs.gates.hit import Rule

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.always_on import Part
    from payload.programs.gates.hit import Hit

ROW = "HAR-INST-03"
LAYER = "the Payload's Always-on contribution"
OVER_CAP = Rule(ROW, "over-cap", ROW)
RULES = (OVER_CAP,)


def check(parts: Sequence[Part], cap: int) -> list[Hit]:
    """Return one hit when the parts' tokens together exceed `cap`; none at or under it."""
    counted = total(parts)
    if counted <= cap:
        return []
    reason = f"{counted} tokens, over the cap of {cap}: {breakdown(parts)}"
    return [OVER_CAP.hit(LAYER, reason)]


def breakdown(parts: Sequence[Part]) -> str:
    """Return each part's source and tokens, as the hit's reason lists them."""
    return ", ".join(f"{part.source} {part.tokens}" for part in parts)
