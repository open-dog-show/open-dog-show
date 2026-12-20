"""An open orphan's report line (ADR-0061): the generate program writes it, a later step reads it.

An orphan stays in place and red, holding its Translation off main until it is
re-filled, and the generate program names each open one on a line of its
report: the prefix, a space, and a JSON object with the Fill file, its region,
why it no longer fits, the Slices it serves and the commit it was last live at.
`parse_open_orphan` reads a line back, which seam A does today and the gate job
on a PR into the Translation branch will, as that PR's allow list.
"""

import json
from dataclasses import dataclass

from payload.programs.generator.orphans import BrokenFill, Cause

PREFIX = "generate: open orphan"


@dataclass(frozen=True)
class OpenOrphan:
    """An open orphan as its line names it: the orphaned Fill file, and its last live commit."""

    orphan: BrokenFill
    last_live: str | None


def open_orphan_line(open_orphan: OpenOrphan) -> str:
    """Return the report line naming an open orphan, the one `parse_open_orphan` reads."""
    orphan = open_orphan.orphan
    body = {
        "fill": orphan.fill,
        "region": orphan.region,
        "cause": orphan.cause.value,
        "serves": list(orphan.serves),
        "last_live": open_orphan.last_live,
    }
    return f"{PREFIX} {json.dumps(body, separators=(',', ':'))}"


def parse_open_orphan(line: str) -> OpenOrphan | None:
    """Return the open orphan a report line names, or None for any other line."""
    prefix = f"{PREFIX} "
    if not line.startswith(prefix):
        return None
    try:
        body = json.loads(line.removeprefix(prefix))
    except json.JSONDecodeError:
        return None
    match body:
        case {
            "fill": str(fill),
            "region": str(region),
            "cause": str(cause),
            "serves": list(serves),
            "last_live": str() | None as last_live,
        } if cause in Cause and all(isinstance(s, str) for s in serves):
            return OpenOrphan(BrokenFill(region, fill, Cause(cause), tuple(serves)), last_live)
        case _:
            return None
