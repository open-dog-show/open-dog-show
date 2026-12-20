"""The Payload's hook entries in the target's `.claude/settings.json` (#443, ADR-0049).

Claude Code runs a Stop or SessionEnd hook only from a settings file, and the
target may own `.claude/settings.json` already, so the installer merges the
Payload's entries into it beside the target's own keys and entries. The
entries are read from the Payload's hook files (`payload/hooks/claude-*.json`),
each `{"hooks": {<event>: [<group>, ...]}}` as Claude Code reads it, and every
group there runs a Payload program. A group in the settings is the Payload's
when one of its commands runs a Payload program, so a group of the target's
own that runs one is counted as the Payload's, and one patched to run none is
counted as the target's, which leaves the block changed. An install removes
the Payload's groups and appends the current ones after the target's own on
each event: installing twice writes the same file, and an event the Payload
no longer ships is dropped.

The Payload's groups, gathered by event, are the file's marked block: JSON
holds no comment to mark it with, so the block is their canonical text, which
the lock hashes as it hashes the `AGENTS.md` block, and which the Install
check reads back from the file the same way. The rest of the file is the
target's.
"""

import json
from typing import TYPE_CHECKING

from payload.programs.files import lf
from payload.programs.installed_layout import SETTINGS

if TYPE_CHECKING:
    from collections.abc import Iterable

# The Payload's hook files, by path under `harness/`: the capture-only install registers the second.
STOP_HOOK = "payload/hooks/claude-stop.json"
SESSION_END_HOOK = "payload/hooks/claude-session-end.json"
# What every command of a Payload hook runs: a Payload program, as a module of the uv project.
PAYLOAD_COMMAND = "-m payload.programs."
HOOKS = "hooks"

type Groups = dict[str, list[object]]


class SettingsError(Exception):
    """A settings or hook file is not the shape Claude Code reads; the message says which."""


def hook_block(hook_files: Iterable[bytes]) -> str:
    """Return the block of every entry the hook files hold, by event.

    Raises:
        SettingsError: a hook file is no JSON object of hook events, or holds a
            group that runs no Payload program, which no install could find again.
    """
    what = "a Payload hook file"
    groups: Groups = {}
    for content in hook_files:
        for event, entries in _hooks(lf(content.decode("utf-8")), what).items():
            if _own(entries):
                msg = f"{what}'s {event} entry runs no Payload program ({PAYLOAD_COMMAND})"
                raise SettingsError(msg)
            groups.setdefault(event, []).extend(entries)
    return _render({HOOKS: dict(sorted(groups.items()))})


def with_hook_block(existing: str | None, block: str) -> str:
    """Return the target's settings text with the block's entries in place of earlier ones.

    Raises:
        SettingsError: the target's settings are not a JSON object of hook events.
    """
    if not existing or not existing.strip():
        return block
    document = _object(lf(existing), SETTINGS)
    own = _hooks_of(document, SETTINGS)
    merged = {event: _own(entries) for event, entries in own.items()}
    merged = {event: entries for event, entries in merged.items() if entries or not own[event]}
    for event, entries in _hooks(block, "the Payload's block").items():
        merged.setdefault(event, []).extend(entries)
    return _render({**document, HOOKS: merged})


def installed_hook_block(text: str) -> str | None:
    """Return the Payload's block the settings text holds, read as LF; None if it holds none.

    Text that is no JSON object of hook events holds no block.
    """
    try:
        hooks = _hooks(lf(text), SETTINGS)
    except SettingsError:
        return None
    payload = {event: _payloads(entries) for event, entries in sorted(hooks.items())}
    found = {event: entries for event, entries in payload.items() if entries}
    return _render({HOOKS: found}) if found else None


def _render(document: dict[str, object]) -> str:
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def _hooks(text: str, what: str) -> Groups:
    return _hooks_of(_object(text, what), what)


def _object(text: str, what: str) -> dict[str, object]:
    try:
        document = json.loads(text)
    except json.JSONDecodeError as broken:
        msg = f"{what} is not JSON: {broken}"
        raise SettingsError(msg) from broken
    if not isinstance(document, dict):
        msg = f"{what} is not a JSON object"
        raise SettingsError(msg)
    return document


def _hooks_of(document: dict[str, object], what: str) -> Groups:
    hooks = document.get(HOOKS, {})
    if not isinstance(hooks, dict):
        msg = f"{what}'s {HOOKS} is not an object of events"
        raise SettingsError(msg)
    for event, entries in hooks.items():
        if not isinstance(entries, list):
            msg = f"{what}'s {HOOKS} event {event} is not a list of entries"
            raise SettingsError(msg)
    return dict(hooks)


def _own(entries: list[object]) -> list[object]:
    return [entry for entry in entries if not _is_payloads(entry)]


def _payloads(entries: list[object]) -> list[object]:
    return [entry for entry in entries if _is_payloads(entry)]


def _is_payloads(entry: object) -> bool:
    """Whether a group runs a Payload program in one of its commands."""
    commands = entry.get(HOOKS) if isinstance(entry, dict) else None
    if not isinstance(commands, list):
        return False
    return any(
        isinstance(command, dict) and PAYLOAD_COMMAND in str(command.get("command", ""))
        for command in commands
    )
