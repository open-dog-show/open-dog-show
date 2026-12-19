"""The Payload lock (ADR-0049): the installed version and a hash per locked file and marked block.

The installer writes it into the target as `payload-lock.yml` at the root. The
version is the full SHA of the harness main-line commit installed from. Each
file copied verbatim from the Payload is listed by its path in the target with
the SHA-256 of its content, and each marked block the installer writes into a
target file by that file's path with the SHA-256 of the block. Every hash is
taken over content whose CRLF line endings are read as LF, so a Windows
checkout with `core.autocrlf` on is never a difference. A file the lock does
not list is the target's. The text is the same bytes on every run: the paths
sorted, LF line endings. A capture-only install, the Session hook and the
Scoreboard's writer alone on a v1 target before cut-over (ADR-0034), marks its
lock `scope: capture`, so the full install that follows still removes v1. The
Install check is to read it back (#181); a lock of the wrong shape is refused
by name.
"""

import hashlib
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

import yaml

from payload.programs.files import parse_yaml, read_bytes, yaml_text

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

LOCK_FILE = "payload-lock.yml"
HEADER = (
    "# The Payload lock (ADR-0049), written by the installer and never edited: the installed\n"
    "# version, and a hash per locked file and marked block, its line endings read as LF.\n"
)
_SHA = re.compile(r"[0-9a-f]{40}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_KEYS = ("version", "files", "blocks", "scope")
CAPTURE = "capture"


class LockError(Exception):
    """The Payload lock cannot be read: not YAML, or not the lock's shape; the message says how."""


@dataclass(frozen=True)
class PayloadLock:
    """The installed version, each locked file's hash and each marked block's, by target path.

    `capture` marks a capture-only install's lock, the full Payload not yet installed.
    """

    version: str
    files: Mapping[str, str]
    blocks: Mapping[str, str]
    capture: bool = False

    @property
    def paths(self) -> frozenset[str]:
        """Return the path of every file the lock lists, its marked blocks' files not included."""
        return frozenset(self.files)


def digest(content: bytes) -> str:
    """Return the SHA-256 of `content` in hex, its CRLF line endings read as LF."""
    return hashlib.sha256(content.replace(b"\r\n", b"\n")).hexdigest()


def render_lock(lock: PayloadLock) -> str:
    """Return the lock's text: the header, the version, any scope, then files and blocks by path."""
    scope = {"scope": CAPTURE} if lock.capture else {}
    document = {
        "version": lock.version,
        **scope,
        "files": dict(sorted(lock.files.items())),
        "blocks": dict(sorted(lock.blocks.items())),
    }
    return HEADER + yaml_text(document, width=float("inf"))


def read_lock(root: Path) -> PayloadLock | None:
    """Return the Payload lock at a repository's root; None when it holds none.

    Raises:
        LockError: the lock cannot be opened, is not UTF-8, or is not the lock's shape.
    """
    try:
        content = read_bytes(root / LOCK_FILE)
        return None if content is None else parse_lock(content.decode("utf-8"))
    except (OSError, UnicodeDecodeError) as unreadable:
        msg = f"the Payload lock {LOCK_FILE} cannot be read: {unreadable}"
        raise LockError(msg) from unreadable


def parse_lock(text: str) -> PayloadLock:
    """Return the lock `text` holds; raise LockError naming what is wrong with its shape."""
    try:
        document = parse_yaml(text.replace("\r\n", "\n"))
    except yaml.YAMLError as broken:
        msg = f"the Payload lock is not YAML: {broken}"
        raise LockError(msg) from broken
    if not isinstance(document, dict):
        msg = "the Payload lock is not a mapping of version, files and blocks"
        raise LockError(msg)
    unknown = sorted(str(key) for key in document if key not in _KEYS)
    if unknown:
        msg = f"the Payload lock holds keys it does not know: {', '.join(unknown)}"
        raise LockError(msg)
    return PayloadLock(
        _version(document.get("version")),
        _hashes(document.get("files"), "files"),
        _hashes(document.get("blocks"), "blocks"),
        capture=_capture(document.get("scope", None)),
    )


def _version(value: object) -> str:
    if not isinstance(value, str) or not _SHA.fullmatch(value):
        msg = f"the Payload lock's version is no full commit SHA: {value!r}"
        raise LockError(msg)
    return value


def _capture(value: object) -> bool:
    if value not in (None, CAPTURE):
        msg = f"the Payload lock's scope is not {CAPTURE}: {value!r}"
        raise LockError(msg)
    return value == CAPTURE


def _hashes(value: object, key: str) -> dict[str, str]:
    if not isinstance(value, dict):
        msg = f"the Payload lock's {key} is not a mapping of path to hash: {value!r}"
        raise LockError(msg)
    for path, hashed in value.items():
        if not isinstance(path, str) or not isinstance(hashed, str):
            msg = f"the Payload lock's {key} maps {path!r} to {hashed!r}, not a path to a hash"
            raise LockError(msg)
        if not _SHA256.fullmatch(hashed):
            msg = f"the Payload lock's {key} gives {path} a hash that is no SHA-256: {hashed}"
            raise LockError(msg)
    return dict(value)
