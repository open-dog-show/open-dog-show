"""The Slice-ticket job at its command line (ADR-0038, ADR-0043): run on a Translation PR's merge.

Run `python -m payload.programs.slice_tickets.program <context-home> <translation-branch>`
on the merge commit of a Translation pull request into main, as the
`harness-slices` workflow does. It reads the context's Context model, Code
model and Region manifest as the merge holds them, and each Fill file, to tell
a region filled from one still at its scaffold. From the tracker it reads each
open Feature ticket labelled `signed` whose Where names the context, with the
Slices its Spec added or changed and the Slice tickets it already has; the
Walking skeleton each open Effort ticket names, with its Feature tickets;
and every open Slice ticket, of any context. It then opens one Slice ticket
per Slice to ticket (`plan.py`), titled by the Slice's name and labelled
`slice`, as a sub-issue of its Feature ticket; labels `walking-skeleton` each
one the Walking skeleton's Journey test needs; and, once every ticket is
open, marks each blocked by the tickets that fill the regions serving it.
A second run on the same merge opens no ticket twice, though it adds no
edge a failed run left out.

The merge is the human's approval of the Translation, so the job then writes
its Touchpoints to the Scoreboard: the Translation approved, and a Hole
approved per Translation ledger entry the merge added or changed that no
model confirmed, each on every signed Feature ticket it serves, stamped with
the pull request's merge and waiting since it opened.

It exits 0 once every ticket is opened, none when there is none to open, and
1 when it refuses a branch that is not the context's Translation branch or a
read or write fails, each reason printed.
"""

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git, scoreboard, touchpoints
from payload.programs.code_model import load_code_model
from payload.programs.context_model import load_context_model
from payload.programs.feature_cut.program import EFFORT
from payload.programs.feature_cut.tickets import feature_context, named_journeys, walking_skeleton
from payload.programs.files import ModelFileError, read_bytes
from payload.programs.fit_check.map_body import section_or_empty
from payload.programs.generator.core import scaffold_hash
from payload.programs.github import GhCli, GitHubError, Label
from payload.programs.journeys import DIRECTORY as JOURNEYS
from payload.programs.journeys import parse_journeys, read_journey_documents
from payload.programs.ledger.rendering import Links
from payload.programs.pull_request_kind import translation_branch
from payload.programs.region_manifest import ManifestError, load_region_manifest
from payload.programs.repo_contexts import document_at
from payload.programs.schemas import Mode, ModelInvalidError
from payload.programs.scoreboard import ScoreboardError
from payload.programs.slice_tickets.plan import OpenTicket, SignedSpec, Translated, plan
from payload.programs.slice_tickets.ticket import body, named_slice, slices_named
from payload.programs.spec_projection.feature import signed_spec, storm_input
from payload.programs.spec_projection.program import SIGNED_LABEL
from payload.programs.spec_projection.spec import spec_slices
from payload.programs.touchpoints import ApprovedHole, translation_approved
from payload.programs.translation.ledger import LEDGER_PATH, Ledger, load_ledger, parse_ledger

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from payload.programs.github import GitHub, Issue
    from payload.programs.journeys import Journey
    from payload.programs.slice_tickets.plan import Plan, PlannedTicket
    from payload.programs.translation.ledger import LedgerEntry

OPENED, REFUSED = 0, 1
SLICE = Label(
    "slice", "FBCA04", "A Slice ticket: one Slice to fill, opened on its Translation's merge"
)
WALKING_SKELETON = Label(
    "walking-skeleton", "B60205", "A ticket the effort's Walking skeleton's Journey test needs"
)


class RefusedError(Exception):
    """The job opens no ticket; the message says why."""


