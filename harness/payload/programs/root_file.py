"""The Payload's block in the target's root `AGENTS.md`, and the one-line `CLAUDE.md` (ADR-0036).

The root file of the Always-on layer is `AGENTS.md`, which Copilot and Cline
read; Claude Code reads it through `CLAUDE.md`, one import line, since it reads
`AGENTS.md` directly only when no `CLAUDE.md` exists. The Payload's part of the
root file is one marked block, its body the Payload's `always-on.md`: the role
sentence, the never-list, the environment quirks and the entry pointer. The
installer writes the block ahead of the target's own lines on a first install
and replaces it in place on every install after, the target's own lines never
touched, so installing twice writes the same file. The Payload lock hashes the
block; `CLAUDE.md` is written for the target and never locked (ADR-0049).
"""

from payload.programs.files import PAYLOAD, lf
from payload.programs.generator.attributes import Markers
from payload.programs.installed_layout import AGENTS

CLAUDE_IMPORT = f"@{AGENTS}\n"
# The block's body as the Payload ships it, under `payload/` in the harness and the target.
BODY = PAYLOAD / "always-on.md"
BODY_PATH = "payload/always-on.md"
ROOT_BLOCK = Markers(
    "<!-- >>> harness Payload: the installer replaces this block on every install (ADR-0036) -->",
    "<!-- <<< harness Payload -->",
)


def root_block(body: str) -> str:
    """Return the Payload's marked block holding `body`, read as LF, each marker on its own line.

    A blank line sets each marker off from the body, Markdown's own form for
    an HTML comment, so a target's Markdown formatter, which its commit hook
    may run, leaves the block as the lock hashes it (#467).
    """
    lines = lf(body).strip("\n")
    return f"{ROOT_BLOCK.begin}\n\n{lines}\n\n{ROOT_BLOCK.end}\n"


def with_root_block(existing: str | None, block: str) -> str:
    """Return `existing` `AGENTS.md` text with `block` in place of its own, or leading it."""
    if not existing:
        return block
    text = lf(existing)
    if ROOT_BLOCK.pattern.search(text):
        return ROOT_BLOCK.pattern.sub(lambda _match: block, text, count=1)
    return f"{block}\n{text}"


def installed_block(text: str) -> str | None:
    """Return the Payload's block `AGENTS.md` text holds, read as LF; None if it holds none."""
    found = ROOT_BLOCK.pattern.search(lf(text))
    return found.group(0) if found else None
