"""The safeties Gate, HAR-GATE-SAFETIES (ADR-0068): no suppression, no lint disable, no `any`.

A value type is kept by its constructor, and three things build one with no
type assertion: a `@ts-expect-error`, `@ts-ignore` or `@ts-nocheck` comment,
an explicit `any`, and an `any` the standard library hands back. Which calls
return `any` changes with the compiler's type definitions, so the Gate follows
the types, not a list of names: the pinned ESLint runs typescript-eslint's
type-aware rules as a command (`profile.lint`), under the safeties config,
which is Payload config, and the Gate reads its report. Each rule's hits map
to CC-G04, "Safeties are not overridden":

- `ts-comment`: a `@ts-expect-error`, `@ts-ignore` or `@ts-nocheck`, each
  banned outright, a described one too;
- `explicit-any`: an `any` written in a type;
- `unsafe-assignment`, `unsafe-argument`, `unsafe-return`,
  `unsafe-member-access` and `unsafe-call`: an `any` used, written or inferred;
- `lint-disable`: an inline ESLint comment, a disable among them, which the
  config makes ineffective, so it neither silences this Gate nor turns off
  the target's own linter unseen.

Any other report with no rule this Gate runs fails closed, as the Gate's
own row (`unlinted`): a file ESLint cannot parse, one typescript-eslint's
project service finds in no tsconfig, which it reports as a parse error,
and a file ESLint made no report on. It reads every TypeScript file git
tracks under the home's `src/` and `tests/`, generated, Fill and
hand-written alike, test files included, in both context kinds; it reads
the work tree and ignores the range, as the structure Gates do. tsc
compiles `.tsx`, `.mts` and `.cts` files too, which no Gate reads yet
(#266): ESLint is given the `.ts` files alone, and each other one is an
`unlinted` hit, for every TypeScript Gate.

A hit on lines carries them as its hunk. One ESLint places on no line, and
one on a file it was not given, carries the file's whole text: a Legacy
baseline then keys the file as it stood, and any edit beyond a line move
or a re-indent raises the hit again, so a baselined file the Gate cannot
read is never edited unseen.
"""

from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.files import read_bytes
from payload.programs.gates.gate import PRE_PUSH_AND_GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.gates.hunk import Span, lines_of, read_hunk
from payload.programs.gates.source_files import decoded, is_test
from payload.programs.judgement_set.model import ContextKind
from payload.programs.typescript import profile

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.typescript.profile import LintedFile, LintMessage

ROW = "HAR-GATE-SAFETIES"
CARRIED = "CC-G04"
TS_COMMENT = Rule(ROW, "ts-comment", CARRIED)
EXPLICIT_ANY = Rule(ROW, "explicit-any", CARRIED)
UNSAFE_ASSIGNMENT = Rule(ROW, "unsafe-assignment", CARRIED)
UNSAFE_ARGUMENT = Rule(ROW, "unsafe-argument", CARRIED)
UNSAFE_RETURN = Rule(ROW, "unsafe-return", CARRIED)
UNSAFE_MEMBER_ACCESS = Rule(ROW, "unsafe-member-access", CARRIED)
UNSAFE_CALL = Rule(ROW, "unsafe-call", CARRIED)
LINT_DISABLE = Rule(ROW, "lint-disable", CARRIED)
UNLINTED = Rule(ROW, "unlinted", ROW)
RULES = (
    TS_COMMENT,
    EXPLICIT_ANY,
    UNSAFE_ASSIGNMENT,
    UNSAFE_ARGUMENT,
    UNSAFE_RETURN,
    UNSAFE_MEMBER_ACCESS,
    UNSAFE_CALL,
    LINT_DISABLE,
    UNLINTED,
)
ESLINT_RULES: Mapping[str, Rule] = MappingProxyType(
    {
        "@typescript-eslint/ban-ts-comment": TS_COMMENT,
        "@typescript-eslint/no-explicit-any": EXPLICIT_ANY,
        "@typescript-eslint/no-unsafe-assignment": UNSAFE_ASSIGNMENT,
        "@typescript-eslint/no-unsafe-argument": UNSAFE_ARGUMENT,
        "@typescript-eslint/no-unsafe-return": UNSAFE_RETURN,
        "@typescript-eslint/no-unsafe-member-access": UNSAFE_MEMBER_ACCESS,
        "@typescript-eslint/no-unsafe-call": UNSAFE_CALL,
    }
)
LEAKED_ANY = "an `any` lets a value past its type's constructor"
WHY: Mapping[Rule, str] = MappingProxyType(
    {
        TS_COMMENT: "a compiler suppression overrides the type checker",
        EXPLICIT_ANY: LEAKED_ANY,
        UNSAFE_ASSIGNMENT: LEAKED_ANY,
        UNSAFE_ARGUMENT: LEAKED_ANY,
        UNSAFE_RETURN: LEAKED_ANY,
        UNSAFE_MEMBER_ACCESS: LEAKED_ANY,
        UNSAFE_CALL: LEAKED_ANY,
        LINT_DISABLE: "an inline lint comment overrides a safety, and this Gate ignores it",
        UNLINTED: "the file went unread, so the Gate fails closed",
    }
)
# ESLint's own report on an inline comment the config's `noInlineConfig` makes ineffective.
INLINE_IGNORED = "has no effect because you have 'noInlineConfig' setting"
MATCHER_HINT = "a matcher nested in an object is written `expect.any(...) as unknown`"
# Every extension tsc compiles; ESLint, and every other TypeScript Gate, reads the first alone.
LINTED_EXTENSION = ".ts"
EXTENSIONS = (LINTED_EXTENSION, ".tsx", ".mts", ".cts")
LINTED = tuple(
    f"{folder}/**/*{extension}" for folder in ("src", "tests") for extension in EXTENSIONS
)

