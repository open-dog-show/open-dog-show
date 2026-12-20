"""The Fill files a Fill-file Gate reads (ADR-0046): every region's, as the Region manifest lists.

HAR-GATE-FILLCAST, HAR-GATE-FILLMUT and HAR-GATE-FILLGLOBALS each read the
work tree at the Diff's home and ignore the range: a Fill file breaks its
promise whether or not the Diff touched it, and the Suppression list keeps
what the human ruled acceptable. A home with no Region manifest is a Legacy
context, which has no Fill file; a region whose Fill file is gone has
nothing to read. Each file is read as UTF-8 text, the encoding the Emitter
writes, and judged as the text it holds.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.files import read_bytes
from payload.programs.gates.source_files import decoded
from payload.programs.generator.core import MANIFEST
from payload.programs.region_manifest import load_region_manifest

if TYPE_CHECKING:
    from pathlib import Path


@dataclass(frozen=True)
class FillFile:
    """One Fill file: its path from the home, and the text it holds."""

    path: str
    text: str


def fill_paths(home: Path) -> tuple[str, ...]:
    """Return every region's Fill file path at the home, once each, sorted; none if Legacy."""
    if not (home / MANIFEST).is_file():
        return ()
    return tuple(sorted({region.fill for region in load_region_manifest(home).regions}))


def fill_files(home: Path) -> list[FillFile]:
    """Return every Fill file at the home, as it reads now.

    Raises:
        SourceFileError: a Fill file is not UTF-8 text.
    """
    found = []
    for path in fill_paths(home):
        content = read_bytes(home / path)
        if content is not None:
            found.append(FillFile(path, decoded(path, content)))
    return found
