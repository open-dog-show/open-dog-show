"""The Claude Code `Stop` hook's program (ADR-0015, ADR-0032): an Accelerator, CI the guarantee.

Claude Code runs it whenever the agent ends a turn, with the event as JSON on
stdin; the Payload's `hooks/claude-stop.json` registers it as `python -m
payload.programs.runner.stop_hook <context-home>`. The `Stop` is Claude Code's
event, not the harness's Stop, which the Gate runner's `stop` command issues.

It refuses the turn's end, exiting 2 with why on stderr, which Claude Code
hands back to the agent, when a Slice PR's branch carries work and the runner
holds neither a green report of it nor a posted Handover; otherwise it exits 0
and says nothing. The branch carries work when its commit is not the base's,
the Gate runner's default, or the work tree has a change git does not ignore. A green report is
the run log's last Claim on the branch: of the checked-out commit, with a
clean work tree, failing on nothing. A posted Handover is the copy `stop`
keeps once it has posted one, stopped on the branch. Only a Slice PR's branch
is judged, read by its name as `pull_request_kind` reads it: a Translation,
regeneration or prose-skill branch, a storm's among them, has a done its own
flow owns, the human's approval of its pull request, and its commits carry
the `Deviations:` trailer in place of an Evidence report (ADR-0045), so the
hook stays silent on it. The hook catches a turn once: when the agent is
already continuing because it refused, it stays silent, so the agent is never
held in a loop, and CI's gate job stays the guarantee whatever the agent does.
It writes nothing: the runner's own folder is never counted as a change.
"""

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from payload.programs import git
from payload.programs.evidence.fields import RUNNER_FOLDER
from payload.programs.files import read_bytes
from payload.programs.pull_request_kind import PullRequestKind, kind_of
from payload.programs.runner.handover import HANDOVER, STOP_USAGE, stopped_on
from payload.programs.runner.program import default_base
from payload.programs.runner.run_log import read_log

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.runner.run_log import LoggedClaim

SILENT, REFUSE = 0, 2
CLAIM_USAGE = "python -m payload.programs.runner.program <home>"
# The event's field that says the agent is continuing because a Stop hook refused its end.
CONTINUING = "stop_hook_active"


@dataclass(frozen=True)
class Turn:
    """What the hook knows of the turn that ends: the branch's state and the runner's records.

    `branch` is the checked-out branch's name, which says what kind of pull
    request it is; `last_claim` is the run log's last Claim on the branch, None
    when it has none.
    """

    branch: str
    head: str
    ahead: bool
    dirty: tuple[str, ...]
    last_claim: LoggedClaim | None
    handed_over: bool


def refusal(turn: Turn) -> str | None:
    """Return why the turn may not end yet, or None when it may."""
    if kind_of(turn.branch) is not PullRequestKind.SLICE:
        return None
    if turn.handed_over or not (turn.ahead or turn.dirty):
        return None
    if turn.dirty:
        return f"the work tree has changes no Claim holds: {', '.join(turn.dirty)}"
    return unclaimed(turn.last_claim, turn.head)


def unclaimed(claim: LoggedClaim | None, head: str) -> str | None:
    """Return why the last Claim holds no green report of the commit; None when it does."""
    if claim is None or claim.tip != head:
        return f"no Claim holds the checked-out commit {head[:12]}"
    return f"the last Claim is red on: {', '.join(claim.failures)}" if claim.failures else None


def told(why: str) -> str:
    """Return what the agent is told: why, the way to a green report, and the way to a Stop."""
    return (
        f"Stop hook: the turn ends with neither a green Evidence report nor a posted Handover; "
        f"{why}. Commit the work and run the Gate runner, `{CLAIM_USAGE}`, until its report is "
        f"green, or issue the Stop the loop calls for, such as `{STOP_USAGE}`."
    )


def is_continued(event: str) -> bool:
    """Whether Claude Code's event says the agent continues because the hook refused once."""
    document = cast("dict[str, Any]", json.loads(event)) if event.strip() else {}
    return document.get(CONTINUING) is True


def last_claim(claims: Sequence[LoggedClaim], branch: str) -> LoggedClaim | None:
    """Return the last Claim logged on the branch, or None when it has none."""
    on_branch = [claim for claim in claims if claim.branch == branch]
    return on_branch[-1] if on_branch else None


def handed_over(home: Path, branch: str) -> bool:
    """Whether `stop` keeps a Handover at the home that stopped on the branch."""
    kept = read_bytes(home / HANDOVER)
    stopped = None if kept is None else stopped_on(kept.decode("utf-8"))
    return stopped is not None and stopped.branch == branch


def changes(home: Path) -> tuple[str, ...]:
    """Return every change git does not ignore at the home, the runner's own folder aside."""
    return tuple(p for p in git.dirty_paths(home) if not p.startswith(f"{RUNNER_FOLDER}/"))


def turn_at(home: Path) -> Turn:
    """Return the turn as the branch checked out at the home and the runner's records show it."""
    head, branch = git.head(home), git.branch(home)
    return Turn(
        branch=branch,
        head=head,
        ahead=git.merge_base(home, default_base(home), head) != head,
        dirty=changes(home),
        last_claim=last_claim(read_log(home), branch),
        handed_over=handed_over(home, branch),
    )


def main(argv: Sequence[str], event: str) -> int:
    """Judge the turn at the home `argv` names, Claude Code's `event` given; 0 to end, 2 refused."""
    why = None if is_continued(event) else refusal(turn_at(Path(argv[0])))
    if why is None:
        return SILENT
    print(told(why), file=sys.stderr)  # noqa: T201 - Claude Code hands stderr to the agent
    return REFUSE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], sys.stdin.read()))
