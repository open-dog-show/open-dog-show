"""HAR-INST-02, the licence Gate (ADR-0038): every shipped skill permissively licensed, and noticed.

A skill shipped under a copyleft licence would bind the whole Payload, and
anyone running the result as a service, to its terms. So every skill the
Payload ships names its licence as an SPDX id, and the licence is on the
allowlist, MIT, Apache-2.0 or BSD. A forked skill's origin note names its
upstream's licence between commas, then its copyright statement; the licence
must be the one the skill names, so the allowlist holds the upstream and not
only the fork's own claim. Attribution, MIT's one obligation, is met in the
Payload's NOTICE file: the origin note is one of its lines, and NOTICE holds
the copyright statement and the opening of that licence's text. In the
harness's CI the check runs in the Self-test, on the Payload's own skills; the
Install check's twin on a target, which also lists every skill with its
licence, is the installer's to build.
"""

from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.files import PAYLOAD
from payload.programs.gates.hit import Rule

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

    from payload.programs.gates.hit import Hit
    from payload.programs.skills import Skill

ROW = "HAR-INST-02"
NOTICE = PAYLOAD / "NOTICE"
LICENSE = PAYLOAD / "LICENSE"
# Each allowed licence by its SPDX id, with the sentence its text opens on.
OPENINGS: Mapping[str, str] = MappingProxyType(
    {
        "MIT": "Permission is hereby granted, free of charge",
        "Apache-2.0": "Apache License",
        "BSD-2-Clause": "Redistribution and use in source and binary forms",
        "BSD-3-Clause": "Redistribution and use in source and binary forms",
    }
)
ALLOWED = tuple(OPENINGS)
NO_LICENCE = Rule(ROW, "no-licence", ROW)
NOT_ALLOWED = Rule(ROW, "licence-not-allowed", ROW)
ORIGIN_DIFFERS = Rule(ROW, "origin-licence-differs", ROW)
NOT_IN_NOTICE = Rule(ROW, "origin-not-in-notice", ROW)
TEXT_MISSING = Rule(ROW, "licence-text-missing", ROW)
RULES = (NO_LICENCE, NOT_ALLOWED, ORIGIN_DIFFERS, NOT_IN_NOTICE, TEXT_MISSING)


LISTED = "- "


@dataclass(frozen=True)
class Notice:
    """The NOTICE file read once: its lines, and the text of every line that lists no skill.

    The text is whitespace-collapsed, so a licence wrapped anywhere still matches;
    a listed line is left out of it, since an origin note repeats its copyright.
    """

    lines: frozenset[str]
    text: str

    @classmethod
    def parse(cls, notice: str) -> Notice:
        """Return the NOTICE file's text read across CRLF line endings."""
        lines = notice.replace("\r\n", "\n").split("\n")
        unlisted = " ".join(line for line in lines if not line.startswith(LISTED))
        return cls(frozenset(lines), " ".join(unlisted.split()))


def notice_line(skill: Skill) -> str:
    """Return the line NOTICE lists a forked skill by: its name and its origin note."""
    return f"{LISTED}{skill.name}: {skill.origin}"


def _licence_hits(skill: Skill) -> Iterator[Hit]:
    if skill.licence is None:
        yield NO_LICENCE.hit(skill.path, "names no licence under `license`")
    elif skill.licence not in ALLOWED:
        reason = f"licensed {skill.licence}, outside {', '.join(ALLOWED)}"
        yield NOT_ALLOWED.hit(skill.path, reason)


def _missing_text(skill: Skill, copyright_statement: str, notice: Notice) -> list[str]:
    """Return what of the fork's attribution NOTICE's licence text lacks, as the hit names it."""
    opening = OPENINGS.get(skill.licence or "")
    wanted = [copyright_statement, *([opening] if opening else [])]
    return [f"`{part}`" for part in wanted if part not in notice.text]


def _origin_hits(skill: Skill, notice: Notice) -> Iterator[Hit]:
    if skill.origin is None:
        return
    licence = f", {skill.licence}, "
    if licence not in skill.origin:
        reason = f"licensed {skill.licence}, but its origin note names another: {skill.origin}"
        yield ORIGIN_DIFFERS.hit(skill.path, reason)
    if notice_line(skill) not in notice.lines:
        yield NOT_IN_NOTICE.hit(skill.path, f"NOTICE has no line `{notice_line(skill)}`")
    if licence not in skill.origin:
        return
    missing = _missing_text(skill, skill.origin.split(licence, 1)[1], notice)
    if missing:
        yield TEXT_MISSING.hit(skill.path, f"NOTICE lacks {' and '.join(missing)}")


def check(skills: Sequence[Skill], notice: str) -> list[Hit]:
    """Return a hit per skill and broken rule, given the skills and the NOTICE file's text."""
    read = Notice.parse(notice)
    return [
        hit
        for skill in skills
        for hits in (_licence_hits(skill), _origin_hits(skill, read))
        for hit in hits
    ]
