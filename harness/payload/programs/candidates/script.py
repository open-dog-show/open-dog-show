"""A Candidate-set script (ADR-0031, ADR-0046): a rung-3 check whose hits await a disposition.

A Gate has one outcome, its hit fixed or suppressed; a Candidate-set script's
hit may be disposed as acceptable, a Scenario-literal flag as a domain
constant, so it is a candidate, never a failure. It runs over the Diff as a
Gate does and returns its hits through its tool rules (`gates/hit.py`), and
the Gate runner splits them by the Suppression list once and lists them in
the Evidence report beside the Gates, without turning the Claim red; the
closure Gate keeps its job red until each has a Disposition. A script
that crashes leaves its Candidate set unknown, and the Claim is red.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit, Rule


@dataclass(frozen=True)
class CandidateScript:
    """One Candidate-set script: the row id it carries, its tool rules, and its run over a Diff."""

    row: str
    rules: tuple[Rule, ...]
    run: Callable[[Diff], Sequence[Hit]]

    def __post_init__(self) -> None:
        """Refuse a rule another carrier holds, so every candidate names this script as carrier."""
        stray = [f"{rule.gate} {rule.name}" for rule in self.rules if rule.gate != self.row]
        if stray:
            msg = f"{self.row} declares rules another carrier holds: {', '.join(stray)}"
            raise ValueError(msg)
