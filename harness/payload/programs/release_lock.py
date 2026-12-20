"""The Payload lock a release derives (ADR-0049): one derivation, for the installer and its check.

A release is the files the harness's `harness/` holds at a main-line commit,
by their path there. Its lock names the commit, hashes every file where
`placement.py` lands it, and hashes each marked block the install writes: the
`.gitattributes` block, LF on the Payload's own paths; the
`.claude/settings.json` block, the entries of the hook files Claude Code runs,
SessionEnd alone on a capture-only install (`claude_settings.py`); and, on a
full install, the root `AGENTS.md` block rendered from the Payload's
`always-on.md` (ADR-0036). The installer writes this lock; the Install check derives it again
from the harness at the lock's version and compares (HAR-INST-05), so the two
never derive it differently. It takes values and returns values.
"""

from typing import TYPE_CHECKING

from payload.programs.claude_settings import (
    SESSION_END_HOOK,
    STOP_HOOK,
    SettingsError,
    hook_block,
)
from payload.programs.generator.attributes import ATTRIBUTES, payload_lf_rule
from payload.programs.installed_layout import AGENTS, SETTINGS
from payload.programs.payload_lock import LockError, PayloadLock, digest
from payload.programs.placement import placements
from payload.programs.root_file import BODY_PATH, root_block

if TYPE_CHECKING:
    from collections.abc import Mapping


def marked_blocks(files: Mapping[str, bytes], *, capture: bool = False) -> dict[str, str]:
    """Return each marked block the install of `files` writes, by the file that holds it.

    Raises:
        LockError: a full release ships no `always-on.md` to render the root block from,
            or the release lacks a hook file the settings block registers.
    """
    hooks = (SESSION_END_HOOK,) if capture else (STOP_HOOK, SESSION_END_HOOK)
    blocks = {ATTRIBUTES: payload_lf_rule(), SETTINGS: _settings_block(files, hooks)}
    if capture:
        return blocks
    body = files.get(BODY_PATH)
    if body is None:
        msg = f"the release ships no {BODY_PATH}, which the {AGENTS} block is rendered from"
        raise LockError(msg)
    blocks[AGENTS] = root_block(body.decode("utf-8"))
    return blocks


def _settings_block(files: Mapping[str, bytes], hooks: tuple[str, ...]) -> str:
    """Return the block of the hook files' entries; raise LockError on one missing or broken."""
    missing = [path for path in hooks if path not in files]
    if missing:
        msg = f"the release ships no {', '.join(missing)}, which {SETTINGS} registers"
        raise LockError(msg)
    try:
        return hook_block(files[path] for path in hooks)
    except SettingsError as broken:
        msg = f"the release's hook files cannot be registered in {SETTINGS}: {broken}"
        raise LockError(msg) from broken


def derive_lock(version: str, files: Mapping[str, bytes], *, capture: bool = False) -> PayloadLock:
    """Return the lock of installing `files`, by path under `harness/`, at `version`.

    `capture` marks a capture-only install, whose `files` are its capture pieces alone.

    Raises:
        LockError: a full release ships no `always-on.md`, or a hook file is missing.
    """
    placed = placements(files)
    return PayloadLock(
        version,
        {placement.target: digest(files[placement.source]) for placement in placed},
        {
            path: digest(block.encode())
            for path, block in marked_blocks(files, capture=capture).items()
        },
        capture=capture,
    )
