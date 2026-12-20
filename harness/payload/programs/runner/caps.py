"""The loop's two caps (ADR-0032), Payload config: failures on one identity, failing Claims.

The third failure on one Failure identity is a Stop, and a ticket spends ten
failing Claims, the eleventh being a Stop: the Claim that gets there reaches
the cap, the loop ends with a Stop of kind cap reached, and every later Claim
on the ticket is red until the Handover is posted. Both numbers are
`stop-caps.yml` in the Payload, validated against its schema, and tuned on
the Scoreboard, never by the agent.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from payload.programs.files import PAYLOAD, read_yaml
from payload.programs.schemas import Definition, validate

if TYPE_CHECKING:
    from pathlib import Path

    from payload.programs.runner.counter import Tally

STOP_CAPS = PAYLOAD / "stop-caps.yml"


@dataclass(frozen=True)
class Caps:
    """The failure on one identity that is a Stop, and the failing Claims a ticket may spend."""

    failures_per_identity: int
    failing_claims: int


def load_caps(path: Path = STOP_CAPS) -> Caps:
    """Read and validate the caps at `path`, the Payload's by default."""
    document = read_yaml(path)
    validate(document, Definition("stop-caps.schema.json", "caps"), path.name)
    caps = cast("dict[str, Any]", document)
    return Caps(caps["failures_per_identity"], caps["failing_claims"])


def reached(counted: Tally, caps: Caps) -> tuple[str, ...]:
    """Return why the counts reach a cap, one line per identity and for the ticket; none if not."""
    reasons = [
        f"`{identity}` failed {count} times, the cap per Failure identity is "
        f"{caps.failures_per_identity}"
        for identity, count in counted.failures
        if count >= caps.failures_per_identity
    ]
    if counted.failing > caps.failing_claims:
        reasons.append(
            f"{counted.failing} failing Claims, past the {caps.failing_claims} a ticket may spend"
        )
    return tuple(reasons)
