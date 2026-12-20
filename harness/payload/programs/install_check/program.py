"""The Install check (ADR-0029, ADR-0032, ADR-0049, ADR-0050): the Payload proved on a target.

`python -m payload.programs.install_check.program <target-root> [--home <path>]
[--base <revision>] [--harness <url>] [--report <file>] [--record]` holds the
target at `<target-root>`, the Payload installed in its `harness/` project, to
its steps in order, at zero tokens, stopping at the first red one:

1. the Payload lock (HAR-INST-05): the checked-out tree against the lock,
   offline, line endings read as LF and the target's unlisted files its own;
2. the lock re-derived (HAR-INST-05), only when the lock changed from
   `--base` or no base is given: the harness's `main` fetched from
   `--harness`, the lock derived at its version and compared, a version off
   `main` red;
3. the Always-on cap (HAR-INST-03): the Payload's contribution as installed,
   its root block as the target's `AGENTS.md` holds it, under the cap;
4. the installs (ADR-0086): the Stack profile's pinned tools into the
   Payload's project in the target, unless they are already, then the install command the
   home's `harness.yml` names, at the context's home, `--home`, the target's
   root unless given; a config that names none is red;
5. HAR-GATE-TSCONFIG and HAR-GATE-MODELS at the context's home;
6. the reference model run (HAR-INST-01): the reference model the target's
   project holds, on its host files, through every mechanical step in a
   temporary directory, on the pinned tools and the Node, git and uv of the
   machine it runs on.

Then it reads the Self-drift check's target-side findings and the Always-on
layer as installed, reported and never red. The report, in Markdown, names
each step run and the hits of the red one, and is printed, and appended to
`--report` when given. On a green run with `--record`, as CI runs it, its last
step writes one Install record through the Scoreboard's writer, stamped with
the lock's version; a red run writes nothing. It exits 0 when green, 1 when
red, and 2, naming why, on a command line it cannot read, a target with no
full Payload lock, or a lock, convention list, revision or harness it cannot
read.
"""

import argparse
import sys
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git, scoreboard
from payload.programs.always_on import (
    CAP_FILE,
    REFERENCE_MODEL,
    installed_contribution,
    load_cap,
    rule_file_tokens,
    whole_layer,
)
from payload.programs.files import read_bytes, same_text
from payload.programs.gates import always_on_cap, models, tsconfig
from payload.programs.gates.gate import Diff
from payload.programs.github import GhCli, GitHubError
from payload.programs.install_check.lock_check import compare, rederive
from payload.programs.install_check.reading import fetch_release, read_tree
from payload.programs.install_check.record import Layer, install_record
from payload.programs.installs import NoInstallCommandError, install_all
from payload.programs.payload_lock import LOCK_FILE, LockError, PayloadLock, read_lock
from payload.programs.reference_run import ReferenceSources, reference_run
from payload.programs.self_drift.conventions import ConventionsError
from payload.programs.self_drift.target import Target, findings, read_target, render

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from payload.programs.gates.hit import Hit
    from payload.programs.github import GitHub
    from payload.programs.typescript.profile import ToolRun

    type ReferenceRun = Callable[[ReferenceSources, Path], bool]
    type Installs = Callable[[Path], ToolRun]

GREEN, RED, REFUSED = 0, 1, 2
HARNESS_URL = "https://github.com/pslits/ddd-clean-architecture-harness.git"
# The target's folder holding the Payload's uv project (ADR-0049's amendment from #179).
PROJECT = "harness"
TITLE = "## Install check"


class RefusedError(Exception):
    """The Install check cannot run on this target; the message says why."""


@dataclass(frozen=True)
class CheckRequest:
    """What to check: the target's root, the context's home, the base, the harness, the record.

    `installs` runs the installs at the home (`installs.install_all`) unless a test gives another.
    """

    root: Path
    home: Path
    base: str | None = None
    harness: str = HARNESS_URL
    report: Path | None = None
    record: bool = False
    installs: Installs = install_all

    @property
    def payload(self) -> Path:
        """Return the Payload's folder in the target's project."""
        return self.root / PROJECT / "payload"


@dataclass(frozen=True)
class Check:
    """One run: the request, the target's lock, and the reference model run it uses."""

    request: CheckRequest
    lock: PayloadLock
    run: ReferenceRun


