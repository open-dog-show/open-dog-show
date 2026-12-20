"""The ticket bodies the Journeys skill's decisions write (ADR-0038, ADR-0043).

An accepted journey is named on the Where of every Feature ticket it
crosses, on Where's Journeys line, `- Journeys: <name>, <name>`, which the
Spec projection and the Slice-ticket job read by `named_journeys`; the line
parts names by commas, so a name holding one is refused. The Walking
skeleton is named on the Effort ticket's line `Walking skeleton: <journey>`,
below its map line, which the Slice-ticket job reads by `walking_skeleton`.
Only the six sections above a signed Spec are written; the Spec is kept as
it is. A body is read with LF line endings and written with them.
"""

from typing import TYPE_CHECKING

from payload.programs.feature_cut.tickets import JOURNEYS, WALKING_SKELETON_LINE
from payload.programs.files import lf
from payload.programs.spec_projection.feature import MARKER

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.journeys import Journey

WHERE = "## Where"


class BodyError(Exception):
    """A ticket's body cannot take the line, or a name cannot be written on it; says which."""


def crossing(journeys: Sequence[Journey], feature: str) -> tuple[str, ...]:
    """Return the name of each journey whose `features` name `feature`, in the journeys' order."""
    return tuple(journey.name for journey in journeys if feature in journey.features)


def with_journeys(body: str, names: Sequence[str]) -> str:
    """Return the Feature ticket's body with Where's Journeys line naming `names`, in order.

    The line replaces the one Where holds, the Feature cut's placeholder or an
    earlier list, or is added as Where's last line.

    Raises:
        BodyError: the body above any Spec has no Where section, or a name holds a comma.
    """
    for name in names:
        if "," in name:
            msg = f"the journey `{name}` holds a comma, which parts names on the Journeys line"
            raise BodyError(msg)
    above, marker, spec = lf(body).partition(MARKER)
    lines = above.split("\n")
    if WHERE not in lines:
        msg = f"the Feature ticket has no {WHERE} section to name its journeys on"
        raise BodyError(msg)
    start = lines.index(WHERE) + 1
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines))
    line = f"{JOURNEYS}{', '.join(names)}"
    held = next((i for i in range(start, end) if lines[i].startswith(JOURNEYS)), None)
    if held is not None:
        lines[held] = line
    else:
        last = max((i for i in range(start, end) if lines[i].strip()), default=start)
        lines.insert(last + 1, line)
    return "\n".join(lines) + marker + spec


def with_walking_skeleton(body: str, journey: str) -> str:
    """Return the Effort ticket's body naming `journey` its Walking skeleton.

    The line replaces the one the body holds, or is added as its own
    paragraph below the first line, the map line.
    """
    lines = lf(body).split("\n")
    line = f"{WALKING_SKELETON_LINE}{journey}"
    held = next((i for i, text in enumerate(lines) if text.startswith(WALKING_SKELETON_LINE)), None)
    if held is not None:
        lines[held] = line
    else:
        lines[1:1] = ["", line]
    return "\n".join(lines)
