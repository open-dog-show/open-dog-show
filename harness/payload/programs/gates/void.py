"""HAR-GATE-VOID, the void-file Gate (ADR-0050): an instruction file that loads nothing.

Four shapes load nothing and still look like guidance: a file of zero bytes,
a file holding only frontmatter, a skill with no `name` or no `description`,
which never triggers, and a rule file whose `paths:` match no file, which never
loads. A rule file with no `paths:` loads at launch and is not void. In the
harness's CI it is a Gate on the Payload's own files, a rule file's scope
matched against the reference model's generated tree; on a target it is
reported, its `paths:` matched against the target's tree (`self_drift/target.py`).
"""

from typing import TYPE_CHECKING

import yaml

from payload.programs.frontmatter import FrontmatterError, body, frontmatter
from payload.programs.gates.hit import Rule
from payload.programs.generator.rule_files import scope_matches
from payload.programs.self_drift.instruction import Kind

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from payload.programs.gates.hit import Hit
    from payload.programs.self_drift.instruction import Instruction

ROW = "HAR-GATE-VOID"
EMPTY = Rule(ROW, "empty-file", ROW)
FRONTMATTER_ONLY = Rule(ROW, "frontmatter-only", ROW)
UNLISTED = Rule(ROW, "skill-unlisted", ROW)
UNMATCHED = Rule(ROW, "paths-match-nothing", ROW)
RULES = (EMPTY, FRONTMATTER_ONLY, UNLISTED, UNMATCHED)
LISTED = ("name", "description")
OPENING = "---"


def _matter(instruction: Instruction) -> dict[str, object] | None:
    """Return the file's frontmatter, or None when it opens with none or it is not a mapping."""
    try:
        return frontmatter(instruction.text, instruction.path)
    except FrontmatterError, yaml.YAMLError:
        return None


def _empty(instruction: Instruction) -> Hit | None:
    if not instruction.text.strip():
        return EMPTY.hit(instruction.path, "is empty: it loads nothing")
    if not _frontmatter_only(instruction):
        return None
    return FRONTMATTER_ONLY.hit(instruction.path, "holds only frontmatter: it loads nothing")


def _frontmatter_only(instruction: Instruction) -> bool:
    if not instruction.text.startswith(OPENING):
        return False
    try:
        return not body(instruction.text, instruction.path).strip()
    except FrontmatterError:
        return False


def _unlisted(instruction: Instruction) -> Hit | None:
    matter = _matter(instruction) or {}
    missing = [key for key in LISTED if not matter.get(key)]
    if instruction.kind is not Kind.SKILL or not missing:
        return None
    reason = f"has no {' and no '.join(missing)}: the runtime never lists it, so it never triggers"
    return UNLISTED.hit(instruction.path, reason)


def scope(instruction: Instruction) -> tuple[str, ...]:
    """Return a rule file's `paths:` globs; none for a file without, which loads at launch."""
    paths = (_matter(instruction) or {}).get("paths")
    if isinstance(paths, str):
        return (paths,)
    if isinstance(paths, list):
        return tuple(str(glob) for glob in paths)
    return ()


def unmatched(instruction: Instruction, tree: frozenset[str]) -> Hit | None:
    """Return a hit when a rule file's `paths:` match no file of `tree`; none otherwise."""
    globs = scope(instruction)
    if instruction.kind is not Kind.RULE or not globs or scope_matches(globs, tree):
        return None
    reason = f"its paths: {', '.join(globs)} match no file, so it never loads"
    return UNMATCHED.hit(instruction.path, reason)


def _hits(instruction: Instruction, tree: frozenset[str]) -> Iterator[Hit]:
    empty = _empty(instruction)
    if empty is not None:
        yield empty
        return
    for found in (_unlisted(instruction), unmatched(instruction, tree)):
        if found is not None:
            yield found


def check(instructions: Sequence[Instruction], tree: frozenset[str]) -> list[Hit]:
    """Return a hit per void instruction file; a rule file's `paths:` are matched against `tree`."""
    return [hit for instruction in instructions for hit in _hits(instruction, tree)]
