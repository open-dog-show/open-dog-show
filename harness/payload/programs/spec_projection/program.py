"""The Spec projection at its command line (ADR-0038, ADR-0041): at a storm's close and merge.

Run `python -m payload.programs.spec_projection.program close <context-home>`
on the storm branch, `storm/<n>-<feature>`, once the close commit is made. It
reads the model as the branch's tip commits it, against its merge base with
main, and the trailers of the branch's own commits; refuses while a Hot spot is
open or a journey the Feature ticket `<n>` names is missing from `journeys/`;
and otherwise pushes the branch, writes the Spec as the body of its storm pull
request, opening it as `Storm: <feature>` when there is none, and writes it
into the Feature ticket below the six sections, its links on the branch.

A storm reopened on a Slice the Translation returned runs on its Feature's
storm branch again, so the Spec spans every storm of the Feature: each pull
request GitHub has merged from the branch before this one is an earlier
storm, read over the commits its merge brought onto main. The Feature
ticket's Spec, which spec-done and the Slice-ticket job read, so keeps each
Slice an earlier storm signed that the model still holds. A merge the
checkout does not hold, as on a main not fetched, is refused rather than
left out. A reopened storm's close writes its pull request alone: the
Feature ticket, labelled `signed`, keeps its signed Spec, which spec-done
and the Slice-ticket job go on reading, until the merge signs it again.

Run `python -m payload.programs.spec_projection.program signed <context-home> <storm-branch>`
on the merge commit of a storm pull request, as the `harness-spec` workflow
does. It renders the Spec again from the merge, against the commit main stood
at before it, with every link on main, writes it into the Feature ticket and
labels the ticket `signed`. A storm pull request is merged with a merge commit,
since a squash would drop the trailers the Spec lists; a commit with one
parent is refused. Each Hot spot ticket the merged storm resolved and the
tracker holds closed is a Hot spot decided, written to the Scoreboard as a
Touchpoint on the Feature ticket, waiting since the Hot spot ticket opened.

It exits 0 once the Spec is written, and 1 when it refuses or fails, each
reason printed. A refusal writes nothing.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git, scoreboard, touchpoints
from payload.programs.context_model import (
    CONTEXT_FILE,
    DIRECTORY,
    ContextModelDocuments,
    parse_context_model,
)
from payload.programs.files import ModelFileError
from payload.programs.github import GhCli, GitHubError, Label, NewPullRequest
from payload.programs.journeys import DIRECTORY as JOURNEYS
from payload.programs.journeys import parse_journeys
from payload.programs.ledger.rendering import Links
from payload.programs.repo_contexts import document_at, read_advisory_at
from payload.programs.schemas import Mode, ModelInvalidError
from payload.programs.scoreboard import ScoreboardError
from payload.programs.spec_projection.feature import feature, storm_ticket, with_spec
from payload.programs.spec_projection.spec import (
    Projection,
    Rendering,
    Repo,
    Storm,
    parse_resolved,
    refusals,
    render_spec,
)
from payload.programs.touchpoints import hot_spot_decided

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from payload.programs.context_model import ContextModel
    from payload.programs.github import GitHub, Issue

RENDERED, REFUSED = 0, 1
CLOSE, SIGNED = "close", "signed"
SIGNED_LABEL = Label("signed", "0e8a16", "A Spec signed by merging its storm pull request")
CONFIRMED_TRAILER, RESOLVED_TRAILER = "Confirmed", "Hot-spot-resolved"


class RefusedError(Exception):
    """The Spec is not rendered; each reason is one finding."""

    def __init__(self, found: Sequence[str]) -> None:
        """Hold every reason the Spec is not rendered."""
        super().__init__("; ".join(found))
        self.found = tuple(found)


@dataclass(frozen=True)
class Request:
    """One rendering: the home, the storm branch, the diff's base and tip, where links point.

    `ref` is the revision the Spec's links name, the storm branch or main;
    `signed` is set for the rendering on the merge.
    """

    home: Path
    branch: str
    base: str
    tip: str
    ref: str
    signed: bool = False


@dataclass(frozen=True)
class Rendered:
    """A Spec rendered, and the Feature ticket it is the Spec of."""

    issue: Issue
    spec: str


def close(home: Path, github: GitHub) -> int:
    """Write the storm branch's Spec into its pull request and Feature ticket; return the PR.

    A Feature ticket already labelled `signed` keeps its signed Spec until the merge.

    Raises:
        RefusedError: the model files are not committed, or the Spec is refused.
    """
    branch = git.branch(home)
    _committed(home)
    base = git.merge_base(home, git.fetched(home, git.MAIN), "HEAD")
    rendered = render(Request(home, branch, base, "HEAD", branch), github)
    github.push(branch)
    pull = github.open_pull_request(branch)
    if pull is None:
        title = f"Storm: {rendered.issue.title}"
        number = github.create_pull_request(NewPullRequest(branch, git.MAIN, title, rendered.spec))
    else:
        number = pull.number
        github.edit_pull_request(number, rendered.spec)
    if SIGNED_LABEL.name not in github.labels(rendered.issue.number):
        github.edit_issue(rendered.issue.number, with_spec(rendered.issue.body, rendered.spec))
    return number


def signed(home: Path, branch: str, github: GitHub) -> int:
    """Write the merged storm's Spec into its Feature ticket, labelled signed; return the ticket.

    Raises:
        RefusedError: HEAD is no merge commit, or the Spec is refused.
    """
    if not git.resolves(home, "HEAD^2"):
        msg = "HEAD is no merge commit: merge a storm pull request with one, keeping its trailers"
        raise RefusedError([msg])
    base = git.first_parent(home, "HEAD")
    rendered = render(Request(home, branch, base, "HEAD", git.MAIN, signed=True), github)
    number = rendered.issue.number
    github.edit_issue(number, with_spec(rendered.issue.body, rendered.spec))
    github.add_label(number, SIGNED_LABEL)
    decided = [
        hot_spot_decided(number, issue)
        for ticket in resolved_tickets(home, base)
        if (issue := github.read_issue(ticket)).closed
    ]
    scoreboard.write(github, touchpoints.records(decided), scoreboard.ci_stamp())
    return number


def resolved_tickets(home: Path, base: str) -> tuple[int, ...]:
    """Return each Hot spot ticket the storm's own commits since `base` resolved, sorted."""
    values = git.trailer_values(home, RESOLVED_TRAILER, f"{base}..HEAD")
    return tuple(
        sorted(
            {
                resolved.ticket
                for value in values
                if (resolved := parse_resolved(value)) is not None and resolved.ticket is not None
            }
        )
    )


