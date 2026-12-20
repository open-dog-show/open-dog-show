"""The `.gitattributes` blocks forcing LF: the generator's at the home, the Payload's at the root.

The regenerate-and-compare and ledger Gates read CRLF as LF, which is sound only
while git stores and checks out every compared file as LF. So generation writes
one marked block into the home's `.gitattributes`: a `text eol=lf` line per top
folder and per file at the home that it or the ledger program writes
(ADR-0033). It follows the target's own models, so it is never locked, like the
generated shell (ADR-0049). The installer writes a second block, with its own
markers, into the root's `.gitattributes`: LF on the Payload's own paths, the
same on every target, which the Payload lock hashes. The target's own lines
outside the blocks are never touched, and a block already there is replaced in
place, the other block left as it was, so installing twice writes the same file.
"""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.files import read_bytes, write_text
from payload.programs.payload_lock import LOCK_FILE

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

ATTRIBUTES = ".gitattributes"
BEGIN = "# >>> harness: every file a Gate compares is stored and checked out as LF (ADR-0033)"
END = "# <<< harness"
# The Payload's own paths in a target: its uv project, the runtime copies of its
# skills, rule files and workflows, and the lock.
PAYLOAD_PATHS = (
    ".claude/rules/**",
    ".claude/skills/**",
    ".github/workflows/harness-*.yml",
    "harness/**",
    LOCK_FILE,
)


@dataclass(frozen=True)
class Markers:
    """The first and last line of one marked block."""

    begin: str
    end: str

    @property
    def pattern(self) -> re.Pattern[str]:
        """Return the pattern matching the block, its markers included, in LF text."""
        begin, end = re.escape(self.begin), re.escape(self.end)
        return re.compile(rf"^{begin}\n.*?^{end}\n", re.MULTILINE | re.DOTALL)


GENERATED = Markers(BEGIN, END)
PAYLOAD_BLOCK = Markers(
    "# >>> harness Payload: its files are stored and checked out as LF (ADR-0049)",
    "# <<< harness Payload",
)


def lf_rule(paths: Iterable[str]) -> str:
    """Return the marked block forcing LF on each top folder and each home-level file of `paths`.

    A path ending in `/` names a folder the files will land in.
    """
    patterns = sorted({_pattern(path) for path in paths})
    return _block(GENERATED, patterns)


def payload_lf_rule() -> str:
    """Return the Payload's marked block, forcing LF on the Payload's own paths in a target."""
    return _block(PAYLOAD_BLOCK, PAYLOAD_PATHS)


def _block(markers: Markers, patterns: Iterable[str]) -> str:
    lines = (f"{pattern} text eol=lf\n" for pattern in patterns)
    return "".join([f"{markers.begin}\n", *lines, f"{markers.end}\n"])


def _pattern(path: str) -> str:
    top, _, rest = path.partition("/")
    return f"{top}/**" if rest or path.endswith("/") else top


def with_lf_rule(existing: str | None, rule: str, markers: Markers = GENERATED) -> str:
    """Return `existing` `.gitattributes` text with `rule` in place of its block, or appended."""
    if not existing:
        return rule
    text = existing.replace("\r\n", "\n")
    if markers.pattern.search(text):
        return markers.pattern.sub(lambda _match: rule, text, count=1)
    return text.rstrip("\n") + "\n\n" + rule


def marked_block(text: str, markers: Markers = GENERATED) -> str | None:
    """Return the block `.gitattributes` text holds between `markers`, read as LF; None if none."""
    found = markers.pattern.search(text.replace("\r\n", "\n"))
    return found.group(0) if found else None


def install_lf_rule(home: Path, paths: Iterable[str]) -> None:
    """Write the LF rule for `paths` into the `.gitattributes` at the context's home."""
    existing = read_bytes(home / ATTRIBUTES)
    text = None if existing is None else existing.decode("utf-8")
    write_text(home / ATTRIBUTES, with_lf_rule(text, lf_rule(paths)))
