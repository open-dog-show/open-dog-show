"""The Hot spot ticket program (ADR-0041): a Hot spot deferred from a storm to a fresh session.

Run as `python -m payload.programs.hot_spot_ticket <context-home> <feature-ticket> <name>`
on the storm branch, once the batch that raised the Hot spot `<name>` is
committed. It pushes the branch, so the ticket's session can read the entry
there, then opens the Hot spot ticket, `Hot spot: <question>`, labelled
`hot-spot`, as a sub-issue of the Feature ticket. Its body holds the entry's
fields, the storm branch and the file to read on it, and who applies the
answer: the storm session, the branch's only writer. A boundary Hot spot's
body adds that its session settles it through `/domain-modeling` on
`CONTEXT-MAP.md`, in a pull request of its own to main.

A Big Picture storm (ADR-0052) keeps its Hot spots on its board, so it runs
the program with `--board <board-file>` and its storm ticket in place of the
Feature ticket: the Hot spot is read off the board, and the ticket opens
under the storm ticket. A boundary Hot spot there is the storm's own
question, its answer carried by the storm's own pull request, so its body
adds nothing about `/domain-modeling`.

The program writes nothing to the model: it prints the ticket's number, and
the storm session sets `ticket` on the entry and commits that alone. It
refuses, opening nothing, a name no open Hot spot has, a `branch` Hot spot,
which step 6 explores and never tickets, one already deferred, an entry the
storm has not committed, and a checkout on main or on no branch.

It exits 0 once the ticket is open, and 2 when it refuses or fails having
opened nothing. When the ticket opens but cannot be added under the Feature
ticket, it exits 1 naming the ticket all the same, so the storm sets `ticket`
on the entry and never opens a second one.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.big_picture_board import load_board
from payload.programs.context_model import (
    CONTEXT_FILE,
    DIRECTORY,
    HotSpotKind,
    parse_context_model,
    read_documents,
)
from payload.programs.files import ModelFileError
from payload.programs.github import GhCli, GitHubError, Label
from payload.programs.schemas import Mode, ModelInvalidError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.context_model import HotSpot
    from payload.programs.github import GitHub

DEFERRED, UNLINKED, REFUSED = 0, 1, 2
HOT_SPOT = Label("hot-spot", "d876e3", "A Hot spot deferred from a storm to a fresh session")
NO_STORM_BRANCH = frozenset({"main", "HEAD"})
APPLIED_BY = "Answer on this ticket; the storm session applies the answer."
BOUNDARY = (
    "This is a boundary question. Its session settles it through `/domain-modeling` on "
    "`CONTEXT-MAP.md`, in a pull request of its own to main; once that merges, the storm "
    "session takes main and resolves the Hot spot."
)


class RefusedError(Exception):
    """The Hot spot is not one to defer to a ticket now; the message says why."""


class UnlinkedError(Exception):
    """The ticket opened but is no sub-issue of the Feature ticket; it names the ticket and why."""

    def __init__(self, number: int, why: GitHubError) -> None:
        """Hold the ticket that opened, and why it could not be added under the Feature ticket."""
        super().__init__(f"Hot spot ticket #{number} opened, but is no sub-issue: {why}")
        self.number = number


@dataclass(frozen=True)
class Deferral:
    """A Hot spot to defer: the home, the ticket it goes under, its name, and any board file.

    `board` is a Big Picture storm's board, None for a Design storm's Context model.
    """

    home: Path
    feature: int
    name: str
    board: Path | None = None


@dataclass(frozen=True)
class Source:
    """Where the ticket's session reads the Hot spot: the storm branch, the file, which kind."""

    branch: str
    file: str
    on_board: bool = False


def ticket_body(hot_spot: HotSpot, source: Source) -> str:
    """Return the Hot spot ticket's body: the entry's fields, where to read it, who applies it."""
    rows = (
        ("name", hot_spot.name),
        ("kind", hot_spot.kind),
        ("about", ", ".join(hot_spot.about)),
        ("raised_by", hot_spot.raised_by),
        ("basis", f"{hot_spot.basis}: {hot_spot.basis_detail}"),
        ("why", hot_spot.why),
        ("answer_by", hot_spot.answer_by),
        ("boundary", "true" if hot_spot.boundary else "false"),
        ("raised", f"{hot_spot.raised.feature}, {hot_spot.raised.date}"),
    )
    table = "\n".join(
        [
            "| Field | Value |",
            "|---|---|",
            *(f"| `{key}` | {_cell(value)} |" for key, value in rows),
        ]
    )
    read = f"Read `{source.file}` there" + (
        "" if source.on_board else ", and the Slices `about` names"
    )
    sections = [
        f"**{hot_spot.question}**",
        table,
        (
            f"The storm branch is `{source.branch}`. {read}; the storm's transcript is not this "
            "session's to read."
        ),
        *([BOUNDARY] if hot_spot.boundary and not source.on_board else []),
        APPLIED_BY,
    ]
    return "\n\n".join(sections) + "\n"


