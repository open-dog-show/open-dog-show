"""The Feature cut program (ADR-0038, ADR-0053), invoked as `to-features`: proposed, then cut.

Run as `python -m payload.programs.feature_cut.program propose <target-root> <map> <proposal>`
once the map is closed. It reads the map issue's Effort brief and Decisions
so far through the tracker and `CONTEXT-MAP.md` at the target's root, and
refuses a line no Fit check cleared (HAR-CUT-R1). It cuts the features by
the two mechanical rules, raises the Holes they leave, and asks
`feature-cut.filler`'s Model assignment to fill them, headless with no
tools; with no Hole it asks nothing. It names each relationship on the
context map that gives no direction between two of its contexts, since
that one offers no supplier. It writes the proposal, the features
and each filled Hole, for the human to approve, and opens no ticket.

Run as `python -m payload.programs.feature_cut.program propose-thread <target-root>
<thread> <proposal> [--effort <n>]` at the end of a one-session
`/grill-with-docs` thread (ADR-0052, ADR-0044): the one-session route. It
reads the thread's file in place of a map, and its one capability in place
of a What list. A capability keyed to no context is refused. Where the
target has no context map, or the capability names a context not on it, a
Big Picture storm must place it first: the program opens a Big Picture
storm ticket, labelled `wayfinder:storm`, holding the thread, standalone, or
as a sub-issue of the Effort ticket `--effort` names, and proposes nothing;
a thread whose storm ticket is still open waits on it. Otherwise it raises the
supplier Hole on a line keyed to several contexts, and, for a ticket joining
the Effort ticket `--effort` names, the phase Hole when the context map
records pivotal events, and writes the proposal as `propose` does, its
printout saying where each Feature ticket goes in the Effort ticket's order.

Run as `python -m payload.programs.feature_cut.program cut <target-root> <proposal>`
once the human has approved it. It reads the map, or the thread, and the
context map again, and refuses a proposal they no longer match. While the
proposal is not approved it opens nothing: it writes the file again, its
header and its printout showing the list the choices now cut, so a human
who changed a choice sees the list before approving it. Once a map's is
approved, it opens the Effort ticket, labelled `effort`, then each Feature
ticket of the approved list, labelled `feature`, added to the Effort ticket
as sub-issues in the list's phase order, and then the Journeys ticket,
labelled `journeys`, as its last sub-issue. Once a thread's is approved, it
opens its Feature ticket, labelled `feature`, standalone, or added to the
Effort ticket and moved to just after the last Feature ticket of its phase,
the Effort ticket's Features section then naming it as added after the cut.
Each ticket is named as it opens, so a run that fails midway says which
tickets to close before a rerun. A map an open Effort ticket already names
is refused by both runs, since a second cut would open its tickets again.
The program does not check that the map is closed: that is its caller's
to know.

It exits 0 when the tickets are open, 1 while the proposal waits for the
human or the thread for its Big Picture storm, and 2 when it refuses its
inputs or fails: a line the Fit check did not clear, a thread's capability
keyed to no context, a thread of no capability or of several, an issue
that is no open Effort ticket, a map already cut, a proposal the map or the
thread no longer matches or that holds a choice its Hole cannot take, a map
body, a thread or a context map it cannot read, an answer the human could
not approve, or a model that did not answer, which it prints as `model
unavailable` naming the key.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from payload.programs.big_picture_storm.program import STORM
from payload.programs.feature_cut.closed_map import read_closed_map
from payload.programs.feature_cut.cut import UnchosenError, cut, listing
from payload.programs.feature_cut.filling import FillRequest, fill
from payload.programs.feature_cut.holes import (
    cut_features,
    phases,
    raise_holes,
    raise_thread_holes,
)
from payload.programs.feature_cut.insert import UNOPENED, Slot, order_of
from payload.programs.feature_cut.proposal import (
    OnMap,
    OnThread,
    Proposal,
    ProposalInvalidError,
    proposal_text,
    read_proposal,
)
from payload.programs.feature_cut.refusal import (
    CutRefusedError,
    StormNeededError,
    refuse_unplaced,
    refuse_unruled,
)
from payload.programs.feature_cut.thread import ThreadError, read_thread
from payload.programs.feature_cut.tickets import (
    STORM_TITLE,
    Effort,
    LateFeatureError,
    effort_ticket,
    feature_ticket,
    feature_ticket_from,
    journeys_ticket,
    names_map,
    storm_ticket,
    with_late_features,
)
from payload.programs.files import ModelFileError, write_text
from payload.programs.fit_check.context_map import ContextMapError, read_context_map
from payload.programs.fit_check.map_body import MapBodyError
from payload.programs.github import GhCli, GitHubError, Label
from payload.programs.headless.answer import AnswerInvalidError
from payload.programs.headless.claude import HeadlessError, ToollessClaudeCli
from payload.programs.headless.step import ModelUnavailableError, StepFailedError
from payload.programs.model_assignment import AssignmentError, assigned_model
from payload.programs.schemas import ModelInvalidError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.feature_cut.closed_map import ClosedMap, Planned
    from payload.programs.feature_cut.cut import Cut
    from payload.programs.feature_cut.holes import Feature, FilledHole, Hole
    from payload.programs.feature_cut.insert import Order
    from payload.programs.feature_cut.thread import Thread
    from payload.programs.feature_cut.tickets import Ticket
    from payload.programs.fit_check.context_map import ContextMap
    from payload.programs.github import GitHub
    from payload.programs.headless.claude import Headless

DONE, WAITING, FAILED = 0, 1, 2
KEY = "feature-cut.filler"
EFFORT = Label("effort", "0E8A16", "An Effort ticket the Feature cut opened from a closed map")
FEATURE = Label("feature", "1D76DB", "A Feature ticket: one feature in one bounded context")
JOURNEYS = Label(
    "journeys", "5319E7", "A Journeys ticket: each persona's journeys, then the skeleton"
)


class CutAlreadyError(Exception):
    """An open Effort ticket already names the map, so a second cut would open its tickets again."""


class ProposalStaleError(Exception):
    """The map or the context map changed since the proposal, so its Holes are not the map's."""


