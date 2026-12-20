"""A skill's or rule file's YAML frontmatter: the mapping between its two opening fences."""

from typing import Any, cast

import yaml

FENCE = "---\n"


class FrontmatterError(Exception):
    """A file opens with no frontmatter mapping; the message names the file."""


def _split(text: str, source: str) -> tuple[str, str]:
    """Return the text between the opening fences and the text after them, as LF.

    The closing fence is a line of its own, so a value ending in `---` does not close.
    """
    lf = text.replace("\r\n", "\n")
    closing = lf.find(f"\n{FENCE}", len(FENCE) - 1)
    if not lf.startswith(FENCE) or closing < 0:
        msg = f"{source} opens with no frontmatter"
        raise FrontmatterError(msg)
    return lf[len(FENCE) : closing + 1], lf[closing + 1 + len(FENCE) :]


def frontmatter(text: str, source: str) -> dict[str, Any]:
    """Return the mapping between a file's opening fences, read across CRLF line endings.

    Raises:
        FrontmatterError: the file opens with no fence, has no closing one, or the
            YAML between them is not a mapping; the message names `source`.
    """
    matter = yaml.safe_load(_split(text, source)[0])
    if not isinstance(matter, dict):
        msg = f"{source}'s frontmatter is not a mapping"
        raise FrontmatterError(msg)
    return cast("dict[str, Any]", matter)


def body(text: str, source: str) -> str:
    """Return what follows a file's frontmatter, as LF.

    Raises:
        FrontmatterError: the file opens with no fence or has no closing one.
    """
    return _split(text, source)[1]
