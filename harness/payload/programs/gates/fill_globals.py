"""The Fill-file globals Gate, HAR-GATE-FILLGLOBALS (ADR-0046, ADR-0054).

A Fill depends only on its inputs, or a Scenario's Given and When would not
fix its Then, and a projection replayed would not rebuild the same rows; the
clock, randomness, I/O, timers and the process reach it only through a
generated port, which a Scenario controls through its fake. So every Fill
file, a projection's in `application/` as well as those in `domain/`
(ADR-0080), is read for a global other than
ECMAScript's own built-ins (`typescript/ambient.py`), and each is a hit of its
kind's rule, `ambient-host` for a host global no kind names, carrying the
lines it spans as its hunk. A Gate of the TypeScript Stack profile; it reads
the work tree (`fill_files.py`).
"""

from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.gates.fill_files import fill_files
from payload.programs.gates.gate import PRE_PUSH_AND_GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.gates.hunk import read_hunk
from payload.programs.typescript.ambient import Ambient, find_ambient

if TYPE_CHECKING:
    from collections.abc import Mapping

    from payload.programs.gates.fill_files import FillFile
    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit

ROW = "HAR-GATE-FILLGLOBALS"
AMBIENT_TIME = Rule(ROW, "ambient-time", ROW)
AMBIENT_RANDOMNESS = Rule(ROW, "ambient-randomness", ROW)
AMBIENT_IO = Rule(ROW, "ambient-io", ROW)
AMBIENT_TIMER = Rule(ROW, "ambient-timer", ROW)
AMBIENT_PROCESS = Rule(ROW, "ambient-process", ROW)
AMBIENT_HOST = Rule(ROW, "ambient-host", ROW)
AMBIENT_RULES: Mapping[Ambient, Rule] = MappingProxyType(
    {
        Ambient.TIME: AMBIENT_TIME,
        Ambient.RANDOMNESS: AMBIENT_RANDOMNESS,
        Ambient.IO: AMBIENT_IO,
        Ambient.TIMER: AMBIENT_TIMER,
        Ambient.PROCESS: AMBIENT_PROCESS,
        Ambient.HOST: AMBIENT_HOST,
    }
)
RULES = tuple(AMBIENT_RULES.values())


def judge(fill: FillFile) -> list[Hit]:
    """Return a hit per ambient global the Fill file touches."""
    return [
        AMBIENT_RULES[found.kind].hit(
            fill.path,
            f"touches ambient {found.kind} through `{found.detail}`; it comes only through a port",
            read_hunk(fill.text, found.span),
        )
        for found in find_ambient(fill.text.encode("utf-8"))
    ]


def _run(diff: Diff) -> list[Hit]:
    return [hit for fill in fill_files(diff.home) for hit in judge(fill)]


GATE = Gate(ROW, RULES, _run, PRE_PUSH_AND_GATE_JOB)
