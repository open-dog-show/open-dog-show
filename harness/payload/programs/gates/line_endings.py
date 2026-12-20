"""The precondition of every Gate that compares text as LF: git keeps the files LF (ADR-0033).

The regenerate-and-compare and ledger Gates read CRLF as LF, so a Windows
checkout is never a hit. That is sound only while a `.gitattributes` rule makes
git store and check out each compared file as LF; without one, the committed
bytes follow the committer's own git settings. So a compared file no rule
forces to LF is a hit of the Gate that compares it, under that Gate's own row.
"""

from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.gates.hit import Rule

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from payload.programs.gates.hit import Hit

NAME = "lf-unforced"
REASON = "no .gitattributes rule forces it to LF (text eol=lf)"


def rule(gate: str) -> Rule:
    """Return the comparing Gate's rule for a file git does not keep LF, under the Gate's row."""
    return Rule(gate, NAME, gate)


def unforced(lf_rule: Rule, endings: Mapping[str, git.LineEndings]) -> list[Hit]:
    """Return a hit of `lf_rule` per path whose attributes do not force LF."""
    return [
        lf_rule.hit(path, REASON) for path, found in sorted(endings.items()) if not found.forced_lf
    ]


def check(home: Path, lf_rule: Rule, paths: list[str]) -> list[Hit]:
    """Return a hit of `lf_rule` per path at the context's home that git does not keep LF."""
    return unforced(lf_rule, git.line_endings(home, paths))