class NoEffortError(Exception):
    """The issue a thread's tickets are to join is no open Effort ticket."""


class StormWaitingError(Exception):
    """The thread's Big Picture storm ticket is still open, so the thread waits on it."""


REFUSED = (
    CutRefusedError,
    CutAlreadyError,
    ProposalStaleError,
    ProposalInvalidError,
    NoEffortError,
    LateFeatureError,
    ThreadError,
    MapBodyError,
    ContextMapError,
    AnswerInvalidError,
    AssignmentError,
    StepFailedError,
    HeadlessError,
    GitHubError,
    ModelFileError,
    ModelInvalidError,
    OSError,
)


@dataclass(frozen=True)
class Proposing:
    """One proposal: the target's root, the map's issue number, and the proposal file."""

    root: Path
    map_number: int
    proposal: Path


@dataclass(frozen=True)
class ThreadProposing:
    """One thread's proposal: the target's root, the thread, and the proposal file."""

    root: Path
    thread: OnThread
    proposal: Path


class Cuttable(Protocol):
    """What a proposal is cut from, read: the plan, its context map, features, Holes and phases."""

    @property
    def planned(self) -> Planned:
        """Return the closed map or the thread the features are cut from."""
        ...

    @property
    def context_map(self) -> ContextMap:
        """Return the context map the features are read against."""
        ...

    @property
    def features(self) -> tuple[Feature, ...]:
        """Return the features by the mechanical rules."""
        ...

    @property
    def holes(self) -> tuple[Hole, ...]:
        """Return the Holes the features leave."""
        ...

    @property
    def phases(self) -> tuple[str, ...]:
        """Return the phases the list is sorted by; none where it is not."""
        ...

    def listed(self, approved: Cut) -> tuple[str, ...]:
        """Return the list the choices cut, as lines the human reads."""
        ...

    def open_tickets(self, approved: Cut, github: GitHub) -> None:
        """Open the approved list's tickets."""
        ...