def render(request: Request, github: GitHub) -> Rendered:
    """Return the Spec of the request's storm, read from its Feature ticket and the commits.

    Raises:
        RefusedError: the branch is no storm branch, the tip holds no Context
            model, a Hot spot is open or a journey Where names is missing.
    """
    number = storm_ticket(request.branch)
    if number is None:
        msg = f"`{request.branch}` is no storm branch, `storm/<n>-<feature>`"
        raise RefusedError([msg])
    issue = github.read_issue(number)
    wanted = feature(issue)
    storm = _storm(request.home, request.base, request.tip)
    if storm is None:
        msg = f"{request.tip} holds no {DIRECTORY}/{CONTEXT_FILE} at {request.home}"
        raise RefusedError([msg])
    accepted = journeys_at(request.home, request.tip)
    found = refusals(storm.tip, wanted, accepted)
    if found:
        raise RefusedError(found)
    projection = Projection(
        wanted,
        storm,
        Repo(accepted, read_advisory_at(request.home, request.tip)),
        Rendering(_links(issue.url, request), request.ref, request.signed),
        _earlier(request, github),
    )
    return Rendered(issue, render_spec(projection))


def model_at(home: Path, revision: str) -> ContextModel | None:
    """Return the home's Context model as `revision` holds it, in draft mode; None when absent.

    Raises:
        ModelFileError: a model file is not YAML.
        ModelInvalidError: a model file misfits even the draft shape.
    """
    context = f"{DIRECTORY}/{CONTEXT_FILE}"
    if not git.tracked_at(home, revision, context):
        return None
    paths = git.tracked_at(home, revision, f"{DIRECTORY}/slices/*.yml")
    slices = {
        path.removeprefix(f"{DIRECTORY}/"): document_at(home, revision, path) for path in paths
    }
    documents = ContextModelDocuments(document_at(home, revision, context), slices)
    return parse_context_model(documents, Mode.DRAFT)


