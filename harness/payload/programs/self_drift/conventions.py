"""The target-convention paths the Payload's text may name (ADR-0050): locked Payload text.

The Payload's skills name some paths every target holds by convention, such
as `CONTEXT.md` and `docs/adr/`, which the harness itself cannot hold. The
list is Payload text, locked like the rest, never a config value a target
overrides, since the skills name those paths literally. A path ending in `/`
is a folder; any path may sit at the root or at a context's home. HAR-GATE-DANGLE
reads it twice: in the harness's CI a path the Payload names resolves when it
is on the list, and on a target each listed path the target lacks is reported.
"""

from typing import TYPE_CHECKING

from payload.programs.files import PAYLOAD, read_yaml

if TYPE_CHECKING:
    from pathlib import Path

CONVENTIONS = PAYLOAD / "target-conventions.yml"
KEY = "paths"


class ConventionsError(Exception):
    """The target-convention list is not a mapping holding a list of relative paths."""


def _path(value: object) -> str:
    if not isinstance(value, str) or not value or value.startswith("/") or ".." in value:
        msg = f"the target-convention list holds {value!r}, which is no relative path"
        raise ConventionsError(msg)
    return value


def parse_conventions(document: object) -> tuple[str, ...]:
    """Return the convention paths of a parsed list, in its order.

    Raises:
        ConventionsError: the document is not a mapping with only `paths`, a
            list of relative paths.
    """
    if not isinstance(document, dict) or set(document) != {KEY}:
        msg = f"the target-convention list is not a mapping holding `{KEY}` alone"
        raise ConventionsError(msg)
    paths = document[KEY]
    if not isinstance(paths, list):
        msg = f"the target-convention list's `{KEY}` is not a list"
        raise ConventionsError(msg)
    return tuple(_path(value) for value in paths)


def read_conventions(path: Path = CONVENTIONS) -> tuple[str, ...]:
    """Read the target-convention list at `path`, the Payload's by default."""
    return parse_conventions(read_yaml(path))
