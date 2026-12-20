"""The rule files (ADR-0036): every Rule line, one `.claude/rules/` file per `paths:` scope.

A catalogue row a Gate or a Review class checks carries a Rule line in the
judgement set; a row only a process Gate carries has none. The core renders
each row's line into the file of its scope: a line with a fix, a Gate row's, as
its prohibition, its fix and its id; one without, a row that a Review class or
only a process Gate checks, as its quotable rule and its id. Gate rows come
first and each group keeps the set's row order. The Emitter spells each
scope's `paths:` with its layout and Fill suffixes (ADR-0048), so the core
names no stack; a scope no row names gets no file. Every file opens with its
frontmatter, so no header goes above it. `scope_matches` is the check a
scope's globs are held to against a tree.
"""

from pathlib import PurePosixPath
from types import MappingProxyType
from typing import TYPE_CHECKING, Protocol

from payload.programs.installed_layout import MARKDOWN, RULES
from payload.programs.judgement_set.model import Scope

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from payload.programs.judgement_set.model import CatalogueRow, RuleLine

TITLES: Mapping[Scope, str] = MappingProxyType(
    {
        Scope.DOMAIN: "the domain layer",
        Scope.APPLICATION: "the application layer",
        Scope.INNER: "the domain and application layers",
        Scope.ADAPTERS: "the infrastructure and interfaces layers",
        Scope.FILL: "Fill files",
        Scope.SOURCE: "all production code",
        Scope.TESTS: "tests",
    }
)
PREAMBLE = "Generated from the judgement set; each line's id names its row, the row its grounding."
GATE_NOTE = "A Gate fails the Claim that breaks one of these."


class ScopeSpelling(Protocol):
    """What the core asks the Emitter about a rule file: its scope's `paths:` globs."""

    def scope_paths(self, scope: Scope) -> tuple[str, ...]:
        """Return the globs, relative to the context's home, of the files `scope` covers."""
        ...


def rule_file_path(scope: Scope) -> str:
    """Return the path of a scope's rule file, relative to the context's home."""
    return f"{RULES}{scope.value}{MARKDOWN}"


def rule_files(catalogue: Sequence[CatalogueRow], spelling: ScopeSpelling) -> dict[str, str]:
    """Return the unfinished text of each scope's rule file, keyed by its path."""
    lines = [(row.id, row.rule_line) for row in catalogue if row.rule_line]
    return {
        rule_file_path(scope): _rule_file(scope, spelling.scope_paths(scope), scoped)
        for scope in Scope
        if (scoped := [(row, line) for row, line in lines if line.scope is scope])
    }


def _rule_file(scope: Scope, paths: Sequence[str], lines: Sequence[tuple[str, RuleLine]]) -> str:
    gate = [_line(row, line) for row, line in lines if line.fix]
    review = [_line(row, line) for row, line in lines if not line.fix]
    globs = "".join(f'  - "{glob}"\n' for glob in paths)
    parts = [f"---\npaths:\n{globs}---\n", f"# Rules for {TITLES[scope]}\n\n{PREAMBLE}\n"]
    if gate:
        parts.append(f"## Gate rules\n\n{GATE_NOTE}\n\n" + "".join(gate))
    if review:
        parts.append("## Review rules\n\n" + "".join(review))
    return "\n".join(parts)


def _line(row: str, line: RuleLine) -> str:
    return f"- {row}: {line.sentence()}\n"


def scope_matches(paths: Sequence[str], files: Iterable[str]) -> bool:
    """Whether some glob of `paths` matches some file of `files`, `**` spanning any depth."""
    return any(PurePosixPath(file).full_match(glob) for file in files for glob in paths)