def merged(home: Path, branch: str, github: GitHub) -> tuple[str, ...]:
    """Open the Slice tickets of the merged Translation of the home's context; return each line.

    Raises:
        RefusedError: `branch` is not the context's Translation branch.
    """
    translated = translated_at(home)
    context = translated.model.name
    if branch != translation_branch(context):
        msg = f"`{branch}` is not {context}'s Translation branch, `{translation_branch(context)}`"
        raise RefusedError(msg)
    features = _signed_features(github, context)
    skeletons = _skeletons(home, github) if features else {}
    specs = [
        _spec(issue, _ticketed(github, issue.number, context), skeletons.get(issue.number))
        for issue in features
    ]
    made = plan(translated, specs, open_slice_tickets(github))
    links = _links(home, features[0].url if features else "")
    lines = (*_opened(made, github, links), *_untranslated(made))
    pulls = github.merged_pull_requests(branch)
    if pulls:
        tickets = [feature.number for feature in features]
        seen = translation_approved(pulls[-1], tickets, approved_holes(home, context))
        scoreboard.write(github, touchpoints.records(seen), scoreboard.ci_stamp())
    return lines


def approved_holes(home: Path, context: str) -> tuple[ApprovedHole, ...]:
    """Return each Hole the merge added or changed that no model confirmed, the human's check.

    Raises:
        ModelFileError: the ledger before the merge is not YAML.
        ModelInvalidError: a ledger misfits its schema.
    """
    checked = load_ledger(home, context).unconfirmed_since(_ledger_before(home, context))
    return tuple(
        ApprovedHole(f"{entry.hole.element} {entry.hole.kind.value}", _named(entry))
        for entry in checked
    )


def _ledger_before(home: Path, context: str) -> Ledger:
    """Return the ledger as main held it before the merge; an empty one where it held none."""
    if not git.resolves(home, "HEAD^1") or git.show_optional(home, "HEAD^1", LEDGER_PATH) is None:
        return Ledger(context)
    return parse_ledger(document_at(home, "HEAD^1", LEDGER_PATH))


def _named(entry: LedgerEntry) -> str:
    return f"{entry.hole.kind.value} on {entry.hole.element}"


def translated_at(home: Path) -> Translated:
    """Return the home's models and manifest, and every region whose Fill file is filled.

    Raises:
        ModelFileError: a model file is not YAML.
        ModelInvalidError: a model file misfits its schema.
        ManifestError: the Region manifest misfits its schema.
    """
    manifest = load_region_manifest(home)
    filled = frozenset(
        region.name
        for region in manifest.regions
        if (content := read_bytes(home / region.fill)) is not None
        and scaffold_hash(content) != region.scaffold_hash
    )
    return Translated(load_context_model(home), load_code_model(home), manifest, filled)


def open_slice_tickets(github: GitHub) -> tuple[OpenTicket, ...]:
    """Return every open Slice ticket whose body names its Slice, oldest first."""
    return tuple(
        OpenTicket(issue.number, named)
        for issue in github.open_issues(SLICE.name)
        if (named := named_slice(issue.body)) is not None
    )


def _signed_features(github: GitHub, context: str) -> tuple[Issue, ...]:
    """Return each open signed Feature ticket whose Where names the context."""
    return tuple(
        issue
        for issue in github.open_issues(SIGNED_LABEL.name)
        if feature_context(storm_input(issue.body)) == context
    )


def _spec(issue: Issue, ticketed: frozenset[str], skeleton: Journey | None) -> SignedSpec:
    """Return the signed Spec a Feature ticket holds, with its Slice tickets and its skeleton."""
    where = section_or_empty(storm_input(issue.body), "## Where")
    return SignedSpec(
        issue.number,
        issue.title,
        spec_slices(signed_spec(issue.body) or ""),
        named_journeys(where),
        ticketed,
        skeleton,
    )


def _ticketed(github: GitHub, feature: int, context: str) -> frozenset[str]:
    """Return each Slice of the context the Feature ticket already has a Slice ticket for."""
    return slices_named((sub.body for sub in github.sub_issues(feature)), context)


