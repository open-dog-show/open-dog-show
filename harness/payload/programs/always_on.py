"""The Payload's contribution to the Always-on layer (ADR-0036), and its token count.

The Always-on layer is what every session loads before its first prompt. Of
the Payload's files, it holds each skill's listing line, the skill's name and
description, and every generated rule file without a `paths:` line, which
loads at launch like the root file; a rule file with `paths:` loads only with a
matching file and is not counted. The rule files are read where the Generator
core writes them for the reference model, the Payload's own generated tree. It
also holds the block the installer writes into the target's `AGENTS.md`
(`root_file.py`), counted whole, its markers included. `contribution` reads the
Payload as it ships, the block rendered from its body; `installed_contribution`
reads it as installed in a target, the block as the target's `AGENTS.md` holds
it, the Install check's twin. Both are shells that read the files; the
counting takes values.

`whole_layer` counts the target's whole layer, uncapped, which the Install
record carries: what a session loads at launch in the target, the root
`AGENTS.md` whole, the Payload's block among the target's own lines, the
`CLAUDE.md` that imports it, every skill's listing line under
`.claude/skills/`, the Payload's and the target's own, and every rule file
under `.claude/rules/` with no `paths:`. A skill with no name or description
lists nothing, and is the Self-drift check's to report.

The runtime's tokenizer is not public, so a token is counted as four
characters, rounded up: an estimate the cap is tuned against on the Install
record, not the runtime's own count.
"""

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

import yaml

from payload.programs import installed_layout
from payload.programs.files import PAYLOAD, read_bytes, read_yaml
from payload.programs.frontmatter import FrontmatterError, frontmatter
from payload.programs.installed_layout import AGENTS, RULES_FOLDER
from payload.programs.root_file import BODY, installed_block, root_block
from payload.programs.schemas import Definition, validate
from payload.programs.skills import SKILLS

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping
    from pathlib import Path

CAP_FILE = "always-on-cap.yml"
CAP = PAYLOAD / CAP_FILE
REFERENCE_MODEL = "reference-model"
RULE_FILES = PAYLOAD / REFERENCE_MODEL / RULES_FOLDER
ROOT_PART = f"the {AGENTS} block"
CHARACTERS_PER_TOKEN = 4
LISTED = ("name", "description")
SKILL_FILE = "/SKILL.md"


@dataclass(frozen=True)
class Part:
    """One piece of the Always-on layer: where it comes from, and the text a session loads."""

    source: str
    text: str

    @property
    def tokens(self) -> int:
        """Return the part's estimated tokens."""
        return tokens(self.text)


def tokens(text: str) -> int:
    """Return the estimated tokens of `text`: four characters a token, rounded up."""
    return math.ceil(len(text) / CHARACTERS_PER_TOKEN)


def total(parts: Iterable[Part]) -> int:
    """Return the estimated tokens of every part together."""
    return sum(part.tokens for part in parts)


def skill_listing(text: str, source: str) -> Part:
    """Return the line the runtime lists a skill by: its name and its description.

    Raises:
        FrontmatterError: the skill has no frontmatter, or it lacks a name or a description.
    """
    matter = frontmatter(text, source)
    missing = [key for key in LISTED if not matter.get(key)]
    if missing:
        msg = f"{source} has no {' and no '.join(missing)}"
        raise FrontmatterError(msg)
    return Part(source, f"{matter['name']}: {matter['description']}")


def launch_loaded(text: str, source: str) -> Part | None:
    """Return a rule file as a part when it has no `paths:`, so loads at launch; else none."""
    return None if frontmatter(text, source).get("paths") else Part(source, text)


def contribution(
    skills: Path = SKILLS, rule_files: Path = RULE_FILES, body: Path = BODY
) -> tuple[Part, ...]:
    """Read the Payload's contribution: skill listing lines, unscoped rule files, the block."""
    block = root_block(body.read_text(encoding="utf-8"))
    return (*_listed(skills, rule_files), Part(ROOT_PART, block))


def installed_contribution(target: Path, payload: Path = PAYLOAD) -> tuple[Part, ...]:
    """Read the contribution installed in `target`, its Payload at `payload`; see the module.

    A target whose `AGENTS.md` holds no block counts none for it.
    """
    agents = read_bytes(target / AGENTS)
    block = None if agents is None else installed_block(agents.decode("utf-8"))
    listed = _listed(payload / "skills", payload / REFERENCE_MODEL / RULES_FOLDER)
    return (*listed, Part(ROOT_PART, block or ""))


def _listed(skills: Path, rule_files: Path) -> tuple[Part, ...]:
    listings = [
        skill_listing(path.read_text(encoding="utf-8"), path.parent.name)
        for path in sorted(skills.glob("*/SKILL.md"))
    ]
    rules = [
        launch_loaded(path.read_text(encoding="utf-8"), path.name)
        for path in sorted(rule_files.glob("*.md"))
    ]
    return (*listings, *(part for part in rules if part))


def load_cap(path: Path = CAP) -> int:
    """Read and validate the cap at `path`, the Payload's by default, in tokens."""
    document = read_yaml(path)
    validate(document, Definition("always-on-cap.schema.json", "cap"), path.name)
    return int(cast("dict[str, Any]", document)["tokens"])


def is_rule_file(path: str) -> bool:
    """Whether `path` is a rule file Claude Code reads: Markdown under `.claude/rules/`."""
    return path.startswith(installed_layout.RULES) and path.endswith(installed_layout.MARKDOWN)


def rule_file_tokens(texts: Mapping[str, str]) -> dict[str, int]:
    """Return each rule file's estimated tokens, by its path, among the target's texts."""
    return {
        path: Part(path, text).tokens for path, text in sorted(texts.items()) if is_rule_file(path)
    }


def whole_layer(texts: Mapping[str, str]) -> tuple[Part, ...]:
    """Return every part of the target's Always-on layer among its texts; see the module."""
    roots = [Part(path, texts[path]) for path in (AGENTS, installed_layout.CLAUDE) if path in texts]
    return (*roots, *_listings(texts), *_launch_rules(texts))


def _listings(texts: Mapping[str, str]) -> Iterator[Part]:
    for path, text in sorted(texts.items()):
        if (
            path.startswith(installed_layout.SKILLS)
            and path.endswith(SKILL_FILE)
            and path.count("/") == installed_layout.SKILLS.count("/") + 1
        ):
            try:
                yield skill_listing(text, path)
            except FrontmatterError, yaml.YAMLError:
                continue


def _launch_rules(texts: Mapping[str, str]) -> Iterator[Part]:
    for path, text in sorted(texts.items()):
        if is_rule_file(path):
            part = _launch_loaded(text, path)
            if part is not None:
                yield part


def _launch_loaded(text: str, path: str) -> Part | None:
    """Return the rule file as a part when it loads at launch; one with no frontmatter does."""
    try:
        return launch_loaded(text, path)
    except FrontmatterError, yaml.YAMLError:
        return Part(path, text)
