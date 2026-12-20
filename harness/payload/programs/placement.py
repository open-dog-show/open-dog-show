"""Where each Payload file lands in a target (ADR-0049): its uv project, and where runtimes read it.

The Payload is files in the target's tree, never a package. Every file under
`payload/` lands at the same path in the target's uv project, `harness/`, the
folder the workflows and hooks find through HARNESS_PROJECT unless a target
sets it, beside the project files uv runs it pinned from and the ignore
file that keeps the environment uv makes and the pinned tools installed
there out of git (ADR-0086), and so do the
reference target's host files under `reference-target/`, which make the
reference model a runnable target when the Install check runs it again on
the target (HAR-INST-01). The programs read the Payload there. Three kinds
of file are read by a runtime at a fixed path of its own as well, so each
also lands there: a skill under `.claude/skills/`, a rule file of the
reference model under `.claude/rules/`, the rule files being the same on
every target (ADR-0036), and a workflow under `.github/workflows/`. The
hooks stay in the project; nothing outside `payload/`, `reference-target/`
and the project files travels.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

PROJECT = "harness"
PROJECT_FILES = frozenset({"pyproject.toml", "uv.lock", ".python-version", ".gitignore"})
PAYLOAD = "payload/"
REFERENCE_TARGET = "reference-target/"
# A Payload folder whose files a runtime also reads at its own path in the target.
RUNTIME_HOMES = (
    ("payload/skills/", ".claude/skills/"),
    ("payload/reference-model/.claude/rules/", ".claude/rules/"),
    ("payload/workflows/", ".github/workflows/"),
)


@dataclass(frozen=True)
class Placement:
    """One Payload file copied verbatim: its path in the harness's `harness/`, and in a target."""

    source: str
    target: str


def placements(paths: Iterable[str]) -> tuple[Placement, ...]:
    """Return where each of `paths`, relative to `harness/`, lands, in the target's path order."""
    placed = (placement for path in paths for placement in _placed(path))
    return tuple(sorted(placed, key=lambda placement: placement.target))


def _placed(path: str) -> Iterator[Placement]:
    if not (path.startswith((PAYLOAD, REFERENCE_TARGET)) or path in PROJECT_FILES):
        return
    yield Placement(path, f"{PROJECT}/{path}")
    for folder, home in RUNTIME_HOMES:
        if path.startswith(folder):
            yield Placement(path, home + path.removeprefix(folder))
