"""The Install record (ADR-0034, ADR-0036, ADR-0050): what a green Install check measured.

One record per Payload version, written as the Install check's last step on a
green run only. It carries what the dashboard shows of the Always-on layer and
the Self-drift check, never a red: the Payload's contribution to the layer
against its cap, the target's whole layer uncapped, each rule file's tokens,
and the Self-drift findings, on the target's own lines and on the Payload's
fit to its tree, so install-time debt is visible.

The whole layer is counted where the Always-on layer is
(`always_on.whole_layer`). It takes values and returns values.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.always_on import Part, total
from payload.programs.scoreboard import Kind, Record

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from payload.programs.gates.hit import Hit
    from payload.programs.self_drift.target import Findings


@dataclass(frozen=True)
class Layer:
    """The Always-on layer as the Install check counts it in the target.

    `contribution` is the Payload's part, `cap` the cap it is held to, `whole`
    every part a session loads at launch, `rule_files` every rule file's tokens.
    """

    contribution: tuple[Part, ...]
    cap: int
    whole: tuple[Part, ...]
    rule_files: Mapping[str, int]


def _hits(hits: Sequence[Hit]) -> list[dict[str, str]]:
    return [
        {"row": hit.row, "rule": hit.rule, "path": hit.path, "reason": hit.reason} for hit in hits
    ]


def install_record(version: str, layer: Layer, drift: Findings) -> Record:
    """Return the Install record of a green Install check at `version`, keyed by it."""
    return Record(
        Kind.INSTALL,
        version,
        {
            "always_on_tokens": total(layer.contribution),
            "always_on_cap": layer.cap,
            "layer_tokens": total(layer.whole),
            "rule_file_tokens": dict(layer.rule_files),
            "self_drift_own": _hits(drift.own),
            "self_drift_fit": _hits(drift.fit),
        },
    )
