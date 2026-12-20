"""The quotable Rule lines a Ticket review judges by (ADR-0030, ADR-0031, ADR-0036).

A rule file under `.claude/rules/` holds two kinds of line under two
headings, as `generator/rule_files.py` writes them: a Gate row's line, its
prohibition and fix, under "Gate rules", and a review row's quotable rule
under "Review rules"; a line under any other heading is left out. A file's
lines count when its `paths:` match a path the Diff touches. Each line goes
to the Review class its row's placement names for the context kind, so a
Legacy context's wrong-results rules frame the definite-defect class
(ADR-0046); a row no Review class checks in that kind is carried by another
rung there and is judged by no reviewer. A rung-2 rule never enters a
prompt, and the rung is the kind's: a Gate line is quoted where the kind
places its row on a Review class, as a Legacy context does where it runs
none of the row's Gates, and a row a Gate also carries there brings the
aspect its class judges, the rest being the Gate's. A row
the set does not hold is a target's own line, and its Review rules line goes
to rule compliance.
"""

import re
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from payload.programs.frontmatter import FrontmatterError, frontmatter
from payload.programs.generator.rule_files import scope_matches
from payload.programs.judgement_set.model import ReviewClass

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from payload.programs.judgement_set.model import CatalogueRow, ContextKind

REVIEW_RULES = "## Review rules"
GATE_RULES = "## Gate rules"
HEADING = "## "
LINE = re.compile(r"- (?P<row>[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+): (?P<text>.+)")


class RuleFileError(Exception):
    """A rule file has no `paths:` list to scope it by; the message names the file."""


@dataclass(frozen=True)
class QuotableLine:
    """One rule file's line: its row id, its rule text as a reviewer quotes it, and its file.

    `paths` is its file's `paths:` globs, the scope the rule holds in. `gate`
    marks a Gate rules line. `aspect` is what its Review class judges where a
    Gate carries the rest, such as "for the subtler forms"; "" for the whole.
    """

    row: str
    text: str
    file: str
    paths: tuple[str, ...]
    gate: bool = False
    aspect: str = ""


@dataclass(frozen=True)
class RuleFile:
    """One rule file: its path, its `paths:` globs, and its Gate and Review rules lines."""

    path: str
    paths: tuple[str, ...]
    gated: tuple[QuotableLine, ...]
    quotable: tuple[QuotableLine, ...]


def parse_rule_file(path: str, text: str) -> RuleFile:
    """Return the rule file at `path` that holds `text`.

    Raises:
        RuleFileError: the file opens with no frontmatter, or names no `paths:` list.
    """
    try:
        globs = frontmatter(text, path).get("paths")
    except FrontmatterError as error:
        raise RuleFileError(str(error)) from error
    if not isinstance(globs, list) or not all(isinstance(glob, str) for glob in globs):
        msg = f"{path} names no `paths:` list of globs"
        raise RuleFileError(msg)
    sections = _sections(text)
    scope = tuple(globs)
    gated = tuple(
        QuotableLine(found["row"], found["text"], path, scope, gate=True)
        for found in _lines(sections.get(GATE_RULES, ()))
    )
    quotable = tuple(
        QuotableLine(found["row"], found["text"], path, scope)
        for found in _lines(sections.get(REVIEW_RULES, ()))
    )
    return RuleFile(path, scope, gated, quotable)


def _sections(text: str) -> dict[str, list[str]]:
    """Return each `## ` heading's lines, up to the next heading, by the heading."""
    sections: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in text.replace("\r\n", "\n").split("\n"):
        if line.startswith(HEADING):
            current = sections.setdefault(line.strip(), [])
        elif current is not None:
            current.append(line)
    return sections


def _lines(lines: Sequence[str]) -> list[re.Match[str]]:
    return [found for line in lines if (found := LINE.fullmatch(line.rstrip())) is not None]


def matching(files: Sequence[RuleFile], touched: Sequence[str]) -> tuple[QuotableLine, ...]:
    """Return the lines of every file whose `paths:` match a touched path, each row once.

    Files are taken in path order, and in each its Gate lines before its Review lines.
    """
    found: dict[str, QuotableLine] = {}
    for file in sorted(files, key=lambda f: f.path):
        if scope_matches(file.paths, touched):
            for line in (*file.gated, *file.quotable):
                found.setdefault(line.row, line)
    return tuple(found.values())


def by_class(
    lines: Sequence[QuotableLine], catalogue: Mapping[str, CatalogueRow], kind: ContextKind
) -> dict[ReviewClass, tuple[QuotableLine, ...]]:
    """Return the lines each Review class quotes in a context of `kind`, each class listed.

    A row no class checks in `kind` goes to none; one a Gate also carries
    there brings the aspect its class judges. A row the catalogue lacks goes
    to rule compliance from Review rules, and to none from Gate rules.
    """
    routed: dict[ReviewClass, list[QuotableLine]] = {review: [] for review in ReviewClass}
    for line in lines:
        row = catalogue.get(line.row)
        if row is None:
            if not line.gate:
                routed[ReviewClass.COMPLIANCE].append(line)
            continue
        review = row.review_class_in(kind)
        if review is not None:
            routed[review].append(replace(line, aspect=row.reviewed_aspect_in(kind)))
    return {review: tuple(found) for review, found in routed.items()}
