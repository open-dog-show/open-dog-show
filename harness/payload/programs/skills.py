"""The skills the Payload ships, each read once from its `SKILL.md` into a typed value.

A skill's frontmatter carries its licence as an SPDX id under `license`, the
Agent Skills field, and a forked skill also carries its one-line origin note
under `metadata.origin`: the upstream path, its commit, the harness's changes
where it has any, its licence and its copyright holder (ADR-0038). A skill of
the Payload's own has no origin note. `read_skills` is the shell that reads
the files; `parse` takes values.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.files import PAYLOAD
from payload.programs.frontmatter import FrontmatterError, body, frontmatter

if TYPE_CHECKING:
    from pathlib import Path

SKILLS = PAYLOAD / "skills"
SKILL_FILE = "SKILL.md"
SCRIPTS = "scripts"


@dataclass(frozen=True)
class Skill:
    """A shipped skill: name, licence and origin note, none where absent, body, and scripts."""

    name: str
    licence: str | None
    origin: str | None
    body: str
    has_scripts: bool

    @property
    def path(self) -> str:
        """Return the skill's file as a path under the Payload, as a hit names it."""
        return f"skills/{self.name}/{SKILL_FILE}"


def _origin(matter: dict[str, object], name: str) -> str | None:
    metadata = matter.get("metadata")
    origin = metadata.get("origin") if isinstance(metadata, dict) else None
    if origin is not None and not isinstance(origin, str):
        msg = f"{name}'s origin note is not one line of text"
        raise FrontmatterError(msg)
    return origin


def parse(name: str, text: str, *, has_scripts: bool) -> Skill:
    """Return the skill `name` from its file's `text`; `has_scripts` if it has a scripts directory.

    A licence that is not text is read as its text, so the licence Gate names it.

    Raises:
        FrontmatterError: the file opens with no frontmatter mapping, or its
            origin note is not text.
    """
    matter = frontmatter(text, name)
    licence = matter.get("license")
    return Skill(
        name,
        None if licence is None else str(licence),
        _origin(matter, name),
        body(text, name),
        has_scripts,
    )


def read_skills(skills: Path = SKILLS) -> tuple[Skill, ...]:
    """Read every skill under `skills`, the Payload's by default, in name order."""
    return tuple(
        parse(
            path.parent.name,
            path.read_text(encoding="utf-8"),
            has_scripts=(path.parent / SCRIPTS).is_dir(),
        )
        for path in sorted(skills.glob(f"*/{SKILL_FILE}"))
    )
