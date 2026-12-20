"""The silent Deviations the Gate runner proves over a Diff (ADR-0034, ADR-0045).

A Deviation the agent did not report can still be proved from what the Diff's
commits hold, without its cooperation. Each is found at the commit that proves
it, so a later push that proves it again rewrites its one Scoreboard record.

- **A storm's skipped or early step.** When the range holds a storm's close,
  its `Storm-step: <n> close` commit, the missing-step check runs over the
  range's trailers (`storm_steps.py`): each mandatory step with no commit, and
  each trailer that names no step of the recipe, is a Deviation; so is a step
  entered before an earlier mandatory step that the storm walked only later,
  the skill's steps run out of their recipe's order. No runtime hook log of
  the skills a session invokes exists yet, so the step order is the order the
  runner can prove.
- **A program's job done by hand.** One of the branch's own commits that
  changes what the Translation or the generator writes, the Code model, the
  Region manifest or a generated file either end's manifest lists, and is not
  the Translation's or the regeneration's own commit, named by the title its
  program gives it. On a Slice PR it breaks the implement action's
  instruction, on a Translation PR the Translation skill's; a regeneration PR
  is the generator's own, which the read-only Gate holds, and a prose-skill
  PR, a storm's among them, changes no program's output.
- **A Hole filled off-schema.** An entry of the Translation ledger that the
  range adds or changes and that is off its Hole kind's shape or options: the
  Translation refuses such a fill, so the entry was written by hand.

Each is a `Deviation` whose reason is "noticed afterwards": the agent did not
follow the instruction, and the runner noticed.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from payload.programs import git, regenerate
from payload.programs.code_model import DIRECTORY as CODE_MODEL
from payload.programs.files import parse_yaml
from payload.programs.generator.core import MANIFEST
from payload.programs.pull_request_kind import PullRequestKind
from payload.programs.region_manifest import parse_region_manifest
from payload.programs.runner.records import Deviation, Reason
from payload.programs.storm_steps import (
    BIG_PICTURE_STORM,
    DESIGN_STORM,
    REOPENED,
    TRAILER,
    Recipe,
    early_steps,
    missing_steps,
    unknown_values,
)
from payload.programs.translation import pull_request as translation_pr
from payload.programs.translation.ledger import LEDGER_PATH, entry_problem

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from payload.programs.gates.gate import Diff

SHORT_COMMIT = 7
STEP_ORDER = "Each step has an entry condition, a leave condition and a file."
EXACT_TRAILER = (
    "Its batches carry its `Storm-step` trailer, written exactly as this table gives it."
)
IMPLEMENT_RULE = (
    "Never change a Scenario test, a model file or a generated file to make a test pass."
)
TRANSLATION_BY_HAND = "Do not alter it, add flags, or run its steps by hand"
TRANSLATION_LEDGER_RULE = "Never edit a model, the ledger or a generated file to make it pass."
# What each program titles its own commit, its context left off.
PROGRAM_TITLES = (translation_pr.title(""), regenerate.title(""))


@dataclass(frozen=True)
class Instruction:
    """One instruction a silent Deviation breaks: the skill, rule file or program, and its quote."""

    skill: str
    quote: str

    def noticed(self, instead: str, at: str) -> Deviation:
        """Return the Deviation of not following it: `instead` done, proved at the commit `at`."""
        return Deviation(self.skill, self.quote, instead, Reason.NOTICED_AFTERWARDS, at)


IMPLEMENT = Instruction("implement", IMPLEMENT_RULE)
TRANSLATION = Instruction("translation", TRANSLATION_BY_HAND)
TRANSLATION_LEDGER = Instruction("translation", TRANSLATION_LEDGER_RULE)


@dataclass(frozen=True)
class StormSkill:
    """A storm skill: its recipe, its name, and its SKILL.md's mandatory-steps instruction."""

    recipe: Recipe
    skill: str
    mandatory: str

    def instruction(self, quote: str) -> Instruction:
        """Return the instruction of this skill that `quote` quotes."""
        return Instruction(self.skill, quote)


STORM_SKILLS = (
    StormSkill(
        DESIGN_STORM,
        "design-storm",
        "Every step except 8 is mandatory, and each leaves at least one commit with its trailer.",
    ),
    StormSkill(
        BIG_PICTURE_STORM,
        "big-picture-storm",
        "Every step except 3 is mandatory, and each leaves at least one commit with its trailer.",
    ),
)


@dataclass(frozen=True)
class Walk:
    """A storm's walk over the range: its `Storm-step` and `Storm-reopened` values, its close.

    The `Storm-step` values are oldest first; `close` is the commit of the last close.
    """

    values: tuple[str, ...]
    reopened: tuple[str, ...]
    close: str


