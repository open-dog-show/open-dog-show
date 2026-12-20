"""The crash marker's format (ADR-0022, ADR-0024, ADR-0048): the Generator core's, stack-neutral.

The generated shell logs one line per crash, an exception escaping a Filled
region or a generated guard, or a generated assertion failing, so the crash
script can find it in a run's output whatever the Journey's own Then says. A
line is the marker, a space, and a JSON object naming where the crash happened
and the error. The Emitter renders the marker into the shell's crash wrapper;
`parse_crash` reads a line back, which seam A does today and the crash script
(HAR-GATE-CRASH) will.
"""

import json
import re
from dataclasses import dataclass

MARKER = "harness-crash"
# A terminal's style codes (ANSI select graphic rendition): ESC, `[`, numbers, `m`.
TERMINAL_CODES = re.compile(r"\x1b\[[0-9;]*m")


@dataclass(frozen=True)
class Crash:
    """One crash: the region, guard or assertion it happened in, and the error's message."""

    where: str
    error: str


def crash_line(crash: Crash) -> str:
    """Return the line the crash wrapper's JSON.stringify writes, the one `parse_crash` reads.

    The wrapper spells it in TypeScript; seam A checks the two agree by parsing
    the lines a crashing Fill makes the shell write.
    """
    body = json.dumps({"where": crash.where, "error": crash.error}, separators=(",", ":"))
    return f"{MARKER} {body}"


def parse_crash(line: str) -> Crash | None:
    """Return the crash a log line records, or None for a line that is not a crash line.

    A test runner writing to a colour terminal, as Vitest does on CI, wraps its
    output in terminal style codes, so they are dropped before the line is read.
    """
    prefix = f"{MARKER} "
    plain = TERMINAL_CODES.sub("", line)
    if not plain.startswith(prefix):
        return None
    try:
        body = json.loads(plain.removeprefix(prefix))
    except json.JSONDecodeError:
        return None
    match body:
        case {"where": str(where), "error": str(error)}:
            return Crash(where, error)
        case _:
            return None
