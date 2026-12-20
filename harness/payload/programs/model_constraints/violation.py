"""What a constraint check returns: a violation, naming its tool rule and its model file."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Violation:
    """One broken constraint: the tool rule's name, the model file relative to the home, and why."""

    rule: str
    path: str
    reason: str
