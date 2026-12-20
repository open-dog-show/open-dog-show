"""The Deviations-trailer Gate, HAR-GATE-DEVTRAILER (ADR-0045): every prose-skill commit says.

A prose skill's session leaves no Evidence report, so each commit it makes
carries a `Deviations:` trailer instead, `none` or one line per instruction it
did not follow as written: the twin of HAR-GATE-EVFIELDS for those commits. A
commit is a prose skill's by the branch it is on, read from the name and never
from the diff: the Diff's kind is a prose-skill PR's (`pull_request_kind.py`),
the only kind the Gate is placed on. On such a branch every commit of the
Diff's range, a merge from main among them, is a hit when no `Deviations:`
trailer on it has a value. The trailer is self-report; what it says is never
checked here.
"""

from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.gates.gate import GATE_JOB_PROSE, Gate
from payload.programs.gates.hit import Rule
from payload.programs.judgement_set.model import ContextKind
from payload.programs.pull_request_kind import PullRequestKind

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit

ROW = "HAR-GATE-DEVTRAILER"
KEY = "Deviations"
MISSING = Rule(ROW, "trailer-missing", ROW)
RULES = (MISSING,)
SHORT_COMMIT = 7


def check(commits: Sequence[git.Trailered]) -> list[Hit]:
    """Return a hit, named by its subject, per commit with no `Deviations:` value."""
    return [
        MISSING.hit(
            commit.subject,
            f"commit {commit.commit[:SHORT_COMMIT]} carries no `{KEY}:` trailer with a value",
        )
        for commit in commits
        if not commit.values
    ]


def _run(diff: Diff) -> Sequence[Hit]:
    if diff.kind is not PullRequestKind.PROSE:
        return []
    return check(git.commit_trailers(diff.home, KEY, f"{diff.base}..{diff.tip}"))


def gate() -> Gate:
    """Return the Gate that reads the Diff's commits on a prose skill's branch; none injected."""
    return Gate(ROW, RULES, _run, GATE_JOB_PROSE, context=ContextKind.BOTH)


GATE = gate()
