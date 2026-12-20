"""The Big Picture storm program (ADR-0052): the post-cut route into a storm, and its close.

Run as `python -m payload.programs.big_picture_storm.program pause <context-home>
<feature> <parent> <name>` on a Design storm's branch, once the batch that
raised the boundary Hot spot `<name>` is committed and the human found that an
answer would change the set of contexts. It pushes the branch, then opens the
Big Picture storm ticket, labelled `wayfinder:storm`, as a sub-issue of
`<parent>`: the Effort ticket, or the Feature ticket `<feature>` itself when
that is standalone. It prints
the ticket's number, which the Design storm sets as the Hot spot's `ticket`
before it pauses. It refuses, opening nothing, a Hot spot that is no open,
unticketed boundary question, and a checkout the ticket could not read.

Run `close <target-root> <board-file> [--storm-base <ref>] [--parent <n> --storm <n>]`
on the Big Picture storm's branch before its close commit: the board check
(HAR-BP-03). It prints a `refused:` line per open Hot spot on the board and
per Fit check signal that does not fit over the board's scope against the
`CONTEXT-MAP.md` at the target's root, and a `deviation:` line per mandatory
step with no `Storm-step` commit since `--storm-base`, `origin/main` by
default, which fails nothing. Without `--parent` it posts nothing, so the
check runs before the human confirms the close. With `--parent` and
`--storm`, run once the human has, a board that fits has its result posted on
the parent, the Effort ticket or the standalone Feature ticket the storm
ticket is a sub-issue of: one comment naming each capability the storm
re-keyed, and each capability it accepted beyond its scope as a proposed
Feature entry, or, on a parent with no proposed list, as a line of the
comment. An entry the parent already holds is not written again, and the
comment carries a marker, so a rerun posts nothing twice.

Both exit 0 once done, 1 when refused, writing nothing, and 2 when an input
cannot be read or the tracker fails; `pause` also exits 2 when the ticket
opened but could not be put under its parent, naming the ticket all the same.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.big_picture_board import load_board
from payload.programs.big_picture_storm.board_check import refusals
from payload.programs.big_picture_storm.route import (
    Paused,
    listed_entries,
    marker,
    new_entries,
    result_comment,
    storm_ticket,
)
from payload.programs.context_model import parse_context_model, read_documents
from payload.programs.feature_review.entries import (
    EntryError,
    entries,
    has_proposed_list,
    proposed,
)
from payload.programs.files import ModelFileError
from payload.programs.fit_check.context_map import ContextMapError, read_context_map
from payload.programs.github import GhCli, GitHubError, Label
from payload.programs.hot_spot_ticket import RefusedError, context_path, open_hot_spot, storm_branch
from payload.programs.schemas import Mode, ModelInvalidError
from payload.programs.storm_steps import BIG_PICTURE_STORM, storm_deviations

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.big_picture_board import BigPictureBoard
    from payload.programs.github import GitHub

DONE, REFUSED, FAILED = 0, 1, 2
STORM = Label("wayfinder:storm", "5319e7", "Wayfinder storm")
FAILURES = (
    ModelFileError,
    ModelInvalidError,
    ContextMapError,
    EntryError,
    GitHubError,
    git.GitError,
)


class UnlinkedError(Exception):
    """The storm ticket opened but is no sub-issue of its parent; it names the ticket and why."""

    def __init__(self, number: int, why: GitHubError) -> None:
        """Hold the ticket that opened, and why it could not be put under its parent."""
        super().__init__(f"Big Picture storm ticket #{number} opened, but is no sub-issue: {why}")
        self.number = number


@dataclass(frozen=True)
class Pause:
    """A Design storm to pause: its home, its Feature ticket, the parent, and the Hot spot."""

    home: Path
    feature: int
    parent: int
    name: str


@dataclass(frozen=True)
class Posting:
    """Where a Big Picture close posts its result: the storm ticket's parent, and the storm ticket.

    The parent is the Effort ticket, or a standalone Feature ticket.
    """

    parent: int
    storm: int


@dataclass(frozen=True)
class Close:
    """A Big Picture close: the target's root, the board, the base, and where to post, if at all."""

    root: Path
    board: Path
    base: str
    posting: Posting | None = None


def pause(run: Pause, github: GitHub) -> int:
    """Push the Design storm's branch and open the Big Picture storm ticket; return its number.

    Raises:
        RefusedError: the Hot spot is no open, unticketed boundary question, or
            the checkout is not a storm branch the ticket could read.
        UnlinkedError: the ticket opened but could not be put under its parent.
    """
    path = context_path(run.home)
    branch = storm_branch(run.home, path)
    model = parse_context_model(read_documents(run.home), Mode.DRAFT)
    hot_spot = open_hot_spot(model.hot_spots, run.name)
    if not hot_spot.boundary:
        msg = f"`{run.name}` asks no boundary question, so it is a Hot spot ticket's"
        raise RefusedError(msg)
    ticket = storm_ticket(hot_spot, Paused(run.feature, branch, model.name, path))
    github.push(branch)
    number = github.open_issue(ticket.title, ticket.body, STORM)
    try:
        github.add_sub_issue(run.parent, number)
    except GitHubError as unlinked:
        raise UnlinkedError(number, unlinked) from unlinked
    return number


