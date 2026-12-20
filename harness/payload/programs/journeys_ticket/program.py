"""The Journeys ticket program (ADR-0038, ADR-0043): the Journeys skill's decisions, in the tracker.

Run as `python -m payload.programs.journeys_ticket.program name <home> <ticket>`
once the accepted journeys are committed to `journeys/` at `<home>`. It reads
every journey there, refusing one not committed or one that misfits the
journey schema's draft shape, the shape every reader of `journeys/` takes.
`<ticket>` is the Journeys ticket, whose Effort ticket's Feature tickets it
names the journeys on, or a standalone Feature ticket, named alone. On each
Feature ticket an accepted journey crosses, by its title among the journey's
`features`, it writes Where's Journeys line, naming every such journey; a
Feature ticket no journey crosses keeps its line, and a feature a journey
crosses that no Feature ticket here is named, for the human to check.

Run as `python -m payload.programs.journeys_ticket.program skeleton <home>
<ticket> <journey>` for the Journeys ticket's final decision, the Walking
skeleton: it writes `Walking skeleton: <journey>` on the Effort ticket and
labels `walking-skeleton` each of its Feature tickets the journey crosses.
Since whichever step comes second labels, it also labels each Slice ticket
already open that the journey's Journey test needs, by the set the
Slice-ticket job derives (`slice_tickets/plan.py`), from each crossed
context's models at its home in the repository `<home>` is in. A standalone
Feature ticket has no Walking skeleton, so it is refused.

Every refusal comes before the first write. It exits 0 once written, and 2
when it refuses its inputs or a read or a write fails, each reason printed.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.feature_cut.program import EFFORT, FEATURE
from payload.programs.feature_cut.program import JOURNEYS as JOURNEYS_LABEL
from payload.programs.feature_cut.tickets import feature_context
from payload.programs.files import ModelFileError, lf
from payload.programs.github import GhCli, GitHubError
from payload.programs.journeys import DIRECTORY, parse_journeys, read_journey_documents
from payload.programs.journeys_ticket.bodies import (
    BodyError,
    crossing,
    with_journeys,
    with_walking_skeleton,
)
from payload.programs.region_manifest import ManifestError
from payload.programs.repo_contexts import context_homes
from payload.programs.schemas import Mode, ModelInvalidError
from payload.programs.slice_tickets.plan import SignedSpec, needed, reach_of_open
from payload.programs.slice_tickets.program import (
    WALKING_SKELETON,
    open_slice_tickets,
    translated_at,
)
from payload.programs.spec_projection.feature import signed_spec, storm_input
from payload.programs.spec_projection.spec import spec_slices

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.github import GitHub, Issue
    from payload.programs.journeys import Journey
    from payload.programs.slice_tickets.plan import OpenTicket

DONE, REFUSED = 0, 2
NAME, SKELETON = "name", "skeleton"


class RefusedError(Exception):
    """The program writes nothing; the message says why."""


@dataclass(frozen=True)
class Run:
    """One run: the folder holding `journeys/`, the ticket it works, and the tracker."""

    home: Path
    ticket: int
    github: GitHub


@dataclass(frozen=True)
class Scope:
    """The Feature tickets a run writes on, and their Effort ticket, None for a standalone one."""

    effort: Issue | None
    features: tuple[Issue, ...]


def accepted(home: Path) -> tuple[Journey, ...]:
    """Return every journey committed to the home's `journeys/`, in file-path order.

    Raises:
        RefusedError: `journeys/` is missing, or holds a change not committed.
        ModelFileError: a journey file is not YAML.
        ModelInvalidError: a journey file misfits the journey schema's draft shape.
    """
    directory = home / DIRECTORY
    if not directory.is_dir():
        msg = f"{home} has no {DIRECTORY}/ folder: commit the accepted journeys first"
        raise RefusedError(msg)
    folder = git.folder_in_work_tree(directory) or DIRECTORY
    dirty = [path for path in git.dirty_paths(directory) if path.startswith(f"{folder}/")]
    if dirty:
        msg = f"commit the accepted journeys first: {', '.join(dirty)} not committed"
        raise RefusedError(msg)
    return parse_journeys(read_journey_documents(directory), Mode.DRAFT)


def scope_of(ticket: int, github: GitHub) -> Scope:
    """Return the Feature tickets `ticket` reaches: its Effort ticket's, or itself alone.

    Raises:
        RefusedError: the ticket is neither, or a Journeys ticket under no open Effort ticket.
    """
    labels = github.labels(ticket)
    if FEATURE.name in labels:
        return Scope(None, (github.read_issue(ticket),))
    if JOURNEYS_LABEL.name not in labels:
        msg = f"#{ticket} is no Journeys ticket and no Feature ticket"
        raise RefusedError(msg)
    effort = next(
        (
            issue
            for issue in github.open_issues(EFFORT.name)
            if ticket in {sub.number for sub in github.sub_issues(issue.number)}
        ),
        None,
    )
    if effort is None:
        msg = f"the Journeys ticket #{ticket} is under no open Effort ticket"
        raise RefusedError(msg)
    features = tuple(
        sub for sub in github.sub_issues(effort.number) if FEATURE.name in github.labels(sub.number)
    )
    return Scope(effort, features)


def name(run: Run) -> list[str]:
    """Name each accepted journey on the Feature tickets it crosses; return what was done.

    Raises:
        RefusedError: see `accepted` and `scope_of`.
        BodyError: a Feature ticket has no Where section, or a name holds a comma.
    """
    journeys = accepted(run.home)
    scope = scope_of(run.ticket, run.github)
    edits: list[tuple[int, str]] = []
    lines: list[str] = []
    for feature in scope.features:
        names = crossing(journeys, feature.title)
        if not names:
            lines.append(f"#{feature.number} {feature.title}: no accepted journey crosses it")
            continue
        written = with_journeys(feature.body, names)
        if written != lf(feature.body):
            edits.append((feature.number, written))
        lines.append(f"named {', '.join(names)} on #{feature.number} {feature.title}")
    lines.extend(_unmatched(journeys, scope.features))
    for number, body in edits:
        run.github.edit_issue(number, body)
    return lines


def _unmatched(journeys: Sequence[Journey], features: Sequence[Issue]) -> list[str]:
    """Return a line per feature a journey crossing these tickets names that none of them is."""
    titles = {feature.title for feature in features}
    return [
        f"{journey.name} crosses {named}, which no Feature ticket here is"
        for journey in journeys
        if titles & set(journey.features)
        for named in journey.features
        if named not in titles
    ]


def skeleton(run: Run, chosen: str) -> list[str]:
    """Write the Walking skeleton on the Effort ticket and label what it crosses; say what was done.

    Raises:
        RefusedError: see `accepted` and `scope_of`; or the ticket is a standalone
            Feature ticket, `chosen` is no committed journey, or it crosses no
            Feature ticket of the effort.
        ModelFileError: a crossed context's model file is not YAML.
        ModelInvalidError: a crossed context's model file misfits its schema.
        ManifestError: a crossed context's Region manifest misfits its schema.
    """
    journeys = {journey.name: journey for journey in accepted(run.home)}
    scope = scope_of(run.ticket, run.github)
    if scope.effort is None:
        msg = f"#{run.ticket}: a standalone Feature ticket has no Walking skeleton"
        raise RefusedError(msg)
    journey = journeys.get(chosen)
    if journey is None:
        msg = f"`{chosen}` is no journey in {DIRECTORY}/"
        raise RefusedError(msg)
    crossed = tuple(f for f in scope.features if f.title in journey.features)
    if not crossed:
        msg = f"`{chosen}` crosses no Feature ticket of {scope.effort.title}"
        raise RefusedError(msg)
    slices = _needed_open(run, journey, crossed)
    tickets = (*(f.number for f in crossed), *slices)
    return _labelled(run.github, _Chosen(scope.effort, journey.name, tickets))


@dataclass(frozen=True)
class _Chosen:
    """The Walking skeleton chosen: its Effort ticket, its journey, the tickets it labels."""

    effort: Issue
    journey: str
    tickets: tuple[int, ...]


def _labelled(github: GitHub, chosen: _Chosen) -> list[str]:
    """Write the skeleton's line on the Effort ticket and label each ticket; return the lines."""
    effort = chosen.effort
    written = with_walking_skeleton(effort.body, chosen.journey)
    if written != lf(effort.body):
        github.edit_issue(effort.number, written)
    lines = [f"Walking skeleton {chosen.journey} written on #{effort.number}"]
    for number in chosen.tickets:
        github.add_label(number, WALKING_SKELETON)
        lines.append(f"labelled #{number} {WALKING_SKELETON.name}")
    return lines