def _cell(value: str) -> str:
    """Return `value` as one Markdown table cell: a `|` in it escaped, so it ends no column."""
    return value.replace("|", "\\|")


def open_hot_spot(hot_spots: Sequence[HotSpot], name: str) -> HotSpot:
    """Return the open Hot spot `name`, or refuse one that is absent, a branch or deferred."""
    found = next((hot_spot for hot_spot in hot_spots if hot_spot.name == name), None)
    if found is None:
        msg = f"no open Hot spot is named `{name}`"
        raise RefusedError(msg)
    if found.kind is HotSpotKind.BRANCH:
        msg = f"`{name}`: a `branch` Hot spot is explored at step 6 and never ticketed"
        raise RefusedError(msg)
    if found.ticket is not None:
        msg = f"`{name}` already has Hot spot ticket #{found.ticket}"
        raise RefusedError(msg)
    return found


def storm_branch(home: Path, context_file: str) -> str:
    """Return the storm branch checked out at `home`, or refuse one the ticket could not read."""
    branch = git.branch(home)
    if branch in NO_STORM_BRANCH:
        msg = f"the checkout is on `{branch}`, not on the storm branch"
        raise RefusedError(msg)
    if context_file in git.dirty_paths(home):
        msg = f"`{context_file}` has changes not committed: commit the batch that raised it first"
        raise RefusedError(msg)
    return branch


def defer(deferral: Deferral, github: GitHub) -> int:
    """Push the storm branch and open the Hot spot's ticket under its parent ticket; return it."""
    board = deferral.board
    path = context_path(deferral.home) if board is None else repository_path(deferral.home, board)
    source = Source(storm_branch(deferral.home, path), path, on_board=board is not None)
    hot_spot = open_hot_spot(_hot_spots(deferral), deferral.name)
    github.push(source.branch)
    number = github.open_issue(
        f"Hot spot: {hot_spot.question}", ticket_body(hot_spot, source), HOT_SPOT
    )
    try:
        github.add_sub_issue(deferral.feature, number)
    except GitHubError as unlinked:
        raise UnlinkedError(number, unlinked) from unlinked
    return number


def _hot_spots(deferral: Deferral) -> tuple[HotSpot, ...]:
    if deferral.board is not None:
        return load_board(deferral.board).hot_spots
    return parse_context_model(read_documents(deferral.home), Mode.DRAFT).hot_spots


def context_path(home: Path) -> str:
    """Return the home's `context.yml` as a path from its repository's root, as git names it."""
    return repository_path(home, home / DIRECTORY / CONTEXT_FILE)


def repository_path(home: Path, path: Path) -> str:
    """Return `path` from the root of the repository `home` is in, as git names it."""
    root = git.toplevel(home) or home
    return path.resolve().relative_to(root.resolve()).as_posix()


def main(argv: Sequence[str] | None = None, github: GitHub | None = None) -> int:
    """Defer the Hot spot `argv` names to a ticket; return 0 once it is open, 2 when refused."""
    parser = argparse.ArgumentParser(prog="hot_spot_ticket", description=__doc__)
    parser.add_argument("home", type=Path, help="the context's home, holding context-model/")
    parser.add_argument("feature", type=int, help="the Feature ticket the storm runs on")
    parser.add_argument("name", help="the open Hot spot's name")
    parser.add_argument("--board", type=Path, help="a Big Picture storm's board file, if any")
    arguments = parser.parse_args(argv)
    deferral = Deferral(arguments.home, arguments.feature, arguments.name, arguments.board)
    try:
        number = defer(deferral, github or GhCli(arguments.home))
    except UnlinkedError as unlinked:
        print(f"hot spot ticket: {unlinked}", file=sys.stderr)  # noqa: T201 - what failed
        _set_ticket(unlinked.number, deferral)
        return UNLINKED
    except (RefusedError, ModelFileError, ModelInvalidError, GitHubError, git.GitError) as refused:
        print(f"hot spot ticket: {refused}", file=sys.stderr)  # noqa: T201 - why nothing opened
        return REFUSED
    _set_ticket(number, deferral)
    return DEFERRED


def _set_ticket(number: int, deferral: Deferral) -> None:
    print(  # noqa: T201 - the ticket opened, and what the storm session does with it
        f"Hot spot ticket #{number} opened for #{deferral.feature}. Set `ticket: {number}` "
        f"on `{deferral.name}` and commit that alone."
    )


if __name__ == "__main__":
    sys.exit(main())