def proved(diff: Diff) -> tuple[Deviation, ...]:
    """Return every silent Deviation the Diff proves: storm steps, programs' jobs, Hole fills."""
    return (*storm_steps(diff), *programs_by_hand(diff), *holes_off_schema(diff))


def storm_steps(diff: Diff) -> tuple[Deviation, ...]:
    """Return each skipped, unknown or early step of a storm whose close the range holds."""
    revisions = f"{diff.base}..{diff.tip}"
    commits = git.commit_trailers(diff.home, TRAILER, revisions)
    values = tuple(value for commit in commits for value in commit.values)
    reopened = git.trailer_values(diff.home, REOPENED, revisions)
    return tuple(
        deviation
        for storm in STORM_SKILLS
        for close in _closes(commits, storm.recipe)[-1:]
        for deviation in walked(storm, Walk(values, reopened, close))
    )


def _closes(commits: Sequence[git.Trailered], recipe: Recipe) -> list[str]:
    return [c.commit for c in commits if recipe.close.trailer in c.values]


def walked(storm: StormSkill, walk: Walk) -> Iterator[Deviation]:
    """Yield the Deviations of one storm's walk, each found at its close."""
    recipe, name, close = storm.recipe, f"the {storm.recipe.storm}", walk.close
    for step in missing_steps(recipe, walk.values, walk.reopened):
        instead = f"{name}'s mandatory step `{step.trailer}` has no `{TRAILER}` commit"
        yield storm.instruction(storm.mandatory).noticed(instead, close)
    for key, given in ((TRAILER, walk.values), (REOPENED, walk.reopened)):
        for value in unknown_values(recipe, given):
            instead = f"a `{key}: {value}` trailer names no step of {name}"
            yield storm.instruction(EXACT_TRAILER).noticed(instead, close)
    for step, owed in early_steps(recipe, walk.values, walk.reopened):
        instead = f"step `{step.trailer}` was entered before step `{owed.trailer}` was committed"
        yield storm.instruction(STEP_ORDER).noticed(instead, close)


def programs_by_hand(diff: Diff) -> tuple[Deviation, ...]:
    """Return each own commit that changes a program's output and is not that program's."""
    if diff.kind in {PullRequestKind.REGENERATION, PullRequestKind.PROSE}:
        return ()
    broken = IMPLEMENT if diff.kind is PullRequestKind.SLICE else TRANSLATION
    generated = _generated(diff, diff.base) | _generated(diff, diff.tip)
    found = []
    for commit in git.own_commits(diff.home, diff.base, diff.tip):
        written = [path for path in commit.paths if _programs(path, generated)]
        if written and not commit.subject.startswith(PROGRAM_TITLES):
            instead = (
                f"commit {commit.commit[:SHORT_COMMIT]} changed {', '.join(written)} by hand,"
                " which a program writes"
            )
            found.append(broken.noticed(instead, commit.commit))
    return tuple(found)


def _programs(path: str, generated: frozenset[str]) -> bool:
    """Whether a program writes `path`: the Code model, the Region manifest, a generated file."""
    return path.startswith(f"{CODE_MODEL}/") or path == MANIFEST or path in generated


def _generated(diff: Diff, revision: str) -> frozenset[str]:
    """Return the generated files the Region manifest at `revision` lists; none without one."""
    found = git.show_optional(diff.home, revision, MANIFEST)
    if found is None:
        return frozenset()
    return frozenset(parse_region_manifest(parse_yaml(found.decode("utf-8"))).generated)


def holes_off_schema(diff: Diff) -> tuple[Deviation, ...]:
    """Return each Translation-ledger entry the range adds or changes off its Hole's schema."""
    if LEDGER_PATH not in git.changed_paths(diff.home, diff.base, diff.tip):
        return ()
    before = _entries(git.show_optional(diff.home, diff.base, LEDGER_PATH))
    revisions = f"{diff.base}..{diff.tip}"
    at = git.last_own_commit(diff.home, revisions, LEDGER_PATH) or diff.tip
    return tuple(
        TRANSLATION_LEDGER.noticed(f"{LEDGER_PATH}: {problem}", at)
        for entry in _entries(git.show_optional(diff.home, diff.tip, LEDGER_PATH))
        if entry not in before and (problem := entry_problem(entry)) is not None
    )


def _entries(content: bytes | None) -> list[object]:
    """Return the ledger's entry documents as written; none where it holds no list of them.

    Read raw, never through the ledger's schema: an entry off its Hole's shape
    is what this check proves, so a ledger the schema would refuse is read all
    the same, and each entry is judged alone (`entry_problem`).
    """
    document = None if content is None else parse_yaml(content.decode("utf-8"))
    if not isinstance(document, dict):
        return []
    entries = cast("dict[str, Any]", document).get("entries")
    return list(entries) if isinstance(entries, list) else []
