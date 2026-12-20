"""A Fill file's contract (ADR-0083): what the generated code that calls it promises it.

Every Fill exports one value typed by its Fill type, which it imports from the
generated file that declares the type and calls the Fill: the aggregate for a
decide, the read model for a projection, the domain service for a service,
`value-types.ts` for a validation. The type's doc comment says how the Fill
is called, and its declaration what it is given and returns. A reviewer that
sees only the Fill's hunks cannot know either, so the review is given both,
read here from the declaring file's text; a Fill whose export names no type
it imports, or a type its file does not declare, has no contract.
"""

import posixpath
import re
from dataclasses import dataclass

EXPORT = re.compile(r"^export const \w+: (\w+) =", re.MULTILINE)
IMPORT_TYPE = re.compile(r'^import type \{([^}]*)\} from "(\.[^"]+)";', re.MULTILINE)
DOC_OPEN, DOC_CLOSE = "/**", "*/"


@dataclass(frozen=True)
class Declared:
    """Where a Fill's type is declared: the generated file's path, and the type's name."""

    path: str
    name: str


@dataclass(frozen=True)
class FillContract:
    """One Fill file's contract: its path, the generated file declaring its type, and the text.

    `text` is the type's doc comment, when it has one, and its whole declaration.
    """

    fill: str
    declared_in: str
    text: str


def declaring_file(fill: str, text: str) -> Declared | None:
    """Return the file declaring the type a Fill's export is typed by, and the type's name.

    The file is the Fill's relative `import type` of that name, resolved from
    the Fill's folder, its `.js` as the `.ts` it is compiled from.
    """
    export = EXPORT.search(text)
    if export is None:
        return None
    name = export.group(1)
    for names, specifier in IMPORT_TYPE.findall(text):
        if name in (part.strip() for part in names.split(",")):
            path = posixpath.normpath(posixpath.join(posixpath.dirname(fill), specifier))
            return Declared(f"{path.removesuffix('.js')}.ts", name)
    return None


def contract(fill: str, declared: Declared, text: str) -> FillContract | None:
    """Return the Fill's contract from `text`, the declaring file's; None where it has no type."""
    lines = text.splitlines()
    head = f"export type {declared.name} "
    start = next((n for n, line in enumerate(lines) if line.startswith(head)), None)
    if start is None:
        return None
    end = next(n for n in range(start, len(lines)) if lines[n].endswith(";") or n == len(lines) - 1)
    found = "\n".join(lines[_doc_start(lines, start) : end + 1])
    return FillContract(fill, declared.path, found)


def _doc_start(lines: list[str], declaration: int) -> int:
    """Return the first line of the doc comment just above `declaration`, else the declaration's."""
    above = declaration - 1
    if above < 0 or not lines[above].rstrip().endswith(DOC_CLOSE):
        return declaration
    while above > 0 and not lines[above].lstrip().startswith(DOC_OPEN):
        above -= 1
    return above
