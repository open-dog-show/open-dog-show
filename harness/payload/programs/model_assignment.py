"""The Model assignments (ADR-0047, ADR-0052): which model each model-calling step and role runs on.

The Payload's defaults are config, `model-assignments.yml`, validated against
its schema, beside the dated retirement list and how many days ahead of a
retirement HAR-GATE-MODELS warns. The key list and the relations the four
invariants hold between keys live here, once: a Hole's filler and its
verifier, a Review class's reviewer and its Verifier, the implement action
and every key that reviews its diff, and which roles check another's work, the
only ones `human` may take. A target overrides a key in its `harness.yml`;
the effective set is the defaults with the overrides laid over them.

Run as `python -m payload.programs.model_assignment <target-root>`, it prints
the effective set, each override marked, and a warning per key on a model the
retirement list dates within the warning lead, or past it, as HAR-GATE-MODELS
warns in a Claim. Both read the clock only to date the warning, and the
command exits 0: a retirement warns, never fails.
"""

import argparse
import re
import sys
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, cast

from payload.programs.files import PAYLOAD, read_yaml
from payload.programs.schemas import Definition, validate
from payload.programs.target_config import CONFIG_FILE, load_target_config

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

ASSIGNMENTS_FILE = "model-assignments.yml"
ASSIGNMENTS = PAYLOAD / ASSIGNMENTS_FILE
HUMAN = "human"
# A full Claude model ID ends in a number, its version or its date; an alias
# (`opus`, `inherit`), a moving `-latest` and a `[1m]` variant do not.
PINNED = re.compile(r"claude-[a-z0-9-]*[0-9]")


class Role(StrEnum):
    """What a key's model does: produce work, check another's, or hold a conversation."""

    HOLE_FILLER = "Hole filler"
    HOLE_VERIFIER = "Hole verifier"
    IMPLEMENT = "implement action"
    REVIEWER = "reviewer"
    FINDING_VERIFIER = "Verifier"
    PERSONA = "persona pass"
    CONVERSATION = "conversation"

    @property
    def checks(self) -> bool:
        """Whether the role checks another's work, so `human` may take it (invariant 4)."""
        return self in {Role.HOLE_VERIFIER, Role.FINDING_VERIFIER}


@dataclass(frozen=True)
class Pair:
    """A producing key and the key that checks its work, which must run on another model."""

    producer: str
    checker: str


IMPLEMENT_KEY = "implement"
PERSONA_KEY = "persona-pass"
TRANSLATION = Pair("translation.filler", "translation.verifier")
HOLES = (
    Pair("feature-cut.filler", "feature-cut.verifier"),
    Pair("fit-check.proposals", "fit-check.verifier"),
    TRANSLATION,
)
REVIEW_CLASSES = (
    Pair("review.compliance.reviewer", "review.compliance.verifier"),
    Pair("review.disposition.reviewer", "review.disposition.verifier"),
    Pair("review.defect.reviewer", "review.defect.verifier"),
)
REVIEW_KEYS = tuple(key for pair in REVIEW_CLASSES for key in (pair.producer, pair.checker))
CONVERSATIONS = (
    "big-picture-storm",
    "design-storm",
    "domain-modeling",
    "drafting-skill",
    "hot-spot-session",
    "journeys-draft",
)
KEYS: Mapping[str, Role] = MappingProxyType(
    {
        **{pair.producer: Role.HOLE_FILLER for pair in HOLES},
        **{pair.checker: Role.HOLE_VERIFIER for pair in HOLES},
        **{pair.producer: Role.REVIEWER for pair in REVIEW_CLASSES},
        **{pair.checker: Role.FINDING_VERIFIER for pair in REVIEW_CLASSES},
        IMPLEMENT_KEY: Role.IMPLEMENT,
        PERSONA_KEY: Role.PERSONA,
        **dict.fromkeys(CONVERSATIONS, Role.CONVERSATION),
    }
)


class AssignmentError(Exception):
    """A step has no model to run on, or a role the human may not take is left to it."""


@dataclass(frozen=True)
class Retirement:
    """A model on the retirement list and the date it retires."""

    model: str
    date: date


@dataclass(frozen=True)
class ModelConfig:
    """The Payload's default per key, the dated retirement list, and the warning lead in days."""

    assignments: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    retirements: tuple[Retirement, ...] = ()
    warning_days: int = 0


@dataclass(frozen=True)
class Assignment:
    """One key of the effective set, its model, and whether the target's override set it."""

    key: str
    model: str
    overridden: bool