@dataclass(frozen=True)
class Outcome:
    """One step's outcome: its name, whether it is green, and its report lines."""

    step: str
    green: bool = True
    lines: tuple[str, ...] = ()


def _of_hits(step: str, hits: Sequence[Hit]) -> Outcome:
    return Outcome(step, not hits, tuple(f"- {hit}" for hit in hits))


def _say(line: str) -> None:
    print(f"install check: {line}", flush=True)  # noqa: T201 - the program's progress


def lock_hits(root: Path, lock: PayloadLock) -> list[Hit]:
    """Return HAR-INST-05's hits on the tree checked out at `root` against its lock."""
    return compare(lock, read_tree(root, lock))


def rederived_hits(lock: PayloadLock, harness: str) -> list[Hit]:
    """Return HAR-INST-05's hits on the lock against the one derived from `harness` at its version.

    Raises:
        GitError: the harness cannot be fetched.
    """
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
        return rederive(lock, fetch_release(harness, lock.version, Path(scratch)))


def lock_step(check: Check) -> Outcome:
    """Compare the checked-out tree with the Payload lock (HAR-INST-05)."""
    return _of_hits("the Payload lock (HAR-INST-05)", lock_hits(check.request.root, check.lock))


def rederive_step(check: Check) -> Outcome:
    """Derive the lock again from the harness at its version, when the lock changed.

    Raises:
        GitError: the base is no revision, or the harness cannot be fetched.
    """
    step = "the lock re-derived (HAR-INST-05)"
    if not lock_changed(check.request.root, check.request.base):
        return Outcome(step, lines=("- the lock is unchanged from the base; not re-derived",))
    _say(f"$ fetch the harness's main from {check.request.harness}")
    return _of_hits(step, rederived_hits(check.lock, check.request.harness))


def lock_changed(root: Path, base: str | None) -> bool:
    """Whether the lock at `root` differs from the one `base` holds; with no base, it may have.

    Raises:
        GitError: `base` names no revision of the target.
    """
    if base is None:
        return True
    if not git.resolves(root, base):
        msg = f"the base {base} is no revision of the target at {root}"
        raise git.GitError(msg)
    before = git.show_optional(root, base, LOCK_FILE)
    now = read_bytes(root / LOCK_FILE)
    return before is None or now is None or not same_text(before, now)


def cap_step(check: Check) -> Outcome:
    """Hold the Payload's Always-on contribution, as installed, to its cap (HAR-INST-03)."""
    payload = check.request.payload
    parts = installed_contribution(check.request.root, payload)
    hits = always_on_cap.check(parts, load_cap(payload / CAP_FILE))
    return _of_hits("the Always-on cap (HAR-INST-03)", hits)


def installs_step(check: Check) -> Outcome:
    """Install the pinned tools, then the target's own dependencies at the home (ADR-0086)."""
    step = "the installs (ADR-0086)"
    _say("$ the Payload's pinned tools, then the target's install command")
    try:
        installed = check.request.installs(check.request.home)
    except NoInstallCommandError as missing:
        return Outcome(step, green=False, lines=(f"- {missing}; name it, as `install: npm ci`",))
    if installed.passed:
        return Outcome(step)
    print(installed.output)  # noqa: T201 - what the failed install printed
    return Outcome(step, green=False, lines=("- an install failed; its output is printed above",))


def gates_step(check: Check) -> Outcome:
    """Run HAR-GATE-TSCONFIG and HAR-GATE-MODELS at the context's home."""
    home = check.request.home
    head = git.head(home)
    diff = Diff(home, head, head)
    hits = [*tsconfig.GATE.run(diff), *models.GATE.run(diff)]
    return _of_hits("HAR-GATE-TSCONFIG and HAR-GATE-MODELS", hits)


def reference_step(check: Check) -> Outcome:
    """Run the reference model the target's project holds through every step (HAR-INST-01)."""
    project = check.request.root / PROJECT
    sources = ReferenceSources(project / "payload" / REFERENCE_MODEL, project / "reference-target")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
        green = check.run(sources, Path(scratch) / "reference-run")
    lines = () if green else ("- the reference model run is red; its steps are printed above",)
    return Outcome("the reference model run (HAR-INST-01)", green, lines)


STEPS: tuple[Callable[[Check], Outcome], ...] = (
    lock_step,
    rederive_step,
    cap_step,
    installs_step,
    gates_step,
    reference_step,
)


