"""A Gate's one outcome (ADR-0031), and the tool rule it comes from (ADR-0050).

A hit names the judgement-set row it breaks and its carrier, the Gate that
raised it, so one row carried by several Gates stays separable (ADR-0046), and
the tool rule that raised it, so a rule that stops firing cannot hide behind
another rule of its row (ADR-0056). Each Gate declares its tool rules as
`Rule`s, each mapped to a row id, and builds its hits through them; the
Self-test checks every declared rule's row against the judgement set, and
passes a dirty fixture only on hits naming its row and Gate whose file-and-rule
pairs are the ones it expects.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Hit:
    """One Gate hit: the row id broken, its carrier Gate, its tool rule, its file, and why.

    `hunk` is the text of the lines the hit is on, which the Suppression list
    keys by a fingerprint that survives a line move; a hit on a whole file has
    the empty hunk. A Gate whose tool reports a span reads its hunk from the
    file through `hunk.py`.
    """

    row: str
    carrier: str
    rule: str
    path: str
    reason: str
    hunk: str = ""

    @property
    def tool_rule(self) -> str:
        """Return the tool rule that raised the hit as `<Gate id> <rule name>`."""
        return f"{self.carrier} {self.rule}"

    def __str__(self) -> str:
        """Return the hit as one report line, naming the carrier where it is not the row itself.

        `HAR-GATE-REGEN src/a.ts: ... [generated-differs]`, or
        `CA-DEP-01 (HAR-GATE-DEP) src/a.ts: ... [imports-outward]`.
        """
        carried = "" if self.carrier == self.row else f" ({self.carrier})"
        return f"{self.row}{carried} {self.path}: {self.reason} [{self.rule}]"


@dataclass(frozen=True)
class Rule:
    """One tool rule a Gate runs, mapped to the row id its hits break; the Gate is their carrier."""

    gate: str
    name: str
    row: str

    def hit(self, path: str, reason: str, hunk: str = "") -> Hit:
        """Return a hit of this rule on `path`, naming its row, its Gate and itself.

        `hunk` is the lines it is on; none for a hit on the whole file.
        """
        return Hit(self.row, self.gate, self.name, path, reason, hunk)
