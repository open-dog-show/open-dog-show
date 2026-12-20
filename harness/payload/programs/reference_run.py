"""The reference model run (ADR-0029, ADR-0033, ADR-0048): every mechanical step, in a scratch repo.

The installer runs it before it writes anything into a target; the Install
check is to run it again on the target (HAR-INST-01, #181). It lays the host
files that make the reference model a runnable target and the reference model
into a new scratch repository, commits them, and holds them to every mechanical
step of the pipeline at zero tokens, on the Node, npm, git and uv of the
machine it runs on, with the Stack profile's pinned tools and the harness's
own host files, never the target's `package.json` or `tsconfig.json`, whose
options HAR-GATE-TSCONFIG judges. The steps: the Context model in strict mode;
the Translation's check, so the committed Code model is what the Context model
and the Translation ledger derive; the Stack profile's pinned tools installed
in the Payload's project, unless they are already, and lent to the scratch
repository, which has no dependency of its own (ADR-0086); the Translation and
generation again, which must leave the committed tree as it was, no drift; the
generator run twice with its outputs compared; one Claim of the Gate runner
over the committed tree, every Gate green; and the Scenario ring, the type
check first, every unit test passing and none skipped, the Scenario tests
against the hand Fills and the fakes' halves of the Contract tests. The checks
that need no tool come first, so a stale model is red before anything installs.

`python -m payload.programs.reference_run <reference-model> <host>` runs it in
a temporary directory, and exits 0 when green and 1 when red. It never writes
to either source.
"""

import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import generate, git, model_check
from payload.programs.evidence.fields import (
    DEVIATIONS,
    FIELDS,
    MEMORY,
    MEMORY_ARTEFACTS,
    NONE,
    UNTOUCHED,
    WHAT_CHANGED,
    Mark,
)
from payload.programs.generator.core import NondeterministicError
from payload.programs.runner.program import ClaimRequest, claim, draw_seed, refused, summary_lines
from payload.programs.translation import program as translation
from payload.programs.typescript import profile

if TYPE_CHECKING:
    from collections.abc import Sequence

GREEN, RED = 0, 1
READMES = shutil.ignore_patterns("README.md")
# The agent's four fields of a Claim over no range: nothing changed.
HELD_FIELDS = "".join(
    f"## {heading}\n\n{text}\n\n"
    for heading, text in {
        WHAT_CHANGED: "Nothing: the reference model as committed, held over no range.",
        UNTOUCHED: NONE,
        MEMORY: "".join(f"- {artefact.name}: {Mark.UNCHANGED}\n" for artefact in MEMORY_ARTEFACTS),
        DEVIATIONS: NONE,
    }.items()
)


@dataclass(frozen=True)
class ReferenceSources:
    """What the run lays out: the reference model's folder, and the host files' folder."""

    model: Path
    host: Path


def _say(line: str) -> None:
    print(f"reference run: {line}", flush=True)  # noqa: T201 - the program's report


def assemble(sources: ReferenceSources, workspace: Path) -> None:
    """Lay the host files and the reference model into `workspace` as one committed repository."""
    shutil.copytree(sources.host, workspace, dirs_exist_ok=True, ignore=READMES)
    shutil.copytree(sources.model, workspace, dirs_exist_ok=True, ignore=READMES)
    git.init(workspace)
    git.commit_all(workspace, "The reference model as committed")


def reference_run(sources: ReferenceSources, workspace: Path) -> bool:
    """Lay the sources out in `workspace` and run every step on them; whether all were green."""
    assemble(sources, workspace)
    return (
        _strict(workspace)
        and _translated(workspace)
        and _installed(workspace)
        and _no_drift(workspace)
        and _deterministic(workspace)
        and _gates_green(workspace)
        and _ring_green(workspace)
    )


def _strict(workspace: Path) -> bool:
    _say("$ model check --strict")
    return model_check.main([str(workspace), "--strict"]) == GREEN


def _translated(workspace: Path) -> bool:
    _say("$ translation --check")
    return translation.main([str(workspace), "--check"]) == GREEN


def _no_drift(workspace: Path) -> bool:
    """Translate and generate again; the committed tree must come back byte for byte."""
    _say("$ translation, then generate")
    if translation.main([str(workspace)]) != GREEN or generate.main([str(workspace)]) != GREEN:
        return False
    drifted = git.dirty_paths(workspace)
    if drifted:
        _say(f"the Translation and generation rewrote {', '.join(drifted)}")
    return not drifted


def _deterministic(workspace: Path) -> bool:
    _say("$ generate twice")
    try:
        generate.deterministic_tree(workspace)
    except NondeterministicError as differs:
        _say(str(differs))
        return False
    return True


def _installed(workspace: Path) -> bool:
    """Install the pinned tools in the Payload's project, lend them, and commit the manifest."""
    _say("$ npm ci (the Stack profile's pinned tools, in the Payload's project)")
    installed = profile.install()
    if not installed.passed:
        _say(installed.output)
        return False
    profile.lend_tools(workspace)
    git.commit_all(workspace, "The package manifest")
    return True


def _gates_green(workspace: Path) -> bool:
    """Run one Claim of the Gate runner over the committed tree, over no range; whether green."""
    _say("$ the Gate runner over the reference model as committed")
    dirty = refused(workspace)
    if dirty:
        _say(f"the Gate runner refuses a work tree with changes: {', '.join(dirty)}")
        return False
    (workspace / FIELDS).write_text(HELD_FIELDS, encoding="utf-8", newline="\n")
    report = claim(ClaimRequest(workspace, git.head(workspace), draw_seed()))
    for line in summary_lines(report):
        _say(f"  {line}")
    return report.green


def _ring_green(workspace: Path) -> bool:
    """Type-check, then run the unit suite: some pass, none fails, skips or fails to load."""
    _say("$ tsc --noEmit")
    checked = profile.typecheck(workspace)
    if not checked.passed:
        _say(checked.output)
        return False
    _say("$ vitest run")
    counts = profile.run_tests(workspace)
    _say(
        f"{counts.passed} passed, {counts.failed} failed, {counts.skipped} skipped,"
        f" {counts.failed_files} test files failed to run"
    )
    return bool(counts.passed) and not (counts.failed or counts.skipped or counts.failed_files)


def main(argv: Sequence[str]) -> int:
    """Run the reference model at `argv[0]` on the host files at `argv[1]`; 0 green, 1 red."""
    sources = ReferenceSources(Path(argv[0]), Path(argv[1]))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
        green = reference_run(sources, Path(scratch))
    _say("green" if green else "red")
    return GREEN if green else RED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
