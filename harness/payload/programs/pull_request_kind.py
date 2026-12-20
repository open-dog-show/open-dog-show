"""A pull request's kind (ADR-0033, ADR-0061), read from its branch's name alone.

The gate job judges four kinds of pull request, and which Gates run depends on
the kind. A Translation PR's branch, the Translation branch, is named
`translation/<context>` by the Translation's program; a regeneration PR's is
named `regenerate/<commit>` by the regeneration program; a prose-skill PR's is
the branch a prose skill names for its commits, a storm's `storm/<n>-<...>`, a
boundary Hot spot's `hot-spot/<n>-<...>`, a Journeys ticket's `journeys/<n>`
or a research ticket's `research/<name>`, whose commits carry the
`Deviations:` trailer in place of an Evidence report (ADR-0045); every other
branch is a Slice PR's. A Slice PR whose base is a Translation branch is a re-fill PR,
judged against that branch with the open-orphan allowance. The name is read,
never the diff: the diff a Gate judges must not pick the Gates that judge it.
The read-only Gate holds each kind's diff to what that kind may change, so a
branch named for another kind may change only what that kind may; it still
skips the agent-field Gates and the pre-push hook, which the human's approval
of a Translation or regeneration PR stands in for (ADR-0074).
"""

from enum import StrEnum

from payload.programs.git import REMOTE
from payload.programs.names import kebab

TRANSLATION_PREFIX = "translation/"
REGENERATION_PREFIX = "regenerate/"
PROSE_PREFIXES = ("storm/", "hot-spot/", "journeys/", "research/")
SHORT_COMMIT = 7


class PullRequestKind(StrEnum):
    """What a pull request is, by its branch: Slice, Translation, regeneration or prose-skill."""

    SLICE = "Slice PR"
    TRANSLATION = "Translation PR"
    REGENERATION = "regeneration PR"
    PROSE = "prose-skill PR"


def kind_of(branch: str) -> PullRequestKind:
    """Return the kind of the pull request whose branch is `branch`."""
    if branch.startswith(TRANSLATION_PREFIX):
        return PullRequestKind.TRANSLATION
    if branch.startswith(REGENERATION_PREFIX):
        return PullRequestKind.REGENERATION
    if branch.startswith(PROSE_PREFIXES):
        return PullRequestKind.PROSE
    return PullRequestKind.SLICE


def is_translation_branch(revision: str) -> bool:
    """Whether `revision` names a Translation branch, on the remote or not."""
    return revision.removeprefix(REMOTE).startswith(TRANSLATION_PREFIX)


def translation_branch(context: str) -> str:
    """Return the Translation branch of the context named `context`."""
    return f"{TRANSLATION_PREFIX}{kebab(context)}"


def regeneration_branch(commit: str) -> str:
    """Return the regeneration branch that regenerates the tree at `commit`."""
    return f"{REGENERATION_PREFIX}{commit[:SHORT_COMMIT]}"
