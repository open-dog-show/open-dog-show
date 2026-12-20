"""The module-state Gate, HAR-GATE-MODSTATE (ADR-0046): domain code keeps no module-level state.

A test can be passed by remembering earlier calls, and a module-level mutable
variable is how a call counter does it; domain logic has no use for one,
since its state lives in the aggregate. So every source file in a `domain/`
layer, generated, Fill and hand-written alike, is read for a `let`, a `var`,
a mutable static field or a `const` holding a value TypeScript lets change,
bound at module level (`typescript/module_state.py`),
in both context kinds; each is a hit carrying the lines it spans as its
hunk. A Gate of the TypeScript Stack profile; it reads the work tree
(`source_files.py`).
"""

from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.gates.gate import PRE_PUSH_AND_GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.gates.hunk import read_hunk
from payload.programs.gates.source_files import source_files
from payload.programs.judgement_set.model import ContextKind
from payload.programs.typescript.module_state import ModuleState, find_module_state
from payload.programs.typescript.places import Layer, place_of

if TYPE_CHECKING:
    from collections.abc import Mapping

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.gates.source_files import SourceFile

ROW = "HAR-GATE-MODSTATE"
MODULE_BINDING = Rule(ROW, "module-binding", ROW)
STATIC_FIELD = Rule(ROW, "static-field", ROW)
MUTABLE_CONST = Rule(ROW, "mutable-const", ROW)
STATE_RULES: Mapping[ModuleState, Rule] = MappingProxyType(
    {
        ModuleState.BINDING: MODULE_BINDING,
        ModuleState.STATIC_FIELD: STATIC_FIELD,
        ModuleState.MUTABLE_CONST: MUTABLE_CONST,
    }
)
RULES = tuple(STATE_RULES.values())


def is_domain(path: str) -> bool:
    """Whether a source file sits in a `domain/` layer."""
    place = place_of(path)
    return place is not None and place.layer is Layer.DOMAIN


def judge(source: SourceFile) -> list[Hit]:
    """Return a hit per module-level binding, static field and `const` holding mutable state."""
    return [
        STATE_RULES[found.kind].hit(
            source.path,
            f"{found.kind} `{found.detail}`; domain code keeps no state between calls",
            read_hunk(source.text, found.span),
        )
        for found in find_module_state(source.text.encode("utf-8"))
    ]


def _run(diff: Diff) -> list[Hit]:
    return [
        hit for source in source_files(diff.home) if is_domain(source.path) for hit in judge(source)
    ]


GATE = Gate(ROW, RULES, _run, PRE_PUSH_AND_GATE_JOB, context=ContextKind.BOTH)