@dataclass(frozen=True)
class Inputs:
    """The closed map, its context map, the mechanical features and the Holes they leave."""

    closed: ClosedMap
    context_map: ContextMap
    features: tuple[Feature, ...]
    holes: tuple[Hole, ...]

    @property
    def planned(self) -> Planned:
        """Return the closed map, which the features are cut from."""
        return self.closed

    @property
    def phases(self) -> tuple[str, ...]:
        """Return the phases the context map's pivotal events mark; none without them."""
        return phases(self.context_map.pivotal_events)

    def listed(self, approved: Cut) -> tuple[str, ...]:
        """Return the list in the order its Feature tickets would open, then the lines dropped."""
        return listing(approved)

    def open_tickets(self, approved: Cut, github: GitHub) -> None:
        """Open the Effort ticket, then its Feature tickets in order, then its Journeys ticket."""
        effort = Effort(self.closed, self.context_map, approved)
        parent = _open(effort_ticket(effort), EFFORT, github)
        for feature in effort.approved.features:
            github.add_sub_issue(parent, _open(feature_ticket(effort, feature), FEATURE, github))
        github.add_sub_issue(parent, _open(journeys_ticket(effort), JOURNEYS, github))


@dataclass(frozen=True)
class ThreadInputs:
    """One thread, its context map, its features, the Holes they leave, and the order joined.

    `order` is the Effort ticket's sub-issue order the tickets join, None
    for standalone ones, which join no order.
    """

    source: OnThread
    planned: Thread
    context_map: ContextMap
    features: tuple[Feature, ...]
    holes: tuple[Hole, ...]
    order: Order | None

    @property
    def phases(self) -> tuple[str, ...]:
        """Return the phases of the order joined; none for standalone tickets."""
        return self.order.phases if self.order else ()

    def listed(self, approved: Cut) -> tuple[str, ...]:
        """Return the list, then where each Feature ticket goes: standalone, or in the order."""
        if self.order is None:
            return (*listing(approved), "standalone: no Effort ticket, so no order to join")
        order, said = self.order, list(listing(approved))
        for feature in approved.features:
            after = order.after(feature.phase)
            said.append(f"{feature.name} goes in {_place(after)} on #{self.source.effort}")
            order = order.with_ticket(Slot(UNOPENED, feature.name, feature.phase))
        return tuple(said)

    def open_tickets(self, approved: Cut, github: GitHub) -> None:
        """Open each Feature ticket; one joining an Effort ticket goes after the last of its phase.

        Its Effort ticket's order is the one read, each ticket opened put into it
        as it goes in, and its Features section then names each one, added late.
        The section is read before the first ticket opens, so an Effort ticket
        lacking it is refused with nothing opened.
        """
        order, effort = self.order, self.source.effort
        edited = None
        if effort is not None:
            edited = with_late_features(github.read_issue(effort).body, self.planned, approved)
        for feature in approved.features:
            ticket = feature_ticket_from(self.planned, self.context_map, feature)
            number = _open(ticket, FEATURE, github)
            if order is None or effort is None:
                continue
            after = order.after(feature.phase)
            github.add_sub_issue(effort, number)
            if after is None:
                github.put_sub_issue_first(effort, number)
            else:
                github.put_sub_issue_after(effort, number, after.number)
            order = order.with_ticket(Slot(number, feature.name, feature.phase))
        if effort is not None and edited is not None:
            github.edit_issue(effort, edited)
            _say(f"added {', '.join(f.name for f in approved.features)} to #{effort}'s Features")


def main(
    argv: Sequence[str] | None = None,
    github: GitHub | None = None,
    headless: Headless | None = None,
) -> int:
    """Run the proposal or the cut `argv` names; 0 the tickets open, 1 waiting, 2 failed."""
    arguments = _parser().parse_args(argv)
    port = github or GhCli(arguments.root)
    try:
        return _run(arguments, port, headless or ToollessClaudeCli(arguments.root))
    except StormWaitingError as waiting:
        _say(str(waiting))
        return WAITING
    except ModelUnavailableError as halted:
        print(f"model unavailable: `{KEY}` {halted}", file=sys.stderr)  # noqa: T201 - the halt
        return FAILED
    except REFUSED as refused:
        print(f"feature cut: {refused}", file=sys.stderr)  # noqa: T201 - why it failed
        return FAILED


def _run(arguments: argparse.Namespace, github: GitHub, headless: Headless) -> int:
    """Run the command `arguments` names, as `main` does, and return its exit code."""
    if arguments.command == "propose":
        run = Proposing(arguments.root, arguments.map, arguments.proposal)
        return propose(run, github, headless)
    if arguments.command == "propose-thread":
        thread = OnThread(arguments.thread.resolve(), arguments.effort)
        return propose_thread(
            ThreadProposing(arguments.root, thread, arguments.proposal), github, headless
        )
    return cut_tickets(arguments.root, arguments.proposal, github)