type Lint = Callable[[Path, Sequence[str]], Sequence[LintedFile]]
"""What lints files of a home under the safeties config and returns each file it reported on."""


def linted_paths(home: Path) -> list[str]:
    """Return every TypeScript file git tracks under the home's `src/` and `tests/`, sorted.

    Every extension tsc compiles counts. A tracked file the work tree no longer
    holds is skipped.
    """
    tracked = {path for pattern in LINTED for path in git.tracked(home, pattern)}
    return sorted(path for path in tracked if (home / path).is_file())


def is_linted(path: str) -> bool:
    """Whether ESLint is given a file: one of the extension every TypeScript Gate reads."""
    return path.endswith(LINTED_EXTENSION)


def judge(linted: LintedFile, text: str) -> list[Hit]:
    """Return a hit per report ESLint made on a file whose text is `text`."""
    return [_hit(linted.path, text, message) for message in linted.messages]


def unlinted(path: str, text: str) -> Hit:
    """Return the hit on a file ESLint made no report on, its whole text the hunk.

    A file of an extension no Gate reads is one ESLint was never given.
    """
    if is_linted(path):
        why = "ESLint made no report on it"
    else:
        extension = path[path.rfind(".") :]
        why = f"no Gate reads a `{extension}` file yet"
    return UNLINTED.hit(path, f"{WHY[UNLINTED]}: {why}", whole(text))


def whole(text: str) -> str:
    """Return a file's whole text as a hunk: its lines as a tool numbers them, joined by LF."""
    return "\n".join(lines_of(text))


def rule_of(message: LintMessage) -> Rule:
    """Return the tool rule a report of ESLint's is: an ineffective inline comment, or its rule.

    A parse failure, or any other report with no rule this Gate runs, fails closed.
    """
    if message.rule is None:
        ignored = not message.fatal and INLINE_IGNORED in message.message
        return LINT_DISABLE if ignored else UNLINTED
    return ESLINT_RULES.get(message.rule, UNLINTED)


def _hit(path: str, text: str, message: LintMessage) -> Hit:
    rule = rule_of(message)
    reason = f"{WHY[rule]}: {message.message.rstrip('.')}"
    if rule == UNSAFE_ASSIGNMENT and is_test(path):
        reason = f"{reason}; {MATCHER_HINT}"
    return rule.hit(path, reason, _hunk(text, message))


def _hunk(text: str, message: LintMessage) -> str:
    """Return the lines a report spans; the whole text for one ESLint places on no line."""
    if message.line is None or message.line < 1:
        return whole(text)
    last = message.end_line if message.end_line is not None else message.line
    return read_hunk(text, Span(message.line, max(last, message.line)))


def gate(*, lint: Lint = profile.lint) -> Gate:
    """Return the Gate that lints every tracked file under `src/` and `tests/` at the Diff's home.

    `lint` runs ESLint under the safeties config over the `.ts` files; it is called
    only when there is one. It reads the work tree and ignores the range.

    Raises:
        ToolError: ESLint wrote no report, from `lint`.
        SourceFileError: a file with a hit is not UTF-8 text.
    """

    def run(diff: Diff) -> list[Hit]:
        paths = linted_paths(diff.home)
        given = [path for path in paths if is_linted(path)]
        reported = {linted.path: linted for linted in lint(diff.home, given)} if given else {}
        return [hit for path in paths for hit in _hits(diff.home, path, reported.get(path))]

    return Gate(ROW, RULES, run, PRE_PUSH_AND_GATE_JOB, context=ContextKind.BOTH)


def _hits(home: Path, path: str, linted: LintedFile | None) -> list[Hit]:
    """Return a file's hits, its text read only when it has one."""
    if linted is not None and not linted.messages:
        return []
    content = read_bytes(home / path)
    text = "" if content is None else decoded(path, content)
    return [unlinted(path, text)] if linted is None else judge(linted, text)


GATE = gate()
