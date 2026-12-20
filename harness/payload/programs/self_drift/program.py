"""The target-side Self-drift check's program (ADR-0050): print its findings, never fail on them.

`python -m payload.programs.self_drift.program <target-root> [--base <revision> | --ci]`
reads the target at `<target-root>` and prints the findings as Markdown. With
no base it reads the whole target, its own lines and the Payload's fit, as
the Install check does (#181). With `--base` it reads only the target's own
instruction files changed from that revision to `HEAD`, as the gate job's
step does on a pull request, and `--ci` takes the base the gate job's Diff
runs from, the open pull request's, and also writes any findings into CI's
comment on the pushed commit, the one the human merges from (ADR-0050),
between markers of their own above its Claim record; with no such comment,
or one it cannot edit, they stay in the printed report alone. It exits 0
whatever it finds, and 2, naming why, on a command line it cannot read or a
target it cannot read.
"""

import sys
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.github import GhCli, GitHubError
from payload.programs.payload_lock import LockError
from payload.programs.runner.ci import own_comment
from payload.programs.runner.comment import with_self_drift
from payload.programs.runner.counter import ClaimRecord
from payload.programs.runner.program import ci_base
from payload.programs.self_drift.conventions import ConventionsError
from payload.programs.self_drift.target import Findings, findings, read_target, render

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.github import GitHub

USAGE = "usage: self_drift.program <target-root> [--base <revision> | --ci]"
REPORTED = 0
REFUSED = 2


class UsageError(Exception):
    """The command line is not the program's."""


def parse(argv: Sequence[str]) -> tuple[Path, str | None, bool]:
    """Return the target's root, the base revision if given, and whether CI names the base.

    Raises:
        UsageError: the command line is not `<target-root> [--base <revision> | --ci]`.
    """
    match list(argv):
        case [root]:
            return Path(root), None, False
        case [root, "--base", base]:
            return Path(root), base, False
        case [root, "--ci"]:
            return Path(root), None, True
        case _:
            raise UsageError(USAGE)


def touched(root: Path, base: str) -> frozenset[str]:
    """Return every path changed from `base` to `HEAD` at the target's root."""
    return frozenset(git.changed_paths(root, base, "HEAD"))


def main(argv: Sequence[str] | None = None, github: GitHub | None = None) -> int:
    """Print the target's Self-drift findings; return 0, or 2 when it cannot run.

    In CI they also go into CI's comment on the commit; the GitHub port is the
    `gh` command line's unless given.
    """
    try:
        root, base, in_ci = parse(sys.argv[1:] if argv is None else argv)
    except UsageError as wrong:
        print(wrong, file=sys.stderr)  # noqa: T201 - the refusal
        return REFUSED
    try:
        port = (github or GhCli(root)) if in_ci else None
        found = found_on(root, ci_base(root, port) if port is not None else base)
    except (LockError, ConventionsError, git.GitError) as unread:
        refusal = f"self-drift: the target at {root} cannot be read: {unread}"
        print(refusal, file=sys.stderr)  # noqa: T201 - the refusal
        return REFUSED
    print(render(found))  # noqa: T201 - the report
    if port is not None and (found.own or found.fit):
        comment_on_commit(root, render(found), port)
    return REPORTED


def found_on(root: Path, base: str | None) -> Findings:
    """Return the findings on the target at `root`, the whole target, or only what `base` changed.

    Raises:
        LockError: the target's Payload lock is not the lock's shape.
        ConventionsError: the convention list is not its shape.
        GitError: `root` is no repository, or `base` no revision of it.
    """
    target = read_target(root)
    return findings(target, None if base is None else touched(root, base))


def comment_on_commit(root: Path, section: str, github: GitHub) -> None:
    """Write `section` into CI's Gate-set comment on the checked-out commit, if it has one.

    A tracker that refuses the edit is named on stderr and never fails the step.
    """
    try:
        pull = github.open_pull_request(git.branch(root))
        if pull is None:
            return
        record = ClaimRecord(git.head(root), ())
        comment = own_comment(github.comments(pull.number), record)
        if comment is not None:
            github.edit_comment(comment.id, with_self_drift(comment.body, section))
    except GitHubError as refused:
        print(f"self-drift: the comment was not written: {refused}", file=sys.stderr)  # noqa: T201 - the refusal


if __name__ == "__main__":
    sys.exit(main())
