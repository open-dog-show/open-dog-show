"""The type-check Gate, HAR-GATE-TYPES (ADR-0071): the tree type-checks on the pinned tsc.

The pre-push hook used to run the type checker as a bare step, so CI never
held the tree to it: a Scenario test run strips the types, and the other
Gates that start tsc read only the lines they probe. This Gate is the type
check's CI twin. It runs the pinned tsc over the home with its own
`tsconfig.json`, emitting nothing, and each error tsc reports at a file is a
hit on that file, the line as its hunk; the error code and message stay
tsc's to tell, rerun as the reason says. An error at no file, a configuration
error or a run that reported nothing it could read leaves the tree unchecked,
so the run raises and the row is red. It reads the work tree and ignores the
range, in both context kinds: a Legacy context's errors before its cut-over
are its Suppression-list baseline, held until their line changes. A Gate of
the TypeScript Stack profile.
"""

from typing import TYPE_CHECKING

from payload.programs.files import read_bytes
from payload.programs.gates.gate import PRE_PUSH_AND_GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.gates.hunk import Span, read_hunk
from payload.programs.gates.source_files import decoded
from payload.programs.judgement_set.model import ContextKind
from payload.programs.typescript import profile

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit

ROW = "HAR-GATE-TYPES"
TYPE_ERROR = Rule(ROW, "type-error", ROW)
RULES = (TYPE_ERROR,)
REASON = "tsc reports a type error on this line; `tsc --noEmit` at the home names it"

type Located = frozenset[tuple[str, int]]
type TypeCheck = Callable[[Path], Located]
"""What type-checks the tree at a home: each file, from the home, and line it finds an error at."""


def type_errors(home: Path) -> Located:
    """Return each file and line the pinned tsc reports an error at, the tree at `home` checked.

    Raises:
        ToolError: tsc reported an error at no file or in the configuration,
            or failed and reported nothing, so the tree went unchecked.
    """
    run = profile.typecheck(home)
    return frozenset((found.path, found.line) for found in profile.read_diagnostics(run, home))


def gate(*, type_check: TypeCheck = type_errors) -> Gate:
    """Return the Gate that type-checks the tree at the Diff's home.

    `type_check` runs the type checker; the Gate reads the work tree and ignores the range.

    Raises:
        ToolError: from `type_check`, a tree it could not check.
        SourceFileError: a file with an error is not UTF-8 text.
    """

    def run(diff: Diff) -> list[Hit]:
        return [_hit(diff.home, path, line) for path, line in sorted(type_check(diff.home))]

    return Gate(ROW, RULES, run, PRE_PUSH_AND_GATE_JOB, context=ContextKind.BOTH)


def _hit(home: Path, path: str, line: int) -> Hit:
    content = read_bytes(home / path)
    text = "" if content is None else decoded(path, content)
    return TYPE_ERROR.hit(path, REASON, read_hunk(text, Span(line, line)))


GATE = gate()