def _needed_open(run: Run, journey: Journey, crossed: Sequence[Issue]) -> tuple[int, ...]:
    """Return each open Slice ticket of a crossed context the journey's Journey test needs."""
    signed = [feature for feature in crossed if signed_spec(feature.body) is not None]
    by_context: dict[str, list[Issue]] = {}
    for feature in signed:
        context = feature_context(storm_input(feature.body))
        if context is not None:
            by_context.setdefault(context, []).append(feature)
    tickets = open_slice_tickets(run.github) if by_context else ()
    found: list[int] = []
    for context in sorted(by_context):
        theirs = [t for t in tickets if t.named.context == context]
        if theirs:
            found.extend(
                _needed_of(_Context(run.home, context, theirs), journey, by_context[context])
            )
    return tuple(found)


@dataclass(frozen=True)
class _Context:
    """A crossed context: the repository it is read from, its name, its open Slice tickets."""

    home: Path
    name: str
    tickets: Sequence[OpenTicket]


def _needed_of(context: _Context, journey: Journey, features: Sequence[Issue]) -> list[int]:
    """Return each of the context's open Slice tickets the journey's Journey test needs."""
    root = git.toplevel(context.home) or context.home
    homes = context_homes(root)
    if context.name not in homes:
        msg = f"{context.name} has no Context model in the repository {root}"
        raise RefusedError(msg)
    translated = translated_at(root / homes[context.name])
    specs = [
        SignedSpec(f.number, f.title, spec_slices(signed_spec(f.body) or "")) for f in features
    ]
    need = needed(journey, reach_of_open(translated, context.tickets), specs)
    return [t.number for t in context.tickets if t.named.slice_ in need]


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="journeys_ticket", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    naming = commands.add_parser(NAME, help="name the accepted journeys on their Feature tickets")
    naming.add_argument("home", type=Path, help="the folder holding journeys/")
    naming.add_argument("ticket", type=int, help="the Journeys ticket, or a Feature ticket")
    choosing = commands.add_parser(SKELETON, help="write and label the Walking skeleton")
    choosing.add_argument("home", type=Path, help="the folder holding journeys/")
    choosing.add_argument("ticket", type=int, help="the Journeys ticket")
    choosing.add_argument("journey", help="the chosen journey, as its file's `journey` names it")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, github: GitHub | None = None) -> int:
    """Write the decision `argv` names; return 0 once written, 2 when refused or failed."""
    arguments = _arguments(argv)
    port = github or GhCli(arguments.home)
    try:
        run = Run(arguments.home, arguments.ticket, port)
        lines = name(run) if arguments.command == NAME else skeleton(run, arguments.journey)
    except (
        RefusedError,
        BodyError,
        ModelFileError,
        ModelInvalidError,
        ManifestError,
        GitHubError,
        git.GitError,
    ) as refused:
        print(f"journeys: refused: {refused}", file=sys.stderr)  # noqa: T201 - why nothing was written
        return REFUSED
    for line in lines:
        print(f"journeys: {line}")  # noqa: T201 - what was written
    return DONE


if __name__ == "__main__":
    sys.exit(main())
