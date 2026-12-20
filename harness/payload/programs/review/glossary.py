"""The glossary terms a Diff uses (ADR-0030, ADR-0036): the only glossary a review pays for.

The glossary is the context's `CONTEXT.md`, each entry a bold term and a
colon on its own line, its definition below, and an `_Avoid_:` line naming
the words the glossary avoids for it. A Diff uses a term when a line it adds
names the term or one of its avoided words: as words, in any case, or as an
identifier joining them, `roomBooking`, `RoomBooking`, `room_booking` or
`room-booking`, a plural `s` or `es` allowed. An avoided word is the
violation the compliance class quotes the entry against, so it brings the
entry too. The match is a Candidate set, cheap and wide: the reviewer judges
what it means.
"""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

GLOSSARY = "CONTEXT.md"
# The row a Finding that a name breaks the glossary cites: names are the glossary's terms.
GLOSSARY_ROW = "DDD-UL-01"
TERM = re.compile(r"\*\*(?P<name>[^*]+)\*\*:\s*")
AVOID = "_Avoid_:"
# A lower or digit before an upper, or an upper before an upper-then-lower, starts a word.
CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
NOT_WORD = re.compile(r"[^a-z0-9]+")


@dataclass(frozen=True)
class Term:
    """One glossary entry: its term, its definition, and the words the glossary avoids for it."""

    name: str
    definition: str
    avoid: tuple[str, ...]

    @property
    def entry(self) -> str:
        """Return the entry as a reviewer quotes it: the term, its definition, its avoided words."""
        avoided = f"\n{AVOID} {', '.join(self.avoid)}" if self.avoid else ""
        return f"**{self.name}**: {self.definition}{avoided}"


def parse_glossary(text: str) -> tuple[Term, ...]:
    """Return every entry of a glossary, in its order."""
    return tuple(_entries(text.replace("\r\n", "\n").split("\n")))


def _entries(lines: Sequence[str]) -> Iterator[Term]:
    for index, line in enumerate(lines):
        found = TERM.fullmatch(line)
        if found is None:
            continue
        body = list(_body(lines[index + 1 :]))
        avoid = next((b.removeprefix(AVOID) for b in body if b.startswith(AVOID)), "")
        definition = " ".join(b for b in body if not b.startswith(AVOID))
        yield Term(found["name"].strip(), definition, _avoided(avoid))


def _body(lines: Sequence[str]) -> Iterator[str]:
    """Yield an entry's lines, up to a blank line or the next entry."""
    for line in lines:
        if not line.strip() or TERM.fullmatch(line):
            return
        yield line.strip()


def _avoided(text: str) -> tuple[str, ...]:
    """Return each avoided word of an `_Avoid_:` line, a parenthesised note dropped."""
    words: list[str] = []
    depth, current = 0, ""
    for char in text:
        depth += {"(": 1, ")": -1}.get(char, 0)
        if char == "," and depth == 0:
            words.append(current)
            current = ""
        elif depth == 0 and char != ")":
            current += char
    words.append(current)
    return tuple(word for found in words if (word := found.strip()))


def words(text: str) -> str:
    """Return `text` as lower-case words, identifiers split, one space between them."""
    return NOT_WORD.sub(" ", CAMEL.sub(" ", text).lower()).strip()


def used_terms(terms: Sequence[Term], added: str) -> tuple[Term, ...]:
    """Return each term whose name or avoided word the added lines use, in glossary order."""
    said = f" {words(added)} "
    return tuple(term for term in terms if any(_says(said, n) for n in (term.name, *term.avoid)))


def _says(said: str, name: str) -> bool:
    spelled = words(name)
    return bool(spelled) and re.search(rf" {re.escape(spelled)}(?:e?s)? ", said) is not None
