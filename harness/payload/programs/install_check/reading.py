"""What the Install check reads (ADR-0049): the target's tree, the harness at a version.

The tree is read from the target's checked-out work tree, offline, and the
lock through `payload_lock.read_lock`. The harness is read only when the lock
changed: its `main` is fetched from `harness`, a URL or a path, into a scratch
repository, and a version on that line is exported whole from the harness's
`harness/` folder, so its lock is derived as the installer derived it. A
version not on `main` is never fetched, so it is never derived.
"""

import tarfile
from io import BytesIO
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.files import read_bytes
from payload.programs.install_check.lock_check import Release, Tree, tree_blocks
from payload.programs.release_lock import derive_lock

if TYPE_CHECKING:
    from pathlib import Path

    from payload.programs.payload_lock import PayloadLock

# The harness repository's folder holding the Payload and its uv project.
TREE = "harness"
MAIN_REF = "refs/remotes/harness/main"


def read_tree(root: Path, lock: PayloadLock) -> Tree:
    """Return what the tree at `root` holds of the lock's files and blocks, and what git ignores."""
    texts = {path: _text(root / path) for path in lock.blocks}
    listed = sorted({*lock.files, *lock.blocks})
    return Tree(
        {path: read_bytes(root / path) for path in lock.files},
        tree_blocks(lock, texts),
        frozenset(git.ignored(root, listed)),
    )


def _text(path: Path) -> str | None:
    content = read_bytes(path)
    return None if content is None else content.decode("utf-8", errors="replace")


def fetch_release(harness: str, version: str, scratch: Path) -> Release:
    """Fetch the harness's `main` into `scratch` and derive the lock at `version` on it.

    `scratch` is an empty folder; it becomes a repository holding what was fetched.

    Raises:
        GitError: the harness cannot be fetched.
        LockError: the version's release ships no `always-on.md`.
    """
    git.init(scratch)
    git.fetch_ref(scratch, harness, f"+refs/heads/{git.MAIN}:{MAIN_REF}")
    if not (git.resolves(scratch, version) and git.is_ancestor(scratch, version, MAIN_REF)):
        return Release(on_main=False, lock=None)
    return Release(on_main=True, lock=derive_lock(version, release_files(scratch, version)))


def release_files(scratch: Path, version: str) -> dict[str, bytes]:
    """Return every file the harness's `harness/` holds at `version`, by its path there."""
    archived = git.archive(scratch, f"{version}:{TREE}")
    with tarfile.open(fileobj=BytesIO(archived)) as tar:
        return {
            member.name: _content(tar, member) for member in tar.getmembers() if member.isfile()
        }


def _content(tar: tarfile.TarFile, member: tarfile.TarInfo) -> bytes:
    extracted = tar.extractfile(member)
    if extracted is None:
        msg = f"{member.name} cannot be read from the harness's archive"
        raise git.GitError(msg)
    return extracted.read()