def propose(run: Proposing, github: GitHub, headless: Headless) -> int:
    """Write the proposed list for the human to approve; return 1 as `main` does, or raise."""
    inputs = _inputs(run.root, run.map_number, github)
    for head in inputs.context_map.undirected():
        _say(
            f"no supplier read from the relationship `{head}`: it names no two contexts "
            "with an arrow from upstream to downstream"
        )
    filled = _filled(run.root, inputs, headless)
    names = tuple(feature.name for feature in inputs.features)
    proposal = Proposal(OnMap(run.map_number), approved=False, features=names, holes=filled)
    _show(run.proposal, proposal, inputs)
    _say(f"approve the list in {run.proposal}, then run `cut`")
    return WAITING


def propose_thread(run: ThreadProposing, github: GitHub, headless: Headless) -> int:
    """Write the thread's list, or open the Big Picture storm it needs; return 1, or raise."""
    try:
        inputs = _thread_inputs(run.root, run.thread, github)
    except StormNeededError as needed:
        _open_storm(run.thread, needed, github)
        return WAITING
    for line in inputs.planned.lines:
        if len(line.contexts) > 1:
            _say(
                f"{line.name} is keyed to {' and '.join(line.contexts)}: approving the list "
                "rules it, one Feature ticket per context"
            )
    filled = _filled(run.root, inputs, headless)
    names = tuple(feature.name for feature in inputs.features)
    proposal = Proposal(run.thread, approved=False, features=names, holes=filled)
    _show(run.proposal, proposal, inputs)
    _say(f"approve the list in {run.proposal}, then run `cut`")
    return WAITING


def cut_tickets(root: Path, path: Path, github: GitHub) -> int:
    """Open the approved list's tickets; return 0, or 1 while it waits, as `main` does."""
    proposal = read_proposal(path)
    source = proposal.source
    inputs: Cuttable = (
        _inputs(root, source.number, github)
        if isinstance(source, OnMap)
        else _thread_inputs(root, source, github)
    )
    _same(inputs, proposal)
    if not proposal.approved:
        _show(path, proposal, inputs)
        _say(f"the proposal waits for approval: set `approved: true` in {path}")
        return WAITING
    try:
        approved = cut(inputs.features, proposal.holes, inputs.phases)
    except UnchosenError as unchosen:
        _say(f"{unchosen}: choose in {path}")
        return WAITING
    inputs.open_tickets(approved, github)
    return DONE


def _inputs(root: Path, map_number: int, github: GitHub) -> Inputs:
    """Read the closed map and the context map, refuse what the cut refuses, raise the Holes."""
    _uncut(map_number, github)
    closed = read_closed_map(github.read_issue(map_number))
    context_map = refuse_unruled(closed, read_context_map(root))
    features = cut_features(closed.lines)
    holes = raise_holes(closed, features, context_map)
    return Inputs(closed, context_map, features, holes)


def _thread_inputs(root: Path, source: OnThread, github: GitHub) -> ThreadInputs:
    """Read the thread, the Effort ticket it joins and the context map, refuse, raise the Holes.

    Raises:
        StormWaitingError: the thread's Big Picture storm ticket is still open.
        StormNeededError: no context the target knows holds the thread's capability.
    """
    thread = read_thread(source.file)
    if source.effort is not None:
        _open_effort(source.effort, github)
    _unwaited(thread, github)
    context_map = refuse_unplaced(thread, read_context_map(root))
    features = cut_features(thread.lines)
    ordered = source.effort is not None
    holes = raise_thread_holes(features, context_map, ordered=ordered)
    order = None
    if source.effort is not None:
        marked = phases(context_map.pivotal_events)
        order = order_of(github.sub_issues(source.effort), marked)
    return ThreadInputs(source, thread, context_map, features, holes, order)


def _uncut(map_number: int, github: GitHub) -> None:
    """Refuse a map an open Effort ticket already names."""
    for effort in github.open_issues(EFFORT.name):
        if names_map(effort.body, map_number):
            msg = f"map #{map_number} is already cut: {effort.title} (#{effort.number}) names it"
            raise CutAlreadyError(msg)


def _open_effort(number: int, github: GitHub) -> None:
    """Refuse an issue that is no open Effort ticket for a thread's tickets to join."""
    if number not in {effort.number for effort in github.open_issues(EFFORT.name)}:
        msg = f"#{number} is no open Effort ticket, labelled `{EFFORT.name}`, to join"
        raise NoEffortError(msg)