def run_steps(check: Check) -> list[Outcome]:
    """Run every step in order, stopping after the first red one; return each outcome."""
    outcomes = []
    for step in STEPS:
        outcome = step(check)
        _say(f"{outcome.step}: {'green' if outcome.green else 'red'}")
        outcomes.append(outcome)
        if not outcome.green:
            break
    return outcomes


def report(outcomes: Sequence[Outcome], drift: str) -> str:
    """Return the run's Markdown: each step run, green or red, with its lines; then the findings."""
    green = all(outcome.green for outcome in outcomes)
    lines = [TITLE, "", f"**{'Green' if green else 'Red'}**", ""]
    for outcome in outcomes:
        lines.append(f"### {outcome.step}: {'green' if outcome.green else 'red'}")
        lines.extend(["", *outcome.lines, ""] if outcome.lines else [""])
    return "\n".join([*lines, drift])


def layer(check: Check, target: Target) -> Layer:
    """Return the Always-on layer as installed in the target the check reads."""
    payload = check.request.payload
    return Layer(
        installed_contribution(check.request.root, payload),
        load_cap(payload / CAP_FILE),
        whole_layer(target.texts),
        rule_file_tokens(target.texts),
    )


def _full_lock(root: Path) -> PayloadLock:
    lock = read_lock(root)
    if lock is None:
        msg = f"the target at {root} holds no {LOCK_FILE}: the Payload is not installed"
        raise RefusedError(msg)
    if lock.capture:
        msg = "the lock is a capture-only install's; the Install check holds a full install"
        raise RefusedError(msg)
    return lock


def check_target(request: CheckRequest, github: GitHub, run: ReferenceRun) -> int:
    """Run the Install check the request asks for; see the module. 0 green, 1 red, 2 refused."""
    try:
        check = Check(request, _full_lock(request.root), run)
        outcomes = run_steps(check)
        target = read_target(request.root, request.payload / "target-conventions.yml")
    except (RefusedError, LockError, ConventionsError, git.GitError) as refused:
        _say(f"refused; {refused}")
        return REFUSED
    drift = findings(target)
    _publish(request, report(outcomes, render(drift)))
    if not all(outcome.green for outcome in outcomes):
        return RED
    if request.record:
        failed = _record(
            github, install_record(check.lock.version, layer(check, target), drift), check.lock
        )
        if failed is not None:
            _say(failed)
            return RED
    return GREEN


def _record(github: GitHub, record: scoreboard.Record, lock: PayloadLock) -> str | None:
    """Write the Install record, stamped with the lock's version; return why it failed, if so."""
    try:
        scoreboard.write(github, [record], scoreboard.Stamp(lock.version, attested=True))
    except (scoreboard.ScoreboardError, GitHubError) as failed:
        return f"the Install record was not written: {failed}"
    _say(f"the Install record {record.path} is on {scoreboard.BRANCH}")
    return None


def _publish(request: CheckRequest, text: str) -> None:
    print(text)  # noqa: T201 - the program's report
    if request.report is not None:
        with request.report.open("a", encoding="utf-8", newline="\n") as summary:
            summary.write(text + "\n")


def parse_request(argv: Sequence[str]) -> CheckRequest:
    """Return the check the command line asks for; argparse exits 2 on one it cannot read."""
    parser = argparse.ArgumentParser(prog="install-check", description="Run the Install check.")
    parser.add_argument("root", type=Path, help="the target repository's root")
    parser.add_argument("--home", type=Path, help="the context's home; the root unless given")
    parser.add_argument("--base", help="the revision the lock is compared with; none re-derives")
    parser.add_argument("--harness", default=HARNESS_URL, help="the harness repository's URL")
    parser.add_argument("--report", type=Path, help="a file the report is appended to")
    parser.add_argument("--record", action="store_true", help="on green, write the Install record")
    arguments = parser.parse_args(argv)
    request = CheckRequest(arguments.root, arguments.home or arguments.root)
    return replace(
        request,
        base=arguments.base or None,
        harness=arguments.harness,
        report=arguments.report,
        record=arguments.record,
    )


def main(argv: Sequence[str], github: GitHub | None = None) -> int:
    """Run the Install check `argv` asks for; 0 green, 1 red, 2 refused."""
    request = parse_request(argv)
    return check_target(request, github or GhCli(request.root), reference_run)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
