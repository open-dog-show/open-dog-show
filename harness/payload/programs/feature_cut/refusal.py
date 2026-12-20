"""The Feature cut's refusal (HAR-CUT-R1): a capability line the Fit check has not cleared.

A line keyed to no context, to a context not on `CONTEXT-MAP.md`, or to
several contexts with no recorded ruling would cut a feature along an
unruled boundary, so the cut refuses the whole map while one is left. These
are the Fit check's signals, and a spanning line is cleared by a Fit check
line that ruled it keyed as it is now, the rule the check before the close
already applies. With no context map every line is unruled. A What list
with no capability is refused too: a map that decided only closes without
a cut.

On the one-session route there is no charting, so no Fit check ruled the
thread's line. Its one capability is refused while it is keyed to no
context, a key the thread itself owes, and needs a Big Picture storm first
while the target has no context map or the line names a context not on
it. A line keyed to several contexts on the map is not refused: the human
rules it by approving the list, one feature per context. A thread is about
one capability, so one holding none, or several, is refused too.
"""

from typing import TYPE_CHECKING

from payload.programs.fit_check.context_map import MAP_FILE
from payload.programs.fit_check.items import signals
from payload.programs.fit_check.rulings import cleared

if TYPE_CHECKING:
    from payload.programs.feature_cut.closed_map import ClosedMap
    from payload.programs.feature_cut.thread import Thread
    from payload.programs.fit_check.context_map import ContextMap
    from payload.programs.fit_check.map_body import CapabilityLine


class CutRefusedError(Exception):
    """The map or thread holds a line the cut refuses, or no line, or several; the message says."""


class StormNeededError(CutRefusedError):
    """The thread's capability is in no known context: a Big Picture storm must place it first."""

    def __init__(self, message: str, capability: CapabilityLine) -> None:
        """Hold why no known context holds it, and the capability line the storm is to place."""
        super().__init__(message)
        self.capability = capability


def refuse_unruled(closed: ClosedMap, context_map: ContextMap | None) -> ContextMap:
    """Return the context map once every line is cleared, or raise `CutRefusedError` naming each.

    Raises:
        CutRefusedError: the What list is empty, the target has no context map,
            or a line is keyed to no context, to one not on the map, or unruled to several.
    """
    number = closed.issue.number
    capabilities = tuple(line.capability for line in closed.lines)
    if not capabilities:
        msg = f"map #{number}'s What list holds no capability: a map that decided only has no cut"
        raise CutRefusedError(msg)
    if context_map is None:
        msg = f"map #{number} cannot be cut: the target has no {MAP_FILE}, so no line is ruled"
        raise CutRefusedError(msg)
    unruled = tuple(
        item.label
        for item in signals(capabilities, context_map.contexts)
        if not cleared(item, closed.fit_check_lines)
    )
    if unruled:
        msg = f"map #{number} holds what no Fit check cleared: {'; '.join(unruled)}"
        raise CutRefusedError(msg)
    return context_map


def refuse_unplaced(thread: Thread, context_map: ContextMap | None) -> ContextMap:
    """Return the context map once the thread's one line is keyed to contexts on it, or raise.

    Raises:
        CutRefusedError: the thread holds no capability or several, or its line
            is keyed to no context.
        StormNeededError: the target has no context map, or the line is keyed to
            a context not on it.
    """
    if not thread.lines:
        msg = "the thread's What list holds no capability: a thread that decided only has no cut"
        raise CutRefusedError(msg)
    if len(thread.lines) > 1:
        msg = (
            f"the thread holds {len(thread.lines)} capabilities and cuts one: "
            "chart an effort of several with `/wayfinder`"
        )
        raise CutRefusedError(msg)
    line = thread.lines[0]
    if not line.contexts:
        msg = (
            f"the thread's {line.name} is keyed to no context: key it to a context on "
            f"{MAP_FILE}, or to the new one it needs"
        )
        raise CutRefusedError(msg)
    if context_map is None:
        msg = f"the target has no {MAP_FILE}, so no context is known for {line.name}"
        raise StormNeededError(msg, line)
    unknown = [context for context in line.contexts if context not in context_map.contexts]
    if unknown:
        names = " and ".join(f"`{context}`" for context in unknown)
        msg = f"{line.name} is keyed to {names}, which is not on {MAP_FILE}"
        raise StormNeededError(msg, line)
    return context_map
