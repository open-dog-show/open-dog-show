"""The Fit check program (ADR-0052, ADR-0077): run at charting and before the close, then ruled.

Run as `python -m payload.programs.fit_check.program check <target-root> <map> <items-file>`
as charting's last act. It reads the map issue's What list through the
tracker and `CONTEXT-MAP.md` at the target's root. With no capability there
is nothing to check. With no context map, the one signal then, there is
nothing to rule: it opens the Big Picture storm ticket over the whole effort
on the map and records the Decisions-so-far line. Otherwise it computes the
signals and asks for the whole-map proposals on `fit-check.proposals`'s Model
assignment, headless with no tools, capped by Payload config. A map that fits
raises no item, and nothing is written. Any item is written, numbered and
unruled, to the items file for the human to rule.

Run `close` with the same arguments once every other ticket on the map is
closed. It is the check again over the What list as the tickets left it,
signals only, with no proposals: what the Feature cut would refuse, raised
while the map is still open to take a ticket. A line keyed to several
contexts that an earlier Fit check line ruled, keyed as it is now, is not
raised again. The program does not check that the other tickets are closed:
that is its caller's to know. With no context map it opens the storm over
the whole effort, as at charting.

Run as `python -m payload.programs.fit_check.program rule <target-root> <items-file>`
once every item in the file is ruled. Each `domain-modeling` item opens a
grilling ticket on the map that asks its question; the `big-picture` items
open one Big Picture storm ticket over the scope they flag; and the rulings
are written to the map as the stage's one Decisions-so-far line and onto
each ruled capability's Decisions. The map body is read again just before
it is written, so an edit another session made meanwhile is kept.

A storm ticket is labelled `wayfinder:storm` and put first in the map's
sub-issue order, so it is first on the frontier while it is unclaimed; no
blocked-by edge is added onto the map's other tickets. Each ticket is named
as it opens, so a run that fails before the map is written says which
tickets to close before a rerun. A map whose Decisions so far already holds
a stage's Fit check line is refused at that stage, since a rerun would rule
its items, and open their tickets, again.

It exits 0 when nothing is left to rule, 1 while items wait for the human,
and 2 when it refuses its inputs or fails: a map already checked, a map body
or a context map it cannot read, an answer the human could not rule, or a
model that did not answer, which it prints as `model unavailable` naming the
key.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs.files import ModelFileError, write_text
from payload.programs.fit_check.context_map import ContextMapError, read_context_map
from payload.programs.fit_check.items import joined, signals
from payload.programs.fit_check.items_file import items_text, read_items
from payload.programs.fit_check.map_body import (
    MapBodyError,
    Stage,
    fit_check_lines,
    has_fit_check,
    what_list,
    with_capability_rulings,
    with_decision,
)
from payload.programs.fit_check.proposals import ProposalInputs, Proposed, load_cap, propose
from payload.programs.fit_check.rulings import (
    Opened,
    Recorded,
    Ruling,
    TicketType,
    big_picture_ticket,
    capability_rulings,
    cleared,
    decision_line,
    domain_modeling_ticket,
    no_map_line,
    whole_effort_rulings,
    whole_effort_ticket,
)
from payload.programs.github import GhCli, GitHubError, Label
from payload.programs.headless.answer import AnswerInvalidError
from payload.programs.headless.claude import HeadlessError, ToollessClaudeCli
from payload.programs.headless.step import ModelUnavailableError, StepFailedError
from payload.programs.model_assignment import AssignmentError, assigned_model
from payload.programs.schemas import ModelInvalidError

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from payload.programs.fit_check.items import Item
    from payload.programs.fit_check.items_file import RuledItems
    from payload.programs.fit_check.map_body import Capability
    from payload.programs.fit_check.rulings import Ticket
    from payload.programs.github import GitHub
    from payload.programs.headless.claude import Headless

DONE, WAITING, FAILED = 0, 1, 2
KEY = "fit-check.proposals"
# The forked /wayfinder's label per ticket type, which names the skill the ticket's session runs.
LABELS = {
    TicketType.GRILLING: Label("wayfinder:grilling", "5319e7", "Wayfinder grilling"),
    TicketType.STORM: Label("wayfinder:storm", "5319e7", "Wayfinder storm"),
}
STAGES = {"check": Stage.CHARTING, "close": Stage.CLOSE}


class CheckedError(Exception):
    """The map records the stage's Fit check line, so a rerun would rule its items again."""


