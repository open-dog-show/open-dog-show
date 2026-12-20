"""Buried Use Case's candidates (ADR-0030, CA-SCR-01): a handler or use case outside `application/`.

The folder structure names the use cases; a handler or a use case filed in
another layer, or under none, hides one. The candidate is each file the
change writes to whose name ends in a handler's or a use case's words and
that sits in no `application/` folder, a hit on the whole file; the
rule-compliance reviewer confirms its role.
"""

from typing import TYPE_CHECKING

from payload.programs.gates.hit import Rule
from payload.programs.review.glossary import words
from payload.programs.typescript.places import in_application

if TYPE_CHECKING:
    from payload.programs.candidates.changed import Changes
    from payload.programs.gates.hit import Hit

ROW = "CA-SCR-01"
BURIED = Rule(ROW, "buried-use-case", ROW)
ROLES = ("handler", "use case", "usecase")


def judge(changes: Changes) -> list[Hit]:
    """Return a candidate per touched file named as a use case that sits outside `application/`."""
    return [
        BURIED.hit(file.path, f"`{file.path}` is named as a use case outside `application/`")
        for file in changes.files
        if file.added and _named_as_use_case(file.path) and not in_application(file.path)
    ]


def _named_as_use_case(path: str) -> bool:
    name = words(path.rsplit("/", 1)[-1].removesuffix(".ts"))
    return name.endswith(ROLES)