def close(run: Close, github: GitHub) -> int:
    """Run the board check and, once it fits, post the result; return as `main` does."""
    board = load_board(run.board)
    context_map = read_context_map(run.root)
    refused = refusals(board, None if context_map is None else context_map.contexts)
    for deviation in storm_deviations(run.root, run.base, BIG_PICTURE_STORM):
        _say(f"deviation: {deviation}")
    for refusal in refused:
        _say(f"refused: {refusal}")
    if refused:
        return REFUSED
    if run.posting is not None:
        _say(_post(board, run.posting, github))
    _say("the board fits: make the close commit")
    return DONE


def _post(board: BigPictureBoard, posting: Posting, github: GitHub) -> str:
    """Post the storm's result on its parent once; return what was done.

    The entries go first, each only if the parent does not hold it yet, then
    the marked comment: a rerun after a failed comment writes no entry twice.
    """
    parent, storm = posting.parent, posting.storm
    if any(c.body.startswith(marker(storm)) for c in github.comments(parent)):
        return f"the result of #{storm} is already posted on #{parent}"
    comment = result_comment(storm, board.scope)
    accepted = new_entries(storm, board.proposed)
    body = github.read_issue(parent).body
    if not has_proposed_list(body):
        github.comment(parent, comment + listed_entries(accepted))
        return f"posted the result of #{storm} on #{parent}: {len(accepted)} capabilities listed"
    held = {(entry.capability, entry.raised_by) for entry in entries(body)}
    unwritten = [entry for entry in accepted if (entry.capability, entry.raised_by) not in held]
    if unwritten:
        for entry in unwritten:
            body, _ = proposed(body, entry)
        github.edit_issue(parent, body)
    github.comment(parent, comment)
    return f"posted the result of #{storm} on #{parent}: {len(unwritten)} proposed Feature entries"


def main(argv: Sequence[str] | None = None, github: GitHub | None = None) -> int:
    """Run the `pause` or `close` that `argv` names; 0 done, 1 refused, 2 failed."""
    arguments = _arguments(argv)
    port = github or GhCli(arguments.root)
    try:
        if arguments.command == "pause":
            return _paused(
                Pause(arguments.root, arguments.feature, arguments.parent, arguments.name), port
            )
        return close(_close(arguments), port)
    except RefusedError as refused:
        print(f"big picture storm: {refused}", file=sys.stderr)  # noqa: T201 - why nothing opened
        return REFUSED
    except FAILURES as failed:
        print(f"big picture storm: {failed}", file=sys.stderr)  # noqa: T201 - what failed
        return FAILED


def _close(arguments: argparse.Namespace) -> Close:
    posting = None
    if arguments.parent is not None:
        posting = Posting(arguments.parent, arguments.storm)
    return Close(arguments.root, arguments.board, arguments.storm_base, posting)


def _paused(run: Pause, github: GitHub) -> int:
    try:
        number = pause(run, github)
    except UnlinkedError as unlinked:
        print(f"big picture storm: {unlinked}", file=sys.stderr)  # noqa: T201 - what failed
        _set_ticket(unlinked.number, run)
        return FAILED
    _set_ticket(number, run)
    return DONE


def _set_ticket(number: int, run: Pause) -> None:
    _say(
        f"Big Picture storm ticket #{number} opened for #{run.feature}. Set `ticket: {number}` "
        f"on `{run.name}`, commit that alone, push the branch and end the session."
    )


def _say(line: str) -> None:
    print(line)  # noqa: T201 - what the program found and did


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="big_picture_storm", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pausing = commands.add_parser("pause", help="open a Big Picture storm from a boundary Hot spot")
    pausing.add_argument("root", type=Path, help="the context's home, holding context-model/")
    pausing.add_argument("feature", type=int, help="the Feature ticket the Design storm runs on")
    pausing.add_argument(
        "parent", type=int, help="the Effort ticket, or a standalone Feature ticket"
    )
    pausing.add_argument("name", help="the boundary Hot spot's name")
    closing = commands.add_parser("close", help="run the board check and post the result")
    closing.add_argument("root", type=Path, help="the target's root, where CONTEXT-MAP.md is")
    closing.add_argument("board", type=Path, help="the Big Picture board file")
    closing.add_argument("--storm-base", default="origin/main", help="the storm branch's base")
    closing.add_argument(
        "--parent",
        type=int,
        help="the Effort ticket, or the standalone Feature ticket, the storm ticket is under",
    )
    closing.add_argument("--storm", type=int, help="the Big Picture storm ticket")
    return parser


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = _parser()
    arguments = parser.parse_args(argv)
    if arguments.command == "close" and (arguments.parent is None) != (arguments.storm is None):
        parser.error("--parent and --storm post the result together, so give both or neither")
    return arguments


if __name__ == "__main__":
    sys.exit(main())
