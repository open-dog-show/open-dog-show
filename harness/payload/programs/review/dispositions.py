"""Each script-fed Finding kind's named dispositions (ADR-0021, ADR-0023, ADR-0030).

The disposition class gives every script-fed hit one of its kind's named
dispositions, and its prompt carries them verbatim, so the words live here
once. A disposition either settles the hit as it stands, a domain constant or
an equivalent mutant, or asks for work: a fix, a deletion, a re-derivation, or a Stop that
returns the Slice to its Storm or the human, which names the kind of Stop it
fires. A verified Finding whose disposition settles it fails no Claim; one
that asks for work does, like a rule or defect Finding. A drift finding is
never suppressed, since the Context model wins (ADR-0027); its two are the
Spec review's, in the Findings issue.
"""

from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.candidates.conformance import ROW as CONFORMANCE
from payload.programs.candidates.mutation_signal import ROW as SURVIVOR
from payload.programs.candidates.scenario_literal import ROW as LITERAL
from payload.programs.runner.handover import StopKind
from payload.programs.translation.check import DRIFT_ROW

if TYPE_CHECKING:
    from collections.abc import Mapping


@dataclass(frozen=True)
class NamedDisposition:
    """One disposition a script-fed kind names: its name, what it means, whether it settles.

    `stops` is the kind of Stop a disposition that ends the loop fires; None for the rest.
    """

    name: str
    meaning: str
    settles: bool
    stops: StopKind | None = None


DISPOSITIONS: Mapping[str, tuple[NamedDisposition, ...]] = MappingProxyType(
    {
        LITERAL: (
            NamedDisposition(
                "domain constant",
                "the literal is a value the domain itself names, which the Scenario happens "
                "to use; the code holds for every input",
                settles=True,
            ),
            NamedDisposition(
                "special-casing",
                "the code answers the Scenario's own case apart instead of implementing the "
                "Rule, a definite defect to fix",
                settles=False,
            ),
        ),
        SURVIVOR: (
            NamedDisposition(
                "missing Scenario",
                "the mutated behaviour matters and no Scenario states it: a Stop that returns "
                "the Slice to its Storm",
                settles=False,
                stops=StopKind.MISSING_SCENARIO,
            ),
            NamedDisposition(
                "speculative code",
                "no Rule asks for the mutated code, so it is deleted",
                settles=False,
            ),
            NamedDisposition(
                "equivalent",
                "the mutant behaves as the original on every input, so no test can tell them "
                "apart; it is suppressed by a single-mutant entry",
                settles=True,
            ),
        ),
        CONFORMANCE: (
            NamedDisposition(
                "fix",
                "the type is design the approved model does not hold, so the code is changed "
                "to the Code model's types",
                settles=False,
            ),
            NamedDisposition(
                "stop",
                "the type shows the model needs a change, which only a Storm or a Translation "
                "makes: a Stop for a broader repair",
                settles=False,
                stops=StopKind.BROADER_REPAIR,
            ),
        ),
        DRIFT_ROW: (
            NamedDisposition(
                "re-derive",
                "the Context model wins: the declaration is written back as the Translation "
                "derives it",
                settles=False,
            ),
            NamedDisposition(
                "ledger override",
                "the human keeps the declaration as an override recorded in the Translation ledger",
                settles=False,
            ),
        ),
    }
)


class DispositionError(Exception):
    """A script-fed hit's kind names no dispositions; the message names its row."""


def dispositions_of(row: str) -> tuple[NamedDisposition, ...]:
    """Return the dispositions the kind `row` names, or raise DispositionError naming it."""
    found = DISPOSITIONS.get(row)
    if found is None:
        msg = f"{row} names no dispositions, so the disposition class cannot judge its hits"
        raise DispositionError(msg)
    return found
