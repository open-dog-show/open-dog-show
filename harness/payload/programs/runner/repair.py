"""The merge workflow's repair-ticket step (ADR-0032, ADR-0073): a red Journey's repair ticket.

Run as `python -m payload.programs.runner.repair <context-home>` by the
integration workflow on main, after its run went red. It reads what the run
left in the runner's folder, the red journeys (`red_journeys.py`) and the
integration report, and for each red journey opens one repair ticket through
the GitHub port, or comments on the one still open for that journey. A ticket
is the Stop the red Journey issues: its body is the Red Journey Handover, the
journey as its subject, the commit it stopped on and the report, followed by
the repair frame, so every artefact is connected to the one failure: the push
that found the journey red against the commit main stood at before it, the
Journey and crash-script hits, the allowed scope, the Slices the push
touched and the hand-written files it changed outside them, its wiring, the
read-only files it changed, named apart as outside the repair's reach, and
the verification path, the journey, those Slices' Scenario suites and, when
the push changed a file outside every Slice, the integration suite. The
Slices the push touched are those whose Context-model file, Fill file or
ledger entry it changed; their Scenario suites are the files their committed
ledger entries name; a file outside every Slice is neither one of those nor
a generated file, and it is read-only where the read-only Gate denies it to
an implement diff, a repair's among them. Reverting is the human's call,
never the step's.

A journey with no repair ticket open is taken to have been green before the
push, so the ticket it opens points at that push; a comment on an open ticket
says only that the journey is still red, and frames that push's own Slices.
Nothing here reads an earlier run. The program prints each ticket it opened or
commented on and exits 0; with no red journey left by the run it does nothing.
"""

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from payload.programs import git
from payload.programs.context_model import DIRECTORY, load_context_model
from payload.programs.files import read_bytes
from payload.programs.gates.journey import ROW as JOURNEY_ROW
from payload.programs.gates.readonly import read_only
from payload.programs.github import GhCli, Label
from payload.programs.ledger.entry import entry_path, scenario_test_files
from payload.programs.region_manifest import load_region_manifest
from payload.programs.runner.counter import Source, Tally
from payload.programs.runner.handover import Handover, StopKind, Stopped, render
from payload.programs.runner.integration import INTEGRATION_REPORT
from payload.programs.runner.red_journeys import RED_JOURNEYS, RedJourney, RedRun, read_red
from payload.programs.runner.run_log import identity
from payload.programs.target_config import Stack, load_target_config
from payload.programs.typescript import profile

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from payload.programs.github import GitHub, Issue

MAIN = "main"
MARKER_OPEN = "<!-- repair-ticket "
MARKER_CLOSE = " -->"
TITLE_OPEN, TITLE_CLOSE = "Repair: ", " is red on main"
REPAIR = Label(
    "repair",
    "D93F0B",
    "A repair ticket a red Journey on main opened, with its repair frame",
)


@dataclass(frozen=True)
class Frame:
    """A repair frame's allowed scope and verification path.

    `slices` and `wiring` are the scope, the Slices the push touched and the
    hand-written files it changed outside them; `read_only` the files it
    changed that no repair may edit; `suites` the Slices' Scenario suites and
    `integration` the integration suite, run when the push changed a file
    outside every Slice.
    """

    slices: tuple[str, ...]
    suites: tuple[str, ...]
    wiring: tuple[str, ...] = ()
    integration: tuple[str, ...] = ()
    read_only: tuple[str, ...] = ()

    @property
    def outside(self) -> bool:
        """Whether the push changed a file outside every Slice, hand-written or read-only."""
        return bool(self.wiring or self.read_only)


@dataclass(frozen=True)
class Repair:
    """What the step repairs: the red run, the push's repair frame and the integration report."""

    run: RedRun
    frame: Frame
    report: str | None = None


def marker(red: RedJourney) -> str:
    """Return the line that marks a repair ticket as the journey's, so a later run finds it."""
    return f"{MARKER_OPEN}journey {red.test}{MARKER_CLOSE}"


def open_ticket(issues: Sequence[Issue], red: RedJourney) -> Issue | None:
    """Return the journey's repair ticket among the open ones, the oldest if several."""
    line = marker(red)
    return next((issue for issue in issues if line in issue.body.splitlines()), None)