def is_pinned(model: str) -> bool:
    """Whether `model` is a pinned full Claude model ID, never an alias."""
    return PINNED.fullmatch(model) is not None


def load_model_config(path: Path = ASSIGNMENTS) -> ModelConfig:
    """Read and validate the Model assignments at `path`, the Payload's by default."""
    document = read_yaml(path)
    validate(document, Definition("model-assignments.schema.json", "config"), path.name)
    config = cast("dict[str, Any]", document)
    return ModelConfig(
        MappingProxyType(dict(config["assignments"])),
        tuple(
            Retirement(entry["model"], date.fromisoformat(entry["date"]))
            for entry in config["retirements"]
        ),
        config["warning_days"],
    )


def effective(defaults: Mapping[str, str], overrides: Mapping[str, str]) -> tuple[Assignment, ...]:
    """Return the effective set in key order: each default, unless the target overrides it.

    An override of a key the defaults lack is kept, so the Gate can name it.
    """
    return tuple(
        Assignment(key, overrides[key], overridden=True)
        if key in overrides
        else Assignment(key, defaults[key], overridden=False)
        for key in sorted({*defaults, *overrides})
    )


def effective_at(root: Path, config: ModelConfig) -> tuple[Assignment, ...]:
    """Return the effective set of the target at `root`: `config`'s defaults under its overrides."""
    return effective(config.assignments, load_target_config(root).models)


def assigned_model(root: Path, key: str) -> str:
    """Return the model `key` runs on at the target's root, or raise naming why it runs on none.

    A key off the list, or one assigned `human`, has no model to run.
    """
    model = _effective_model(root, key)
    if model is None or model == HUMAN:
        msg = f"`{key}` is assigned {model or 'nothing'}, so no model runs it"
        raise AssignmentError(msg)
    return model


def checking_model(root: Path, key: str) -> str | None:
    """Return the model a checking role runs on at the target's root, None when the human takes it.

    Only a role that checks another's work may be left to the human (invariant 4),
    so any other key, like one off the list, raises.
    """
    model = _effective_model(root, key)
    if not KEYS[key].checks:
        msg = f"`{key}` checks no one's work, so the human cannot take it"
        raise AssignmentError(msg)
    if model is None:
        msg = f"`{key}` is assigned nothing"
        raise AssignmentError(msg)
    return None if model == HUMAN else model


def _effective_model(root: Path, key: str) -> str | None:
    """Return the effective value of `key` at the target's root, a model or `human`, if any."""
    if key not in KEYS:
        msg = f"`{key}` is no Model assignment key"
        raise AssignmentError(msg)
    return {a.key: a.model for a in effective_at(root, load_model_config())}.get(key)


def on_implementing_model(assignments: Mapping[str, str], implementing: str) -> tuple[str, ...]:
    """Return the review keys, reviewers and Verifiers, that run on the implementing model.

    The Gate passes the implement action's assignment; the Ticket review, the
    model the implement run's `modelUsage` names. `human` implements nothing,
    so it shares no model.
    """
    if implementing == HUMAN:
        return ()
    return tuple(key for key in sorted(REVIEW_KEYS) if assignments.get(key) == implementing)


def retiring(
    assignments: Sequence[Assignment], config: ModelConfig, today: date
) -> tuple[str, ...]:
    """Return a warning per key whose model retires within the warning lead of `today`, or did."""
    lead = timedelta(days=config.warning_days)
    dates = {retirement.model: retirement.date for retirement in config.retirements}
    return tuple(
        f"`{assignment.key}` runs on {assignment.model}, which retires on {retires.isoformat()}"
        for assignment in assignments
        if (retires := dates.get(assignment.model)) is not None and today >= retires - lead
    )


def _report(assignment: Assignment) -> str:
    marked = f" ({CONFIG_FILE})" if assignment.overridden else ""
    return f"{assignment.key}: {assignment.model}{marked}"


def main(argv: Sequence[str] | None = None, today: date | None = None) -> int:
    """Print the target's effective Model assignments and their retirement warnings; exit 0."""
    parser = argparse.ArgumentParser(prog="model_assignment", description=__doc__)
    parser.add_argument("root", type=Path, help="the target's root, where harness.yml is")
    arguments = parser.parse_args(argv)
    config = load_model_config()
    found = effective_at(arguments.root, config)
    print("\n".join(_report(assignment) for assignment in found))  # noqa: T201 - the report
    for warning in retiring(found, config, today or date.today()):  # noqa: DTZ011 - the shell
        print(f"warning: {warning}")  # noqa: T201 - the report
    return 0


if __name__ == "__main__":
    sys.exit(main())