def journeys_at(home: Path, revision: str) -> Mapping[str, str]:
    """Return each journey `revision` holds in the home's `journeys/`, by name, with its file.

    Raises:
        ModelFileError: a journey file is not YAML.
        ModelInvalidError: a journey file misfits even the draft shape.
    """
    paths = git.tracked_at(home, revision, f"{JOURNEYS}/**/*.yml")
    documents = {
        path.removeprefix(f"{JOURNEYS}/"): document_at(home, revision, path) for path in paths
    }
    journeys = parse_journeys(documents, Mode.DRAFT)
    return {
        journey.name: source for source, journey in zip(sorted(documents), journeys, strict=True)
    }


def _storm(home: Path, base: str, tip: str) -> Storm | None:
    """Return the storm from `base` to `tip`, its diff and its own commits' trailers oldest first.

    None where `tip` holds no Context model at the home.
    """
    model = model_at(home, tip)
    if model is None:
        return None
    commits = f"{base}..{tip}"
    return Storm(
        model,
        model_at(home, base),
        tuple(reversed(git.trailer_values(home, CONFIRMED_TRAILER, commits))),
        tuple(reversed(git.trailer_values(home, RESOLVED_TRAILER, commits))),
    )


def _earlier(request: Request, github: GitHub) -> tuple[Storm, ...]:
    """Return the Feature's storms merged before this one, oldest first.

    A reopened storm reuses its Feature's storm branch (ADR-0027), so each pull
    request merged from the branch into a commit the request's base holds is an
    earlier storm: the commits its merge brought onto main. A merge whose
    commit holds no model of the home is none of this context's storms.

    Raises:
        RefusedError: a merge GitHub names is no commit the checkout holds.
    """
    merges = github.merge_commits(request.branch)
    missing = [m for m in merges if not git.resolves(request.home, m)]
    if missing:
        msg = f"the checkout lacks the merge of an earlier storm, {', '.join(missing)}: fetch main"
        raise RefusedError([msg])
    earlier = (m for m in merges if git.is_ancestor(request.home, m, request.base))
    storms = (_storm(request.home, f"{m}^1", m) for m in earlier)
    return tuple(storm for storm in storms if storm is not None)


def _links(issue_url: str, request: Request) -> Links:
    """Return links into the home at the request's ref, on the forge the Feature ticket is on.

    A home git places outside its own work tree links nowhere rather than to a wrong folder.
    """
    folder = git.folder_in_work_tree(request.home)
    if folder is None:
        return Links()
    repository, _issues, _number = issue_url.rpartition("/issues/")
    return Links.in_repository(repository, request.ref, folder)


def _committed(home: Path) -> None:
    """Refuse a close whose model or journey files have changes not committed."""
    folder = git.folder_in_work_tree(home) or ""
    owned = tuple(f"{folder}/{name}/" if folder else f"{name}/" for name in (DIRECTORY, JOURNEYS))
    dirty = [path for path in git.dirty_paths(home) if path.startswith(owned)]
    if dirty:
        msg = f"commit the close first: {', '.join(dirty)} have changes not committed"
        raise RefusedError([msg])


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="spec_projection", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    closing = commands.add_parser(CLOSE, help="render the Spec at the storm's close")
    closing.add_argument("home", type=Path, help="the context's home, holding context-model/")
    signing = commands.add_parser(SIGNED, help="render the Spec again on the storm's merge")
    signing.add_argument("home", type=Path, help="the context's home, holding context-model/")
    signing.add_argument("branch", help="the merged storm pull request's branch")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, github: GitHub | None = None) -> int:
    """Render the Spec `argv` asks for; return 0 once it is written, 1 when refused or failed."""
    arguments = _arguments(argv)
    port = github or GhCli(arguments.home)
    try:
        if arguments.command == CLOSE:
            number = close(arguments.home, port)
            said = f"wrote the Spec into pull request #{number} and its Feature ticket"
        else:
            number = signed(arguments.home, arguments.branch, port)
            said = f"wrote the signed Spec into #{number} and labelled it `signed`"
    except RefusedError as refused:
        for reason in refused.found:
            print(f"spec projection: refused: {reason}", file=sys.stderr)  # noqa: T201 - why it refused
        return REFUSED
    except (
        ModelFileError,
        ModelInvalidError,
        GitHubError,
        git.GitError,
        ScoreboardError,
    ) as failed:
        print(f"spec projection: {failed}", file=sys.stderr)  # noqa: T201 - what failed
        return REFUSED
    print(f"spec projection: {said}")  # noqa: T201 - what was written
    return RENDERED


if __name__ == "__main__":
    sys.exit(main())
