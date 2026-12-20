"""The frontier at its command line (ADR-0043, ADR-0053): the tickets a session may take next.

Run `python -m payload.programs.frontier.program <root> storming|building` at
the repository's root. It reads the tracker: every open Effort ticket's
sub-issues, oldest Effort ticket first, for the effort order, and every open
Feature ticket for storming or every open Slice ticket for building, each with
its labels, its assignees and whether an open ticket blocks it. For building
it also reads each Slice's place on its storm's baseline path from the root's
history (`baseline.py`), finding each context's home by its name. It prints
the offers in pick order (`order.py`), each with why it stands there and,
for a Slice ticket, its context's home from the root; then the command that
takes the first offer: the launcher opening a Design storm on a Feature
ticket, or the implement action on a Slice ticket at its context's home;
then each ticket held back, with why. It exits 0 once printed, an empty
frontier included, and 2 when a read fails, the reason printed.
"""

import argparse
import sys
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.commands import program_command
from payload.programs.feature_cut.program import EFFORT, FEATURE
from payload.programs.files import ModelFileError
from payload.programs.frontier.baseline import SLICE_FILES, baseline, places
from payload.programs.frontier.order import building, storming
from payload.programs.github import GhCli, GitHubError
from payload.programs.repo_contexts import context_homes
from payload.programs.slice_tickets.program import SLICE
from payload.programs.slice_tickets.ticket import named_slice
from payload.programs.storm_steps import TRAILER

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from payload.programs.frontier.order import Frontier
    from payload.programs.github import GitHub, TrackedIssue

PRINTED, FAILED = 0, 2
ROOT_HOME = "."


class Activity(StrEnum):
    """What the session is to do: storm a Feature ticket, or build a Slice ticket."""

    STORMING = "storming"
    BUILDING = "building"


@dataclass(frozen=True)
class Listing:
    """A frontier as read, each Slice ticket's context's home from the root, and the take command.

    `take` runs the first offer, and is None when there is none or its home is unknown.
    """

    frontier: Frontier
    homes: Mapping[int, str]
    take: str | None = None


def effort_order(github: GitHub) -> tuple[int, ...]:
    """Return every open Effort ticket's sub-issues in its order, oldest Effort ticket first."""
    efforts = github.open_issues(EFFORT.name)
    subs = (sub.number for effort in efforts for sub in github.sub_issues(effort.number))
    return tuple(dict.fromkeys(subs))


def read_frontier(root: Path, activity: Activity, github: GitHub) -> Listing:
    """Return the frontier the tracker and the root's history hold for the activity.

    Raises:
        GitHubError: the tracker could not be read.
        GitError: `root` is in no repository.
        ModelFileError: a Context model there does not load.
    """
    order = effort_order(github)
    if activity is Activity.STORMING:
        found = storming(github.tracked_issues(FEATURE.name), order)
        return Listing(found, {}, _storm(root, found))
    tickets = github.tracked_issues(SLICE.name)
    homes = context_homes(root)
    placed = places(git.additions(root, TRAILER, SLICE_FILES))
    found = building(tickets, order, baseline(tickets, homes, placed))
    offered = _slice_homes(tickets, homes)
    return Listing(found, offered, _implement(root, found, offered))


def _storm(root: Path, found: Frontier) -> str | None:
    """Return the command that opens a Design storm on the first offer, on its assignment."""
    if not found.offers:
        return None
    return program_command(
        "launcher", f'"{root.resolve()}"', "design-storm", str(found.offers[0].number)
    )


def _implement(root: Path, found: Frontier, homes: Mapping[int, str]) -> str | None:
    """Return the command that runs the implement action on the first offer, at its home."""
    first = found.offers[0].number if found.offers else None
    if first is None or first not in homes:
        return None
    home = (root / homes[first]).resolve()
    return program_command("implement.program", f'"{home}"', str(first))


def _slice_homes(tickets: Sequence[TrackedIssue], homes: Mapping[str, str]) -> dict[int, str]:
    """Return the home of each Slice ticket's context, by the ticket's number, where it is known."""
    found: dict[int, str] = {}
    for ticket in tickets:
        named = named_slice(ticket.body)
        if named is not None and named.context in homes:
            found[ticket.number] = homes[named.context] or ROOT_HOME
    return found


def lines(listing: Listing) -> list[str]:
    """Return the frontier as printed: each offer numbered in pick order, then each held back."""
    said = []
    for at, offer in enumerate(listing.frontier.offers, start=1):
        home = listing.homes.get(offer.number)
        where = f"; home: {home}" if home else ""
        said.append(f"{at}. #{offer.number} {offer.title}: {offer.reason}{where}")
    if not said:
        said.append("nothing on the frontier")
    if listing.take:
        said.append(f"take #{listing.frontier.offers[0].number}: {listing.take}")
    if listing.frontier.held:
        said.append("held back:")
        said += [f"- #{held.number} {held.title}: {held.why}" for held in listing.frontier.held]
    return said


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="frontier", description=__doc__.split("\n")[0])
    parser.add_argument("root", type=Path, help="the repository's root")
    parser.add_argument("activity", type=Activity, choices=list(Activity), help="what to take")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, github: GitHub | None = None) -> int:
    """Print the frontier `argv` asks for; return 0 once printed, 2 when a read failed."""
    arguments = _arguments(argv)
    port = github or GhCli(arguments.root)
    try:
        listing = read_frontier(arguments.root, arguments.activity, port)
    except (GitHubError, git.GitError, ModelFileError) as failed:
        print(f"frontier: {failed}", file=sys.stderr)  # noqa: T201 - what failed
        return FAILED
    print(f"frontier, {arguments.activity}:")  # noqa: T201 - the frontier
    for line in lines(listing):
        print(line)  # noqa: T201 - the frontier
    return PRINTED


if __name__ == "__main__":
    sys.exit(main())
