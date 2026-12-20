"""Spell a model name as a type name or a file slug.

Model names are domain words ("Room registered") or field names ("roomId");
both split into the same words, so a type name and a slug are derived, never
written twice.
"""

import re

_WORD = re.compile(r"[A-Z]?[a-z0-9]+|[A-Z]+(?![a-z])")


def words(name: str) -> tuple[str, ...]:
    """Split a domain name or a camelCase field name into its words."""
    return tuple(_WORD.findall(name))


def pascal(name: str) -> str:
    """Return the name as one capitalised word per word: `Room registered` -> `RoomRegistered`."""
    return "".join(word[0].upper() + word[1:] for word in words(name))


def camel(name: str) -> str:
    """Return the name in camelCase: `Register room` -> `registerRoom`."""
    spelled = pascal(name)
    return spelled[0].lower() + spelled[1:]


def kebab(name: str) -> str:
    """Return the name as a lowercase slug: `Register room` -> `register-room`."""
    return "-".join(word.lower() for word in words(name))