def touched_slices(changed: Collection[str], home: Path) -> tuple[str, ...]:
    """Return the Slices whose Context-model file, Fill file or ledger entry the paths change.

    In the Context model's Slice order; a Fill file names each Slice its region serves.
    """
    served = {
        slice_
        for region in load_region_manifest(home).regions
        if region.fill in changed
        for slice_ in region.serves
    }
    return tuple(
        s.name
        for s in load_context_model(home).slices
        if s.name in served or f"{DIRECTORY}/{s.source}" in changed or entry_path(s.name) in changed
    )


def outside_slices(changed: Collection[str], home: Path) -> tuple[str, ...]:
    """Return each changed path that belongs to no Slice, sorted.

    A Slice's own files are its Context-model file, the Fill files, its ledger
    entry and the generated files, which follow the models.
    """
    slices = load_context_model(home).slices
    manifest = load_region_manifest(home)
    owned = {
        *(f"{DIRECTORY}/{s.source}" for s in slices),
        *(entry_path(s.name) for s in slices),
        *(region.fill for region in manifest.regions),
        *manifest.generated,
    }
    return tuple(sorted(path for path in changed if path not in owned))


def integration_suite(home: Path) -> tuple[str, ...]:
    """Return every integration test file at the home, as its Stack profile names one."""
    match load_target_config(home).stack:
        case Stack.TYPESCRIPT:
            return tuple(profile.integration_tests(home))


def scenario_suites(slices: Sequence[str], home: Path) -> tuple[str, ...]:
    """Return the Scenario test files the Slices' committed ledger entries name, sorted."""
    found: set[str] = set()
    for slice_ in slices:
        path = entry_path(slice_)
        content = read_bytes(home / path)
        if content is not None:
            found |= set(scenario_test_files(yaml.safe_load(content.decode("utf-8")), path))
    return tuple(sorted(found))


def diagnosis(run: RedRun, red: RedJourney, *, still_red: bool) -> str:
    """Return the Handover's diagnosis: one paragraph naming the failure and where to look."""
    if red.crash is not None:
        failed = (
            f"The Journey set could not be judged on main at `{run.pushed}`: {red.crash.strip()}"
        )
    else:
        journey = sum(1 for hit in red.hits if hit.carrier == JOURNEY_ROW)
        crashes = len(red.hits) - journey
        failed = (
            f"The Journey test `{red.test}` is red on main at `{run.pushed}`, with "
            f"{journey} Journey Gate hits and {crashes} crash script hits"
        )
    if still_red:
        where = "It was already red before this push, as this ticket's opening says"
    else:
        where = (
            f"Main stood at `{run.before}` before this push and no repair ticket was open for "
            "the journey, so the push is the first place to look"
        )
    return f"{failed}. {where}; reverting is the human's call."


def handover(repair: Repair, red: RedJourney, *, still_red: bool) -> Handover:
    """Return the Red Journey Handover the repair ticket, or its comment, carries."""
    failures = tuple(sorted({identity(hit) for hit in red.hits})) or (red.test,)
    tally = Tally(
        branch=MAIN,
        source=Source.MAIN,
        claims=1,
        failing=1,
        failures=tuple((failure, 1) for failure in failures),
        latest=failures,
    )
    return Handover(
        kind=StopKind.RED_JOURNEY,
        subject=red.journey,
        diagnosis=diagnosis(repair.run, red, still_red=still_red),
        hot_spot=None,
        stopped=Stopped(MAIN, repair.run.pushed),
        tally=tally,
        report=repair.report,
    )


def frame_lines(repair: Repair, red: RedJourney) -> list[str]:
    """Return the repair frame: the push, the hits, the allowed scope and the verification path."""
    run, frame = repair.run, repair.frame
    hits = ["```text", *(str(hit) for hit in red.hits), "```", ""] if red.hits else []
    return [
        marker(red),
        "## Repair frame",
        "",
        (
            f"The push of `{run.pushed}` found {red.journey} red; "
            f"main stood at `{run.before}` before it."
        ),
        "",
        *_scope_lines(frame),
        *_verification_lines(frame, red),
        *hits,
        "Reverting the push is the human's call; the repair ticket never does it.",
    ]


