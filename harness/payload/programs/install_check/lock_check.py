"""HAR-INST-05, the Payload lock check (ADR-0049): the tree as the lock says, the lock as derived.

A target never patches its installed Payload. The comparison reads the
target's checked-out tree, offline: a locked file that differs or is missing
is a hit naming it, and so is a marked block that differs or is gone, the
Payload's hook entries in `.claude/settings.json` among them, and so
is a locked path git ignores, which a local run could read while CI never
sees it. Line endings are read as LF on both sides, so a Windows checkout with
`core.autocrlf` on is never a hit, and a file the lock does not list is the
target's own. When the lock itself changed, it is derived again from the
harness at its version (`release_lock.py`): a version off the harness's main
line is one hit on the lock, and every path whose hash differs from the
derived one, or that only one of the two lists, is a hit, so a patch that
rewrote its own hash is red too. It takes values and returns values; the
Install check's program reads the tree and fetches the harness.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.claude_settings import installed_hook_block
from payload.programs.gates.hit import Rule
from payload.programs.generator.attributes import ATTRIBUTES, PAYLOAD_BLOCK, marked_block
from payload.programs.installed_layout import AGENTS, SETTINGS
from payload.programs.payload_lock import LOCK_FILE, digest
from payload.programs.root_file import installed_block

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping

    from payload.programs.gates.hit import Hit
    from payload.programs.payload_lock import PayloadLock

ROW = "HAR-INST-05"
FILE_CHANGED = Rule(ROW, "file-changed", ROW)
FILE_MISSING = Rule(ROW, "file-missing", ROW)
BLOCK_CHANGED = Rule(ROW, "block-changed", ROW)
PATH_IGNORED = Rule(ROW, "path-ignored", ROW)
NOT_DERIVED = Rule(ROW, "lock-not-derived", ROW)
OFF_MAIN = Rule(ROW, "version-off-main", ROW)
RULES = (FILE_CHANGED, FILE_MISSING, BLOCK_CHANGED, PATH_IGNORED, NOT_DERIVED, OFF_MAIN)
# How each file holding a marked block gives the block back, read as LF.
_BLOCK_READERS: Mapping[str, Callable[[str], str | None]] = {
    ATTRIBUTES: lambda text: marked_block(text, PAYLOAD_BLOCK),
    AGENTS: installed_block,
    SETTINGS: installed_hook_block,
}


@dataclass(frozen=True)
class Tree:
    """What the comparison reads of the checked-out tree, for the lock's paths alone.

    `files` holds each locked file's bytes, None when it is missing; `blocks`
    each marked block as its file holds it, None when it holds none or the
    file is missing; `ignored` each locked path git ignores.
    """

    files: Mapping[str, bytes | None]
    blocks: Mapping[str, str | None]
    ignored: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Release:
    """The harness at the lock's version: whether it is on the main line, and the lock derived.

    `lock` is None for a version off the main line, which is never derived.
    """

    on_main: bool
    lock: PayloadLock | None


def tree_blocks(lock: PayloadLock, texts: Mapping[str, str | None]) -> dict[str, str | None]:
    """Return each marked block the lock hashes as `texts`, its files' texts, hold it."""
    return {path: _block(path, texts.get(path)) for path in lock.blocks}


def _block(path: str, text: str | None) -> str | None:
    reader = _BLOCK_READERS.get(path)
    return None if text is None or reader is None else reader(text)


def compare(lock: PayloadLock, tree: Tree) -> list[Hit]:
    """Return a hit per locked file changed, missing or ignored, and per marked block changed."""
    return [*_files(lock, tree), *_blocks(lock, tree), *_ignored(lock, tree)]


def _files(lock: PayloadLock, tree: Tree) -> Iterator[Hit]:
    for path, hashed in sorted(lock.files.items()):
        content = tree.files.get(path)
        if content is None:
            yield FILE_MISSING.hit(path, "the Payload lock lists it and the tree lacks it")
        elif digest(content) != hashed:
            yield FILE_CHANGED.hit(path, "it differs from the installed version; never patch it")


def _blocks(lock: PayloadLock, tree: Tree) -> Iterator[Hit]:
    for path, hashed in sorted(lock.blocks.items()):
        block = tree.blocks.get(path)
        if block is None or digest(block.encode()) != hashed:
            found = "is gone" if block is None else "differs from the installed version"
            yield BLOCK_CHANGED.hit(path, f"the Payload's marked block {found}")


def _ignored(lock: PayloadLock, tree: Tree) -> Iterator[Hit]:
    for path in sorted(tree.ignored & {*lock.paths, *lock.blocks}):
        yield PATH_IGNORED.hit(path, "git ignores a locked path, so CI never sees what runs here")


def rederive(lock: PayloadLock, release: Release) -> list[Hit]:
    """Return a hit if the version is off main, else per path whose hash is not the one derived."""
    if not release.on_main or release.lock is None:
        reason = f"the version {lock.version} is not a commit on the harness's main line"
        return [OFF_MAIN.hit(LOCK_FILE, reason)]
    derived = release.lock
    return [
        *_underived(lock.files, derived.files, "file"),
        *_underived(lock.blocks, derived.blocks, "marked block"),
    ]


def _underived(held: Mapping[str, str], derived: Mapping[str, str], what: str) -> Iterator[Hit]:
    for path in sorted({*held, *derived}):
        if held.get(path) != derived.get(path):
            reason = f"the lock's {what} hash is not the one its version derives"
            yield NOT_DERIVED.hit(path, reason)
