"""The Scoreboard's writer (ADR-0034): one file per record, on the target's `scoreboard` branch.

Seven record kinds, each with its schema in `payload/schemas/<kind>-record.schema.json`:
Ticket, Finding, Escape, Deviation, Session, Touchpoint and Install. Each record
is its own file, named by its key under a folder per kind, so two writers never
contend for one file and rewriting a key replaces its file in a new commit,
never a second file. The writer stamps every record with the Payload version
and whether CI wrote it, holds each stamped record to its kind's schema and
refuses the whole batch before writing any of it. A batch is one commit,
written through the GitHub and git port without a checkout, so the target's
history and work tree carry no measurement. The writer takes no branch: it
writes `scoreboard` alone, a scratch repository's in a test. The branch is read
back whole, every file by its path, by the programs that read records: the
v1 baseline and the nightly roll-up. The Payload
version is the commit the Payload's programs run from, until the installer's
Payload lock names it (ADR-0049).

A schema holds only the columns some program writes. The ticket that builds
a new producer adds its column in the same change, never renaming or
removing one, so a record written before a column existed carries an older
Payload version, and the dashboard compares records only within one version.
"""

import json
import re
import tarfile
from dataclasses import dataclass
from enum import StrEnum
from io import BytesIO
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.files import PAYLOAD
from payload.programs.payload_lock import LOCK_FILE, LockError, read_lock
from payload.programs.schemas import Definition, ModelInvalidError, validate

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from payload.programs.github import GitHub

BRANCH = "scoreboard"
# A v1 pull request's Ticket record is tagged with it, and a figure no source holds is UNKNOWN.
V1 = "v1"
UNKNOWN = "unknown"
# A key is one file name: no folder, no leading dot.
KEY = re.compile(r"[0-9A-Za-z][0-9A-Za-z._-]*")


class Kind(StrEnum):
    """The seven record kinds, each its folder on the branch and its schema."""

    TICKET = "ticket"
    FINDING = "finding"
    ESCAPE = "escape"
    DEVIATION = "deviation"
    SESSION = "session"
    TOUCHPOINT = "touchpoint"
    INSTALL = "install"

    @property
    def schema(self) -> Definition:
        """Return the definition a stamped record of this kind is held to."""
        return Definition(f"{self.value}-record.schema.json", "record")


class ScoreboardError(Exception):
    """A batch of records cannot be written; the message names the record and why."""


@dataclass(frozen=True)
class Stamp:
    """What the writer adds to every record: the Payload version, and whether CI wrote it."""

    payload_version: str
    attested: bool


@dataclass(frozen=True)
class Record:
    """One record before it is stamped: its kind, its key and its fields."""

    kind: Kind
    key: str
    document: Mapping[str, object]

    @property
    def path(self) -> str:
        """Return the record's file on the branch: `<kind>/<key>.json`."""
        return f"{self.kind.value}/{self.key}.json"


def payload_version() -> str:
    """Return the Payload version of the checkout the Payload's programs run from."""
    return version_at(PAYLOAD)


def version_at(payload: Path) -> str:
    """Return the Payload version at `payload`: its repository's lock's, else its commit.

    In a target the Payload lock at the repository's root names the installed
    version, a capture-only lock included, while the target's own commit moves with
    every merge there (ADR-0049). The harness repository has no lock, so the version
    is the commit its programs run from.

    Raises:
        ScoreboardError: the lock cannot be read.
    """
    root = git.toplevel(payload)
    try:
        lock = None if root is None else read_lock(root)
    except LockError as broken:
        msg = f"{LOCK_FILE} names no Payload version to stamp records with: {broken}"
        raise ScoreboardError(msg) from broken
    return git.head(payload) if lock is None else lock.version


def ci_stamp() -> Stamp:
    """Return the stamp of a record CI writes: the Payload version, attested."""
    return Stamp(payload_version(), attested=True)


def stamped(record: Record, stamp: Stamp) -> git.BranchFile:
    """Return the record's file, stamped and held to its kind's schema; keys sorted, LF.

    Raises:
        ScoreboardError: the key is no file name, or the stamped record misfits its schema.
    """
    if not KEY.fullmatch(record.key):
        msg = f"{record.path}: the key {record.key!r} is no file name"
        raise ScoreboardError(msg)
    document = {
        **record.document,
        "kind": record.kind.value,
        "payload_version": stamp.payload_version,
        "attested": stamp.attested,
    }
    try:
        validate(document, record.kind.schema, record.path)
    except ModelInvalidError as misfit:
        raise ScoreboardError(str(misfit)) from misfit
    content = json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    return git.BranchFile(record.path, content.encode("utf-8"))


def files_of(records: Sequence[Record], stamp: Stamp) -> tuple[git.BranchFile, ...]:
    """Return every record's file, stamped and held to its schema, or refuse them all.

    Raises:
        ScoreboardError: a record misfits, or two share a file.
    """
    files = tuple(stamped(record, stamp) for record in records)
    paths = [file.path for file in files]
    shared = sorted({path for path in paths if paths.count(path) > 1})
    if shared:
        msg = f"two records share a file: {', '.join(shared)}"
        raise ScoreboardError(msg)
    return files


def write(github: GitHub, records: Sequence[Record], stamp: Stamp) -> str | None:
    """Commit the records onto `scoreboard` in one commit through the port; return it.

    Nothing is written for no record, which returns None, nor for a batch
    holding one record the writer refuses.

    Raises:
        ScoreboardError: a record misfits its schema or its key, or two share a file.
    """
    files = files_of(records, stamp)
    return github.write_to_branch(BRANCH, files) if files else None


def stored(root: Path) -> dict[str, bytes]:
    """Return every file on `scoreboard` by its path; none before the first record is written.

    `root` is the repository's top. A repository with the remote `origin` reads
    the remote's tip of the branch, fetched first.
    """
    if git.has_origin(root):
        git.fetch_branch(root, BRANCH)
    if not git.resolves(root, f"refs/heads/{BRANCH}"):
        return {}
    with tarfile.open(fileobj=BytesIO(git.archive(root, f"refs/heads/{BRANCH}"))) as tar:
        files = [member for member in tar.getmembers() if member.isfile()]
        return {member.name: _content(tar, member) for member in files}


def _content(tar: tarfile.TarFile, member: tarfile.TarInfo) -> bytes:
    extracted = tar.extractfile(member)
    if extracted is None:
        msg = f"{BRANCH}: {member.name} cannot be read from the branch's tree"
        raise ScoreboardError(msg)
    return extracted.read()