def _skeletons(home: Path, github: GitHub) -> dict[int, Journey]:
    """Return the Walking skeleton's journey by each Feature ticket of an effort that names one.

    A journey the Effort ticket names that `journeys/` lacks labels nothing.
    """
    journeys = {journey.name: journey for journey in _journeys(home)}
    found: dict[int, Journey] = {}
    for effort in github.open_issues(EFFORT.name):
        journey = journeys.get(walking_skeleton(effort.body) or "")
        if journey is not None:
            found.update((feature.number, journey) for feature in github.sub_issues(effort.number))
    return found


def _journeys(home: Path) -> tuple[Journey, ...]:
    directory = home / JOURNEYS
    if not directory.is_dir():
        return ()
    return parse_journeys(read_journey_documents(directory), Mode.DRAFT)


def _links(home: Path, issue_url: str) -> Links:
    """Return links into the home on main, on the forge the Feature ticket is on."""
    folder = git.folder_in_work_tree(home)
    if folder is None:
        return Links()
    repository, _issues, _number = issue_url.rpartition("/issues/")
    return Links.in_repository(repository, git.MAIN, folder)


def _opened(made: Plan, github: GitHub, links: Links) -> list[str]:
    """Open each planned ticket under its Feature ticket, then mark what blocks each."""
    numbers: dict[str, int] = {}
    for planned in made.tickets:
        number = github.open_issue(planned.ticket.slice_, body(planned.ticket, links), SLICE)
        github.add_sub_issue(planned.spec, number)
        if planned.walking_skeleton:
            github.add_label(number, WALKING_SKELETON)
        numbers[planned.ticket.slice_] = number
    lines = []
    for planned in made.tickets:
        number = numbers[planned.ticket.slice_]
        blockers = _blockers(planned, numbers)
        for blocker in blockers:
            github.add_blocked_by(number, blocker)
        lines.append(_line(planned, number, blockers))
    return lines


def _blockers(planned: PlannedTicket, numbers: Mapping[str, int]) -> tuple[int, ...]:
    return (*planned.blocked_by_open, *(numbers[slice_] for slice_ in planned.blocked_by_new))


def _line(planned: PlannedTicket, number: int, blockers: Sequence[int]) -> str:
    said = f"opened #{number} {planned.ticket.slice_} under #{planned.spec}"
    if blockers:
        said += f", blocked by {', '.join(f'#{blocker}' for blocker in blockers)}"
    if planned.walking_skeleton:
        said += f", labelled {WALKING_SKELETON.name}"
    return said


def _untranslated(made: Plan) -> list[str]:
    return [
        f"#{spec} lists {slice_}, which the Code model lacks: no ticket opened"
        for spec, slice_ in made.untranslated
    ]


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="slice_tickets", description=__doc__.split("\n")[0])
    parser.add_argument("home", type=Path, help="the context's home, holding its models")
    parser.add_argument("branch", help="the merged Translation pull request's branch")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, github: GitHub | None = None) -> int:
    """Open the Slice tickets `argv` asks for; return 0 once opened, 1 when refused or failed."""
    arguments = _arguments(argv)
    port = github or GhCli(arguments.home)
    try:
        lines = merged(arguments.home, arguments.branch, port)
    except RefusedError as refused:
        print(f"slice tickets: refused: {refused}", file=sys.stderr)  # noqa: T201 - why it refused
        return REFUSED
    except (
        ModelFileError,
        ModelInvalidError,
        ManifestError,
        GitHubError,
        git.GitError,
        ScoreboardError,
    ) as failed:
        print(f"slice tickets: {failed}", file=sys.stderr)  # noqa: T201 - what failed
        return REFUSED
    for line in lines or ["no Slice to ticket"]:
        print(f"slice tickets: {line}")  # noqa: T201 - what was opened
    return OPENED


if __name__ == "__main__":
    sys.exit(main())
