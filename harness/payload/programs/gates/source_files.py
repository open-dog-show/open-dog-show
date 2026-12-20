"""The source files a structure Gate reads (ADR-0046): every TypeScript file git tracks in `src/`.

HAR-GATE-DEP, HAR-GATE-XCTX, HAR-GATE-MODSTATE and HAR-GATE-EXHAUST each
read the work tree at the Diff's home and ignore the range, as the Fill-file
Gates do: a file breaks a structure rule whether or not the Diff touched it,
and the Suppression list keeps what the human ruled acceptable, a Legacy
context's baseline among it. They read every file, generated, Fill and
hand-written alike, in both context kinds, so they ask git rather than the
Region manifest, which a Legacy context has none of. A test file is no
source: it imports a test runner and the fakes by design, and the
canonical layout keeps it under `tests/` anyway. A `.tsx`, `.mts` or `.cts`
file, which tsc compiles too, is no Gate's source yet (#266):
HAR-GATE-SAFETIES fails each one closed for them all.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.files import read_bytes

if TYPE_CHECKING:
    from pathlib import Path

SOURCES = "src/**/*.ts"
TEST_MARKS = (".test.", ".spec.")
TESTS = "tests/"


class SourceFileError(Exception):
    """A source file is not UTF-8 text; the message names the file."""


@dataclass(frozen=True)
class SourceFile:
    """One source file: its path from the home, and the text it holds."""

    path: str
    text: str


def is_source(path: str) -> bool:
    """Whether a tracked TypeScript file under `src/` is a source, not a test file."""
    name = path.rsplit("/", 1)[-1]
    return not any(mark in name for mark in TEST_MARKS)


def is_test(path: str) -> bool:
    """Whether a file is a test file: one under `tests/`, or one a test mark names."""
    return path.startswith(TESTS) or not is_source(path)


def source_files(home: Path) -> list[SourceFile]:
    """Return every source file git tracks under the home's `src/`, sorted, as it reads now.

    A tracked file the work tree no longer holds is skipped.

    Raises:
        SourceFileError: a source file is not UTF-8 text.
    """
    found = []
    for path in filter(is_source, git.tracked(home, SOURCES)):
        content = read_bytes(home / path)
        if content is not None:
            found.append(SourceFile(path, decoded(path, content)))
    return found


def decoded(path: str, content: bytes) -> str:
    """Return a file's bytes as UTF-8 text, the encoding the Emitter writes.

    Raises:
        SourceFileError: the bytes are not UTF-8.
    """
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError as error:
        msg = f"{path} is not UTF-8 text: {error}"
        raise SourceFileError(msg) from error
