"""The compiler-strictness Gate, HAR-GATE-TSCONFIG (ADR-0046, ADR-0049).

What the compiler guarantees about a Fill, readonly state kept, no implicit
`any`, `null` outside a signature that does not name it, an exhaustive
switch over a union, rests on the target's strictness flags, and the
target's `tsconfig.json` is its own file, merged rather than installed
(ADR-0049), so an edit can switch a flag off without touching a Fill. The
dirty Fills that prove the rung-1 rows were reproduced under `--strict`
(ADR-0058), so every flag `--strict` turns on on the pinned TypeScript must be
on. The Gate reads the options as the type checker resolves them, `extends`
followed, and a flag the configuration does not name takes `strict`'s value,
as tsc gives it. Each flag off is a hit on `tsconfig.json`; tsc reports no
span, so a hit has the empty hunk. A home with no Region manifest is a Legacy
context, whose Fills promise nothing, so the Gate does not read it. A Gate
of the TypeScript Stack profile.
"""

from typing import TYPE_CHECKING

from payload.programs.gates.gate import GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.generator.core import MANIFEST
from payload.programs.typescript import profile

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit

ROW = "HAR-GATE-TSCONFIG"
CONFIG = "tsconfig.json"
STRICTNESS_OFF = Rule(ROW, "strictness-off", ROW)
RULES = (STRICTNESS_OFF,)
# Every flag `--strict` turns on in TypeScript 5.9, the Stack profile's pin, which a test holds.
STRICT_FLAGS_OF = "5.9."
STRICT_FLAGS = (
    "alwaysStrict",
    "noImplicitAny",
    "noImplicitThis",
    "strictBindCallApply",
    "strictBuiltinIteratorReturn",
    "strictFunctionTypes",
    "strictNullChecks",
    "strictPropertyInitialization",
    "useUnknownInCatchVariables",
)


def judge(options: Mapping[str, object]) -> list[Hit]:
    """Return a hit per strictness flag the resolved compiler options leave off."""
    strict = options.get("strict") is True
    return [
        STRICTNESS_OFF.hit(CONFIG, f"{flag} is off; the Fill guarantees rest on every strict flag")
        for flag in STRICT_FLAGS
        if options.get(flag, strict) is not True
    ]


def gate(*, show_config: Callable[[Path], Mapping[str, object]] = profile.show_config) -> Gate:
    """Return the Gate that judges the compiler options at the Diff's home.

    `show_config` returns the options a home's `tsconfig.json` resolves to. It
    reads the work tree and ignores the range; a Legacy home has no hit.
    """

    def run(diff: Diff) -> list[Hit]:
        if not (diff.home / MANIFEST).is_file():
            return []
        return judge(show_config(diff.home))

    return Gate(ROW, RULES, run, GATE_JOB)


GATE = gate()
