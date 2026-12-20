"""The Self-drift check on a target (ADR-0050): its own lines and the Payload's fit, reported.

The Payload lock carries the harness's verdict on the Payload's own text, so
on a target the check reads only what can differ there, and reports it, never
red:

- the target's own lines: its `AGENTS.md`, and the skills and rule files under
  `.claude/skills/` and `.claude/rules/` the lock does not list, checked for
  void files (HAR-GATE-VOID), dangling identifiers against its tracked files
  (HAR-GATE-DANGLE) and restated listings against its glossary (HAR-SIG-RESTATE);
- the Payload's fit to the target: each locked rule file whose `paths:` match
  no tracked file, and each target-convention path the Payload declares that
  the target lacks.

The Install check reads the whole target (#181); the gate job's step reads only
the own instruction files a pull request touches, with no fit, since a
pull request that touches none has nothing to report. `findings` and `render`
take values; `read_target` is the shell.
"""

from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.gates import dangle, void
from payload.programs.installed_layout import AGENTS, MARKDOWN, RULES, SKILLS
from payload.programs.payload_lock import LOCK_FILE, parse_lock
from payload.programs.review.glossary import GLOSSARY, parse_glossary
from payload.programs.self_drift.conventions import CONVENTIONS, read_conventions
from payload.programs.self_drift.instruction import Instruction, Kind
from payload.programs.self_drift.layout import Layout
from payload.programs.self_drift.restate import listings

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from pathlib import Path

    from payload.programs.gates.hit import Hit

INSTRUCTION_PATHS = (AGENTS, SKILLS, RULES)
TITLE = "## Self-drift check"
NOTE = "Reported, never red (ADR-0050): the target's own instruction lines and the Payload's fit."


@dataclass(frozen=True)
class Target:
    """What the check reads of a target: its tracked files, their Markdown and the lock's files.

    `conventions` are the Payload's target-convention paths, declared in the
    file `declared`; `terms` are the target's glossary terms.
    """

    files: frozenset[str]
    texts: Mapping[str, str]
    locked: frozenset[str] = frozenset()
    terms: frozenset[str] = frozenset()
    conventions: tuple[str, ...] = ()
    declared: str = ""


@dataclass(frozen=True)
class Findings:
    """The check's hits on a target: on its own lines, and on the Payload's fit to its tree."""

    own: tuple[Hit, ...] = ()
    fit: tuple[Hit, ...] = field(default=())


def is_instruction(path: str) -> bool:
    """Whether `path` is an instruction path: `AGENTS.md`, or a skill's or a rule's Markdown."""
    if path == AGENTS:
        return True
    return path.startswith((SKILLS, RULES)) and path.endswith(MARKDOWN)


def _kind(path: str) -> Kind:
    if path == AGENTS:
        return Kind.ALWAYS_ON
    if path.startswith(RULES):
        return Kind.RULE
    return Kind.SKILL if PurePosixPath(path).name == "SKILL.md" else Kind.DISCLOSED


def instruction(path: str, text: str) -> Instruction:
    """Return the instruction file at `path` of a target, read where it lies."""
    return Instruction(path, path, _kind(path), text)


def _own(target: Target, touched: frozenset[str] | None) -> tuple[Instruction, ...]:
    paths = sorted(
        path
        for path in target.texts
        if is_instruction(path)
        and path not in target.locked
        and (touched is None or path in touched)
    )
    return tuple(instruction(path, target.texts[path]) for path in paths)


def _fit(target: Target) -> Iterator[Hit]:
    for path in sorted(target.locked):
        if path.startswith(RULES) and path in target.texts:
            found = void.unmatched(instruction(path, target.texts[path]), target.files)
            if found is not None:
                yield found
    yield from dangle.missing_conventions(target.conventions, target.files, target.declared)


def findings(target: Target, touched: frozenset[str] | None = None) -> Findings:
    """Return the check's hits on `target`; given `touched`, only on those own files, no fit."""
    own = _own(target, touched)
    hits = [
        *void.check(own, target.files),
        *dangle.check(own, Layout(target.files, target.texts)),
        *(hit for item in own for hit in listings(item, target.terms)),
    ]
    return Findings(tuple(hits), () if touched is not None else tuple(_fit(target)))


def render(found: Findings) -> str:
    """Return the findings as the Markdown a report or a pull-request comment carries."""
    lines = [TITLE, "", NOTE, ""]
    for heading, hits in (("The target's own lines", found.own), ("The Payload's fit", found.fit)):
        lines.append(f"### {heading}")
        lines.append("")
        lines.extend([f"- {hit}" for hit in hits] or ["None."])
        lines.append("")
    return "\n".join(lines)


def _text(root: Path, path: str) -> str | None:
    try:
        return (root / path).read_text(encoding="utf-8")
    except OSError, UnicodeDecodeError:
        return None


def read_target(root: Path, conventions: Path = CONVENTIONS) -> Target:
    """Read a target at `root`: its tracked files and Markdown, its lock and glossary, if any.

    The convention list is the running Payload's, named by its path from `root`.

    Raises:
        LockError: the target's Payload lock is not the lock's shape.
        ConventionsError: the convention list is not its shape.
    """
    files = frozenset(git.tracked(root, "**"))
    read = {path: _text(root, path) for path in sorted(files) if path.endswith(MARKDOWN)}
    texts = {path: text for path, text in read.items() if text is not None}
    lock = _text(root, LOCK_FILE) if LOCK_FILE in files else None
    glossary = texts.get(GLOSSARY, "")
    return Target(
        files,
        texts,
        parse_lock(lock).paths if lock is not None else frozenset(),
        frozenset(term.name for term in parse_glossary(glossary)),
        read_conventions(conventions),
        _declared(root, conventions),
    )


def _declared(root: Path, conventions: Path) -> str:
    try:
        return conventions.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return conventions.name