def _scope_lines(frame: Frame) -> list[str]:
    slices = (
        f"the Slices the push touched, {', '.join(frame.slices)}"
        if frame.slices
        else "no Slice: the push changed no Context-model file, Fill file or ledger entry"
    )
    lines = [f"**Allowed scope**: {slices}.", ""]
    if frame.wiring:
        lines = [
            f"**Allowed scope**: {slices}; and the hand-written files it changed outside them:",
            "",
            *(f"- `{path}`" for path in frame.wiring),
            "",
        ]
    if frame.read_only:
        lines += [
            (
                "**Outside the repair's reach**: the read-only files the push changed; a fix "
                "there goes back through the Storm or the Translation, a Broader repair Stop:"
            ),
            "",
            *(f"- `{path}`" for path in frame.read_only),
            "",
        ]
    return lines


def _verification_lines(frame: Frame, red: RedJourney) -> list[str]:
    first = (
        f"the Journey test `{red.test}` against its own instance"
        if red.crash is None
        else "the Journey set, once each Journey test's instance builds and starts"
    )
    integration = (
        " and the integration suite, since the push changed files outside every Slice"
        if frame.outside
        else ""
    )
    suites = [*frame.suites, *(frame.integration if frame.outside else ())]
    return [
        f"**Verification path**: {first}, then the Scenario suites of those Slices{integration}:",
        "",
        *([f"- `{suite}`" for suite in suites] or ["- none"]),
        "",
    ]


def ticket_body(repair: Repair, red: RedJourney, *, still_red: bool = False) -> str:
    """Return the repair ticket's body, or its comment: the Handover, then the repair frame."""
    opening = render(handover(repair, red, still_red=still_red))
    return opening + "\n" + "\n".join(frame_lines(repair, red)) + "\n"


def title(red: RedJourney) -> str:
    """Return the repair ticket's title."""
    return f"{TITLE_OPEN}{red.journey}{TITLE_CLOSE}"


def red_journey(ticket_title: str) -> str | None:
    """Return the journey a repair ticket's title names red, or None for another title.

    A crashed Journey Gate's ticket names `JOURNEY_SET`, every journey at once.
    """
    matched = re.fullmatch(
        f"{re.escape(TITLE_OPEN)}(?P<journey>.+){re.escape(TITLE_CLOSE)}", ticket_title
    )
    return matched["journey"] if matched else None


def open_or_append(github: GitHub, repair: Repair) -> list[str]:
    """Open a repair ticket per red journey, or comment on its open one; return what was done."""
    issues = github.open_issues(REPAIR.name)
    done: list[str] = []
    for red in repair.run.journeys:
        found = open_ticket(issues, red)
        if found is None:
            number = github.open_issue(title(red), ticket_body(repair, red), REPAIR)
            done.append(f"repair: opened #{number} for {red.journey}")
        else:
            github.comment(found.number, ticket_body(repair, red, still_red=True))
            done.append(f"repair: commented on #{found.number}, {red.journey} still red")
    return done


def frame_of(home: Path, run: RedRun) -> Frame:
    """Return the repair frame of the push: its Slices, its wiring, and their suites."""
    changed = frozenset(git.changed_paths(home, run.before, run.pushed))
    slices = touched_slices(changed, home)
    outside = outside_slices(changed, home)
    wired = tuple(path for path in outside if not read_only(path))
    guarded = tuple(path for path in outside if read_only(path))
    integration = integration_suite(home) if outside else ()
    return Frame(slices, scenario_suites(slices, home), wired, integration, guarded)


def main(argv: Sequence[str], github: GitHub | None = None) -> int:
    """Open or comment on a repair ticket per red journey the run left at the home; 0."""
    parser = argparse.ArgumentParser(prog="repair", description="Open the repair tickets.")
    parser.add_argument("home", type=Path, help="the context's home")
    home: Path = parser.parse_args(argv).home
    text = read_bytes(home / RED_JOURNEYS)
    if text is None:
        print("repair: the run left no red journey; no repair ticket")  # noqa: T201 - the program's report
        return 0
    run = read_red(text.decode("utf-8"))
    report = read_bytes(home / INTEGRATION_REPORT)
    text_report = None if report is None else report.decode("utf-8")
    done = open_or_append(github or GhCli(home), Repair(run, frame_of(home, run), text_report))
    print("\n".join(done))  # noqa: T201 - the program's report
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