REFUSED = (
    CheckedError,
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
class Check:
    """One check: the target's root, the map's issue number, the items file, and the stage."""

    root: Path
    map_number: int
    items: Path
    stage: Stage


def main(
    argv: Sequence[str] | None = None,
    github: GitHub | None = None,
    headless: Headless | None = None,
) -> int:
    """Run the check, close or rulings `argv` names; 0 nothing left to rule, 1 waiting, 2 failed."""
    arguments = _parser().parse_args(argv)
    port = github or GhCli(arguments.root)
    try:
        if arguments.command in STAGES:
            stage = STAGES[arguments.command]
            run = Check(arguments.root, arguments.map, arguments.items, stage)
            return check(run, port, headless or ToollessClaudeCli(arguments.root))
        return rule(arguments.items, port)
    except ModelUnavailableError as halted:
        print(f"model unavailable: `{KEY}` {halted}", file=sys.stderr)  # noqa: T201 - the halt
        return FAILED
    except REFUSED as refused:
        print(f"fit check: {refused}", file=sys.stderr)  # noqa: T201 - why it failed
        return FAILED


def check(run: Check, github: GitHub, headless: Headless) -> int:
    """Check the map's What list against the context map at the run's stage; return as `main` does.

    Only charting asks for the whole-map proposals: before the map closes the
    check is the signals alone.
    """
    body = _unchecked(run.map_number, run.stage, github)
    capabilities = what_list(body)
    if not capabilities:
        _say("the What list holds no capability, so there is nothing to check")
        return DONE
    context_map = read_context_map(run.root)
    if context_map is None:
        (no_map,) = signals(capabilities, None)
        _say(f"{no_map.label}, so the storm covers the whole effort")
        _storm_the_whole_effort(run, capabilities, github)
        return DONE
    proposed: tuple[Item, ...] = ()
    if run.stage is Stage.CHARTING:
        inputs = ProposalInputs(capabilities, context_map, load_cap())
        proposed = _proposed(run.root, inputs, headless).items
    lines = fit_check_lines(body)
    raised = tuple(i for i in signals(capabilities, context_map.contexts) if not cleared(i, lines))
    items = (*raised, *proposed)
    if not items:
        _say("the map fits: no item to rule")
        return DONE
    write_text(run.items, items_text(run.map_number, run.stage, items))
    _report(run.items, items)
    return WAITING


def rule(path: Path, github: GitHub) -> int:
    """Record the rulings in the items file at `path` on its map; return 0 or 1, as `main` does."""
    ruled = read_items(path)
    if ruled.unruled:
        waiting = joined(tuple(str(number) for number in ruled.unruled))
        waits = "item {} waits" if len(ruled.unruled) == 1 else "items {} wait"
        _say(f"{waits.format(waiting)} for a ruling in {path}")
        return WAITING
    capabilities = what_list(_unchecked(ruled.map_number, ruled.stage, github))
    recorded = _opened(ruled, capabilities, github)
    line = decision_line(recorded, ruled.stage)
    _record(ruled.map_number, _ruled_body(capability_rulings(recorded), line), github)
    print(line)  # noqa: T201 - the rulings, as the map now holds them
    return DONE


def _unchecked(map_number: int, stage: Stage, github: GitHub) -> str:
    """Return the map's body, or refuse one with no What list or holding the stage's line."""
    body = github.read_issue(map_number).body
    what_list(body)
    if has_fit_check(body, stage):
        msg = f"map #{map_number} already records a {stage.label}; a rerun would rule it again"
        raise CheckedError(msg)
    return body


def _proposed(root: Path, inputs: ProposalInputs, headless: Headless) -> Proposed:
    """Ask for the whole-map proposals on the key's model at `root`; say how many were dropped."""
    proposed = propose(headless, assigned_model(root, KEY), inputs)
    if proposed.dropped:
        noun = "proposal" if proposed.dropped == 1 else "proposals"
        _say(f"{proposed.dropped} {noun} past the cap of {inputs.cap} dropped")
    return proposed


def _storm_the_whole_effort(
    run: Check, capabilities: tuple[Capability, ...], github: GitHub
) -> None:
    storm = _open_first(run.map_number, whole_effort_ticket(capabilities), github)
    line = no_map_line(storm, run.stage)
    rulings = whole_effort_rulings(capabilities, storm)
    _record(run.map_number, _ruled_body(rulings, line), github)
    print(line)  # noqa: T201 - the storm, as the map now holds it


def _opened(
    ruled: RuledItems, capabilities: tuple[Capability, ...], github: GitHub
) -> tuple[Recorded, ...]:
    """Open the storm ticket first, then each `/domain-modeling` ticket; return every ruling."""
    rulings = ruled.rulings()
    stormed = tuple(item for item, ruling in rulings if ruling is Ruling.BIG_PICTURE)
    storm = None
    if stormed:
        storm = _open_first(ruled.map_number, big_picture_ticket(stormed, capabilities), github)
    recorded: list[Recorded] = []
    for item, ruling in rulings:
        ticket = storm if ruling is Ruling.BIG_PICTURE else None
        if ruling is Ruling.DOMAIN_MODELING:
            ticket = _open(ruled.map_number, domain_modeling_ticket(item), github)
        recorded.append(Recorded(item, ruling, ticket))
    return tuple(recorded)


def _open_first(map_number: int, ticket: Ticket, github: GitHub) -> Opened:
    """Open the storm ticket on the map and put it first in the map's order."""
    opened = _open(map_number, ticket, github)
    github.put_sub_issue_first(map_number, opened.number)
    return opened


def _open(map_number: int, ticket: Ticket, github: GitHub) -> Opened:
    """Open the ticket, labelled by its type, as the map's last sub-issue, and say it opened."""
    label = LABELS[ticket.kind]
    opened = Opened(github.open_issue(ticket.title, ticket.body, label), ticket.title)
    _say(f"opened {opened.named}")
    github.add_sub_issue(map_number, opened.number)
    return opened


def _record(map_number: int, edit: Callable[[str], str], github: GitHub) -> None:
    """Write the map body as it is now, read again, with `edit` applied."""
    github.edit_issue(map_number, edit(github.read_issue(map_number).body))


def _ruled_body(rulings: Mapping[str, str], line: str) -> Callable[[str], str]:
    """Return the edit that writes the line and each capability's rulings onto a map body."""
    return lambda body: with_decision(with_capability_rulings(body, rulings), line)


def _report(path: Path, items: tuple[Item, ...]) -> None:
    for number, item in enumerate(items, start=1):
        _say(f"{number}. {item.label}{f': {item.reason}' if item.reason else ''}", prefix="")
    _say(f"rule each item fits, domain-modeling or big-picture in {path}, then run `rule`")


def _say(line: str, prefix: str = "fit check: ") -> None:
    print(f"{prefix}{line}")  # noqa: T201 - what the check found


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fit_check", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    checking = commands.add_parser("check", help="check the What list against the context map")
    checking.add_argument("root", type=Path, help="the target's root, where CONTEXT-MAP.md is")
    checking.add_argument("map", type=int, help="the wayfinder map's issue number")
    checking.add_argument("items", type=Path, help="the items file to write for the human")
    closing = commands.add_parser("close", help="check again, signals only, before the map closes")
    closing.add_argument("root", type=Path, help="the target's root, where CONTEXT-MAP.md is")
    closing.add_argument("map", type=int, help="the wayfinder map's issue number")
    closing.add_argument("items", type=Path, help="the items file to write for the human")
    ruling = commands.add_parser("rule", help="record the rulings of a ruled items file")
    ruling.add_argument("root", type=Path, help="the target's root, its repository checked out")
    ruling.add_argument("items", type=Path, help="the items file, every item ruled")
    return parser


if __name__ == "__main__":
    sys.exit(main())
