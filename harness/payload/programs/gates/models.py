"""The model-assignment Gate, HAR-GATE-MODELS (ADR-0047): the effective set keeps the invariants.

The Payload's defaults with the target's overrides laid over them are held to
the key list (`model_assignment.py`): every key has an assignment, a pinned
full model ID or `human`, and the target overrides no key off the list. Then
the four invariants:

1. a Hole's verifier runs on another model than its filler;
2. a Review class's Verifier on another model than its reviewer;
3. no reviewer or Verifier of an implement diff on the implement action's model;
4. `human` takes only a checking role, a verifier's, where no model meets the
   first three; a role that produces work needs a model.

`human` is no model, so a `human` verifier meets the first three. A hit is on
the file to change: `harness.yml` when the target overrides a key it names,
else the Payload's `model-assignments.yml`. A key whose model retires within
the warning lead, or has retired, is a warning, never a hit: the Gate's
`warn` dates it by the clock it is given, today's by default. The Gate reads
the target's `harness.yml` at the Diff's home and ignores the range.
"""

from datetime import date
from typing import TYPE_CHECKING

from payload.programs.gates.gate import GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.model_assignment import (
    ASSIGNMENTS_FILE,
    HOLES,
    HUMAN,
    IMPLEMENT_KEY,
    KEYS,
    REVIEW_CLASSES,
    effective,
    effective_at,
    is_pinned,
    load_model_config,
    on_implementing_model,
    retiring,
)
from payload.programs.target_config import CONFIG_FILE, load_target_config

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.model_assignment import Assignment, ModelConfig, Pair

ROW = "HAR-GATE-MODELS"
ALIAS = Rule(ROW, "alias", ROW)
MISSING_KEY = Rule(ROW, "missing-key", ROW)
UNKNOWN_KEY = Rule(ROW, "unknown-key", ROW)
VERIFIER_ON_FILLER = Rule(ROW, "verifier-on-filler-model", ROW)
VERIFIER_ON_REVIEWER = Rule(ROW, "verifier-on-reviewer-model", ROW)
ON_IMPLEMENTING_MODEL = Rule(ROW, "review-on-implementing-model", ROW)
HUMAN_PRODUCES = Rule(ROW, "human-produces", ROW)
RULES = (
    ALIAS,
    MISSING_KEY,
    UNKNOWN_KEY,
    VERIFIER_ON_FILLER,
    VERIFIER_ON_REVIEWER,
    ON_IMPLEMENTING_MODEL,
    HUMAN_PRODUCES,
)


def judge(defaults: Mapping[str, str], overrides: Mapping[str, str]) -> list[Hit]:
    """Return every hit on the effective set: its keys, its values, then the four invariants."""
    found = {assignment.key: assignment for assignment in effective(defaults, overrides)}
    return [
        *_keys(found),
        *_values(found),
        *_separations(found, HOLES, VERIFIER_ON_FILLER),
        *_separations(found, REVIEW_CLASSES, VERIFIER_ON_REVIEWER),
        *_implementing(found),
        *_humans(found),
    ]


def _file(*assignments: Assignment | None) -> str:
    """Return the file to change: the target's when it overrides any of them, else the Payload's."""
    overridden = any(assignment is not None and assignment.overridden for assignment in assignments)
    return CONFIG_FILE if overridden else ASSIGNMENTS_FILE


def _keys(found: Mapping[str, Assignment]) -> list[Hit]:
    missing = [
        MISSING_KEY.hit(ASSIGNMENTS_FILE, f"`{key}` has no Model assignment")
        for key in sorted(KEYS)
        if key not in found
    ]
    unknown = [
        UNKNOWN_KEY.hit(_file(assignment), f"`{key}` is no key on the Payload's list")
        for key, assignment in found.items()
        if key not in KEYS
    ]
    return [*missing, *unknown]


def _values(found: Mapping[str, Assignment]) -> list[Hit]:
    return [
        ALIAS.hit(
            _file(assignment),
            f"`{key}` names `{assignment.model}`, not a pinned full model ID or `{HUMAN}`",
        )
        for key, assignment in found.items()
        if assignment.model != HUMAN and not is_pinned(assignment.model)
    ]


def _separations(found: Mapping[str, Assignment], pairs: Sequence[Pair], rule: Rule) -> list[Hit]:
    """Return a hit per pair whose checker runs on its producer's model (invariants 1 and 2)."""
    hits = []
    for pair in pairs:
        producer, checker = found.get(pair.producer), found.get(pair.checker)
        if producer is None or checker is None or checker.model == HUMAN:
            continue
        if checker.model == producer.model:
            reason = (
                f"`{pair.checker}` runs on {checker.model}, the model of `{pair.producer}` "
                "whose work it checks"
            )
            hits.append(rule.hit(_file(producer, checker), reason))
    return hits


def _implementing(found: Mapping[str, Assignment]) -> list[Hit]:
    """Return a hit per reviewer or Verifier on the implement action's model (invariant 3)."""
    implement = found.get(IMPLEMENT_KEY)
    if implement is None:
        return []
    models = {key: assignment.model for key, assignment in found.items()}
    return [
        ON_IMPLEMENTING_MODEL.hit(
            _file(implement, found[key]),
            f"`{key}` reviews an implement diff on {implement.model}, the implementing model",
        )
        for key in on_implementing_model(models, implement.model)
    ]


def _humans(found: Mapping[str, Assignment]) -> list[Hit]:
    """Return a hit per producing role assigned `human`, which only a checking role takes."""
    return [
        HUMAN_PRODUCES.hit(
            _file(assignment),
            f"`{key}` is a {role} and needs a model; `{HUMAN}` takes only a verifier's role",
        )
        for key, assignment in found.items()
        if assignment.model == HUMAN and (role := KEYS.get(key)) is not None and not role.checks
    ]


def gate(*, defaults: ModelConfig | None = None, today: Callable[[], date] = date.today) -> Gate:
    """Return the Gate holding `defaults`, the Payload's when none, with the target's overrides.

    Its warnings are dated by `today`, the clock.
    """
    config = load_model_config() if defaults is None else defaults

    def run(diff: Diff) -> list[Hit]:
        return judge(config.assignments, load_target_config(diff.home).models)

    def warn(diff: Diff) -> tuple[str, ...]:
        return retiring(effective_at(diff.home, config), config, today())

    return Gate(ROW, RULES, run, GATE_JOB, warn=warn, context=None)


GATE = gate()