def _unwaited(thread: Thread, github: GitHub) -> None:
    """Refuse a thread whose Big Picture storm ticket is still open: it waits on it."""
    titles = {f"{STORM_TITLE}{line.name}" for line in thread.lines}
    for storm in github.open_issues(STORM.name):
        if storm.title in titles:
            msg = (
                f"the thread waits on {storm.title} (#{storm.number}): run the route again "
                "once its pull request merges"
            )
            raise StormWaitingError(msg)


def _open_storm(source: OnThread, needed: StormNeededError, github: GitHub) -> None:
    """Open the Big Picture storm ticket the thread waits on, under its Effort ticket if any."""
    number = _open(storm_ticket(read_thread(source.file), needed), STORM, github)
    if source.effort is not None:
        github.add_sub_issue(source.effort, number)
    _say(
        f"{needed}: the thread waits on this storm; run the route again once its pull request "
        "merges"
    )


def _filled(root: Path, inputs: Cuttable, headless: Headless) -> tuple[FilledHole, ...]:
    """Ask the filler for the Holes' fills; ask nothing where no Hole is raised."""
    if not inputs.holes:
        return ()
    request = FillRequest(inputs.planned, inputs.features, inputs.context_map, inputs.holes)
    return fill(headless, assigned_model(root, KEY), request)


def _same(inputs: Cuttable, proposal: Proposal) -> None:
    """Refuse a proposal whose features or Holes are no longer those its source raises."""
    features = tuple(feature.name for feature in inputs.features)
    holes = tuple(filled.hole for filled in proposal.holes)
    if features != proposal.features or holes != inputs.holes:
        msg = (
            f"{proposal.source.named} or its context map changed since the proposal: propose again"
        )
        raise ProposalStaleError(msg)


def _show(path: Path, proposal: Proposal, inputs: Cuttable) -> None:
    """Write the proposal, its header showing the list its choices cut, and print that list."""
    shown = _shown(inputs, proposal.holes)
    write_text(path, proposal_text(proposal, shown))
    for line in shown:
        _say(line, prefix="")


def _shown(inputs: Cuttable, filled: tuple[FilledHole, ...]) -> tuple[str, ...]:
    """Return the list the filler's choices cut, or why it is not cut yet."""
    try:
        return inputs.listed(cut(inputs.features, filled, inputs.phases))
    except UnchosenError as unchosen:
        return (f"not cut yet: {unchosen}",)


def _place(after: Slot | None) -> str:
    """Return where a Feature ticket goes in the Effort ticket's order, as the listing says it."""
    if after is None:
        return "first"
    opened = after.number != UNOPENED
    return f"after {after.title} (#{after.number})" if opened else f"after {after.title}"


def _open(ticket: Ticket, label: Label, github: GitHub) -> int:
    """Open the ticket, labelled, and say it opened; return its number."""
    number = github.open_issue(ticket.title, ticket.body, label)
    _say(f"opened {ticket.title} (#{number})")
    return number


def _say(line: str, prefix: str = "feature cut: ") -> None:
    print(f"{prefix}{line}")  # noqa: T201 - what the cut proposed and opened


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="feature_cut", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    proposing = commands.add_parser("propose", help="propose the list for the human to approve")
    proposing.add_argument("root", type=Path, help="the target's root, where CONTEXT-MAP.md is")
    proposing.add_argument("map", type=int, help="the closed wayfinder map's issue number")
    proposing.add_argument("proposal", type=Path, help="the proposal file to write")
    threading = commands.add_parser(
        "propose-thread", help="propose a one-session thread's Feature ticket for the human"
    )
    threading.add_argument("root", type=Path, help="the target's root, where CONTEXT-MAP.md is")
    threading.add_argument("thread", type=Path, help="the file the thread was written to")
    threading.add_argument("proposal", type=Path, help="the proposal file to write")
    threading.add_argument(
        "--effort", type=int, help="the Effort ticket the Feature ticket joins; none standalone"
    )
    cutting = commands.add_parser("cut", help="open the tickets of an approved proposal")
    cutting.add_argument("root", type=Path, help="the target's root, where CONTEXT-MAP.md is")
    cutting.add_argument("proposal", type=Path, help="the proposal file, approved")
    return parser


if __name__ == "__main__":
    sys.exit(main())
