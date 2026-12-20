"""The exhaustive-switch Gate, HAR-GATE-EXHAUST (ADR-0046, ADR-0054): no switch forgets a case.

A union of lifecycle states or rejections is switched on in many functions by
design, and the wrong result Clean Code's one-switch rule guards against is
the case a new variant forgets. So every switch over a finite type, one that
lists its cases (ADR-0067): a literal, a union of literals, an enum, a boolean
or a template of literals, in every source file of either context kind, has a
case per member and no `default` to swallow a new one: a `default` on a
finite type is one hit, a member left out another. A single literal counts,
so an aggregate's switch over its one event is held before its second
arrives. A switch over a type with values beyond any list, a `string`, a
`number`, a template pattern or a simple type such as a branded `Capacity`,
may carry a `default` and need not be exhaustive. The syntax finds the
switches (`typescript/switches.py`) and the type checker says which are over
a finite type and which exhaust it
(`typescript/exhaustiveness.py`), on the pinned tsc
installed at the home, over a scratch copy of every tracked TypeScript file
with each switch probed. Each hit carries the switch's lines as its hunk. A
Gate of the TypeScript Stack profile; it reads the work tree
(`source_files.py`).
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.files import read_bytes
from payload.programs.gates.gate import PRE_PUSH_AND_GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.gates.hunk import read_hunk
from payload.programs.gates.source_files import source_files
from payload.programs.judgement_set.model import ContextKind
from payload.programs.typescript.exhaustiveness import probe, switch_types
from payload.programs.typescript.profile import TypeScriptProfile
from payload.programs.typescript.switches import find_switches

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.gates.source_files import SourceFile
    from payload.programs.typescript.exhaustiveness import SwitchType
    from payload.programs.typescript.switches import Switch

ROW = "HAR-GATE-EXHAUST"
DEFAULT_ON_FINITE = Rule(ROW, "default-on-finite", ROW)
NOT_EXHAUSTIVE = Rule(ROW, "not-exhaustive", ROW)
RULES = (DEFAULT_ON_FINITE, NOT_EXHAUSTIVE)
TYPESCRIPT_FILES = "**/*.ts"


@dataclass(frozen=True)
class Switched:
    """A source file and the switches it holds, in source order."""

    source: SourceFile
    switches: tuple[Switch, ...]


type TypeSwitches = Callable[[Path, Sequence[Switched]], Mapping[str, Sequence[SwitchType]]]
"""What says of each switch at a home whether it is over a finite type and exhausts it, by file."""


def judge(switched: Switched, types: Sequence[SwitchType]) -> list[Hit]:
    """Return a hit per switch over a finite type with a `default` or a member left out."""
    return [
        _hit(switched.source, switch, broken)
        for switch, typed in zip(switched.switches, types, strict=True)
        if (broken := _broken(switch, typed)) is not None
    ]


def _hit(source: SourceFile, switch: Switch, broken: tuple[Rule, str]) -> Hit:
    rule, how = broken
    switched = f"a switch over the finite type `{switch.discriminant}`"
    reason = f"{switched} {how}; a new case must fail the build"
    return rule.hit(source.path, reason, read_hunk(source.text, switch.span))


def _broken(switch: Switch, typed: SwitchType) -> tuple[Rule, str] | None:
    """Return the rule a switch breaks, and how; None for one not finite or exhausting it."""
    if typed.finite and switch.default:
        return DEFAULT_ON_FINITE, "carries a `default`"
    if typed.finite and not typed.exhausted:
        return NOT_EXHAUSTIVE, "leaves a member out"
    return None


def type_checked(home: Path, switched: Sequence[Switched]) -> dict[str, tuple[SwitchType, ...]]:
    """Return each switch's type as the pinned tsc at the home finds it, its file probed.

    Raises:
        ToolError: tsc could not type-check the probed tree.
    """
    probed = {
        item.source.path: probe(item.source.text.encode(), item.switches) for item in switched
    }
    tree = {
        path: content
        for path in git.tracked(home, TYPESCRIPT_FILES)
        if (content := read_bytes(home / path)) is not None
    }
    tree.update({path: found.text for path, found in probed.items()})
    failing = TypeScriptProfile(home).unassignable_lines(tree)
    return {
        path: switch_types(found, {line for file, line in failing if file == path})
        for path, found in probed.items()
    }


def gate(*, type_switches: TypeSwitches = type_checked) -> Gate:
    """Return the Gate that judges every switch at the Diff's home.

    `type_switches` says which switches are over a finite type and exhaust it; it is
    called only when some source file holds a switch. It reads the work tree
    and ignores the range.
    """

    def run(diff: Diff) -> list[Hit]:
        switched = [
            Switched(source, tuple(found))
            for source in source_files(diff.home)
            if (found := find_switches(source.text.encode()))
        ]
        if not switched:
            return []
        types = type_switches(diff.home, switched)
        return [hit for item in switched for hit in judge(item, types[item.source.path])]

    return Gate(ROW, RULES, run, PRE_PUSH_AND_GATE_JOB, context=ContextKind.BOTH)


GATE = gate()
