"""The lint Gate, HAR-GATE-LINT (ADR-0032): a Legacy context's own linter, where its Diff reaches.

A Legacy context keeps its own rules, and its developers' linter is how it
states them. ADR-0032 has the Gate runner invoke the target's linter and type
checker diff-scoped in a Legacy context; HAR-GATE-TYPES is the type checker's
half, and this Gate is the linter's. It runs the pinned ESLint at the home on
the target's own config, found there as ESLint finds it, over the TypeScript
files HAR-GATE-SAFETIES reads, and each error it reports is a hit on the lines
it spans, its rule and message in the reason. A warning is the target's to
weigh, never a hit. A file ESLint cannot parse is a hit where it says. A
home with no ESLint config of its own has no linter to run, and passes.

Like the type check it reads the work tree and ignores the range: the Claim
scopes it to the files the Diff changed at a Legacy home (`runner/claim.py`),
and the errors before cut-over are the context's baseline (`legacy_baseline`),
held until their lines change. A Gate of the TypeScript Stack profile.
"""

from typing import TYPE_CHECKING

from payload.programs.files import read_bytes
from payload.programs.gates.gate import PRE_PUSH_AND_GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.gates.hunk import Span, read_hunk
from payload.programs.gates.safeties import is_linted, linted_paths, whole
from payload.programs.gates.source_files import decoded
from payload.programs.judgement_set.model import ContextKind
from payload.programs.typescript import profile
from payload.programs.typescript.profile import ERROR

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.typescript.profile import LintedFile, LintMessage

ROW = "HAR-GATE-LINT"
LINT_ERROR = Rule(ROW, "lint-error", ROW)
RULES = (LINT_ERROR,)
# The names ESLint looks a flat config up by, at the folder it runs in.
CONFIGS = tuple(
    f"eslint.config.{extension}" for extension in ("js", "mjs", "cjs", "ts", "mts", "cts")
)

type Lint = Callable[[Path, Sequence[str]], Sequence[LintedFile]]
"""What lints files of a home on the target's own config and returns each file it reported on."""


def has_own_config(home: Path) -> bool:
    """Whether the home holds an ESLint config of the target's own."""
    return any((home / name).is_file() for name in CONFIGS)


def gate(*, lint: Lint = profile.lint_own) -> Gate:
    """Return the Gate that runs the target's own linter over the TypeScript files at the home.

    `lint` runs ESLint on the target's config; it is called only when the home
    has one and a file to give it. It reads the work tree and ignores the range.

    Raises:
        ToolError: ESLint wrote no report, from `lint`.
        SourceFileError: a file with a hit is not UTF-8 text.
    """

    def run(diff: Diff) -> list[Hit]:
        if not has_own_config(diff.home):
            return []
        given = [path for path in linted_paths(diff.home) if is_linted(path)]
        if not given:
            return []
        return [hit for linted in lint(diff.home, given) for hit in _hits(diff.home, linted)]

    return Gate(ROW, RULES, run, PRE_PUSH_AND_GATE_JOB, context=ContextKind.LEGACY)


def _hits(home: Path, linted: LintedFile) -> list[Hit]:
    errors = [message for message in linted.messages if _is_error(message)]
    if not errors:
        return []
    content = read_bytes(home / linted.path)
    text = "" if content is None else decoded(linted.path, content)
    return [_hit(linted.path, text, message) for message in errors]


def _is_error(message: LintMessage) -> bool:
    return message.fatal or message.severity >= ERROR


def _hit(path: str, text: str, message: LintMessage) -> Hit:
    said = message.message.rstrip(".")
    reason = f"the target's linter reports {message.rule}: {said}" if message.rule else said
    if message.line is None or message.line < 1:
        return LINT_ERROR.hit(path, reason, whole(text))
    last = message.end_line if message.end_line is not None else message.line
    return LINT_ERROR.hit(
        path, reason, read_hunk(text, Span(message.line, max(last, message.line)))
    )


GATE = gate()
