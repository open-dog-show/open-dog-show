"""The Storm-step trailers (ADR-0041, ADR-0045): the steps a storm walked, and those it skipped.

A storm commits each decided batch on its branch with a `Storm-step: <n> <name>`
trailer naming the recipe step the batch belongs to, so a session resumes from
the latest one. The missing-step check reads those trailers over the storm
branch's own commits at the close: a mandatory step no commit names is a
silent Deviation, and so is a trailer that names no step of the recipe, since
it walks none. The close itself is not owed, because the check runs inside
it, before the close's own commit. A storm reopened on a Slice the
Translation returned (ADR-0026, ADR-0027) enters at the step that owns the
returned element: its first batch carries a `Storm-reopened: <n> <name>`
trailer naming that step, and the check owes only the mandatory steps from
the one it names on, so the steps it did not rerun are no Deviation. A `Storm-reopened`
value that names no step reopens nothing and is a Deviation itself. The
check takes its recipe as a value: the Design storm's, and the Big Picture
storm's (ADR-0052), whose close's board check reads it the same way.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs import git

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

TRAILER = "Storm-step"
REOPENED = "Storm-reopened"


@dataclass(frozen=True)
class Step:
    """One step of a storm's recipe: its number, its name, and whether every storm walks it."""

    number: int
    name: str
    mandatory: bool = True

    @property
    def trailer(self) -> str:
        """Return the `Storm-step` trailer's value for a batch of this step."""
        return f"{self.number} {self.name}"


@dataclass(frozen=True)
class Recipe:
    """A storm's recipe: the storm it is for and its steps in order, the close last."""

    storm: str
    steps: tuple[Step, ...]

    @property
    def close(self) -> Step:
        """Return the close, the recipe's last step, inside which the check runs."""
        return self.steps[-1]

    @property
    def owed(self) -> tuple[Step, ...]:
        """Return the mandatory steps the check owes a `Storm-step` commit: all but the close."""
        return tuple(step for step in self.steps[:-1] if step.mandatory)


DESIGN_STORM = Recipe(
    "Design storm",
    (
        Step(0, "framing"),
        Step(1, "assumed-and-still-to-check"),
        Step(2, "events"),
        Step(3, "sources"),
        Step(4, "read-models"),
        Step(5, "aggregates"),
        Step(6, "branches"),
        Step(7, "are-we-over"),
        Step(8, "persona-pass", mandatory=False),
        Step(9, "write-up"),
        Step(10, "close"),
    ),
)


BIG_PICTURE_STORM = Recipe(
    "Big Picture storm",
    (
        Step(0, "framing"),
        Step(1, "events"),
        Step(2, "timeline"),
        Step(3, "persona-pass", mandatory=False),
        Step(4, "pivotal-events"),
        Step(5, "swimlanes"),
        Step(6, "people-and-systems"),
        Step(7, "boundary-candidates"),
        Step(8, "distillate"),
        Step(9, "close"),
    ),
)


def owed_steps(recipe: Recipe, reopened: Sequence[str] = ()) -> tuple[Step, ...]:
    """Return the steps `recipe` owes a storm: all it owes, or those from the earliest reopening.

    A `reopened` value that is no step's exact trailer reopens nothing.
    """
    named = set(reopened)
    entries = [step.number for step in recipe.steps if step.trailer in named]
    first = min(entries, default=0)
    return tuple(step for step in recipe.owed if step.number >= first)


def missing_steps(
    recipe: Recipe, values: Sequence[str], reopened: Sequence[str] = ()
) -> tuple[Step, ...]:
    """Return each step the storm owes that no trailer value among `values` names, in step order."""
    walked = set(values)
    return tuple(step for step in owed_steps(recipe, reopened) if step.trailer not in walked)


def unknown_values(recipe: Recipe, values: Sequence[str]) -> tuple[str, ...]:
    """Return each trailer value that is no step's exact trailer in `recipe`, once each, sorted."""
    known = {step.trailer for step in recipe.steps}
    return tuple(sorted({value for value in values if value not in known}))


def early_steps(
    recipe: Recipe, values: Sequence[str], reopened: Sequence[str] = ()
) -> tuple[tuple[Step, Step], ...]:
    """Return each step first entered before an owed step that is walked only later.

    `values` are the `Storm-step` values oldest first. Each pair is the step
    entered early and the first owed step before it not walked yet, once per
    step. A step never walked is missing, not early; a return to a walked step
    is in order, and so is the close, whose entry the missing-step check holds.
    """
    numbered = {step.trailer: step for step in recipe.steps[:-1]}
    owed = owed_steps(recipe, reopened)
    walked: set[str] = set()
    early: list[tuple[Step, Step]] = []
    for at, value in enumerate(values):
        step = numbered.get(value)
        if step is None or value in walked:
            continue
        later = set(values[at + 1 :])
        skipped = [o for o in owed if o.number < step.number and o.trailer not in walked]
        before = [o for o in skipped if o.trailer in later]
        if before:
            early.append((step, before[0]))
        walked.add(value)
    return tuple(early)


def deviations(
    recipe: Recipe, values: Sequence[str], reopened: Sequence[str] = ()
) -> tuple[str, ...]:
    """Return a silent Deviation per missing step, then one per trailer naming no step.

    `values` are the `Storm-step` trailers' values, `reopened` the `Storm-reopened` ones.
    """
    storm = f"the {recipe.storm}"
    missing = (
        f"{storm}'s mandatory step `{step.trailer}` has no `{TRAILER}` commit"
        for step in missing_steps(recipe, values, reopened)
    )
    unknown = (
        f"a `{key}: {value}` trailer names no step of {storm}"
        for key, given in ((TRAILER, values), (REOPENED, reopened))
        for value in unknown_values(recipe, given)
    )
    return (*missing, *unknown)


def storm_deviations(root: Path, base: str, recipe: Recipe = DESIGN_STORM) -> tuple[str, ...]:
    """Return the storm's silent Deviations against `recipe` over the commits since `base`.

    Raises:
        GitError: `root` is in no repository, or `base` names no commit.
    """
    commits = f"{base}..HEAD"
    values = git.trailer_values(root, TRAILER, commits)
    return deviations(recipe, values, git.trailer_values(root, REOPENED, commits))
