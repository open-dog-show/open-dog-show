"""The pre-push hook's program (ADR-0032, ADR-0046): the fast subset over the pushed commit.

Run as `python -m payload.programs.runner.pre_push <context-home> [--base <revision>]`
by the Payload's `hooks/pre-push`, which git runs before a push and whose
failure blocks it. The fast subset is the Stack profile's one step, the
formatter over the files the Diff changed, which no Gate twins in CI yet,
then every Gate the judgement set marks for the pre-push hook: the read-only,
ledger and Fill-file Gates, exhaustiveness, the type check, and the
module-state, dependency, cross-context and safeties Gates, whose pinned
ESLint and syntax checks are the linter. The Diff runs from the base's
merge base with the checked-out commit, which is what a push of the
checked-out branch sends, the base
defaulting as the Gate runner's does; the Suppression list at that base
splits the Gates' hits, as in a Claim. At a Legacy home the Gates are those
a Legacy Claim runs, scoped to the Diff as a Claim's are (`claim.py`).

It runs on a Slice branch cut from main alone (ADR-0074). A Translation or
regeneration branch is pushed by a program, and a Translation branch is pushed
red while an orphan is open (ADR-0061); a re-fill, a Slice branch cut from a
Translation branch, is judged against that branch's open orphans, which only
a generation can name, too slow for a hook. On each of these nothing runs and
the push goes: CI's gate job judges it.

It holds the committed tree, as a Claim does: a work tree with a change git
does not ignore is refused, since the Gates would read what the push does not
send. It is no Claim: nothing is logged and no report is written, so the
counts are untouched. The hook is the Gates' local twin; `git push
--no-verify` skips it, and CI's gate job, which runs the whole set, is the
guarantee. The program prints each step's and each Gate's result and every
failing tail, and exits 0 when all pass, 1 when one fails and 2 on a refused
tree; git blocks the push on anything but 0. Before the formatter it installs
the pinned tools into the Payload's project once, on a clone that has none.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git, suppression_list
from payload.programs.evidence.report import Outcome, last_lines
from payload.programs.gates.gate import Diff, Stage, runs_at
from payload.programs.gates.gate_set import GATES
from payload.programs.judgement_set.model import ContextKind
from payload.programs.pull_request_kind import PullRequestKind, is_translation_branch, kind_of
from payload.programs.region_manifest import context_kind
from payload.programs.runner.claim import run_gates, scoped_to
from payload.programs.runner.program import default_base, refused, row_lines
from payload.programs.target_config import Stack, load_target_config
from payload.programs.typescript import profile

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from payload.programs.evidence.report import GateRow
    from payload.programs.gates.gate import Gate

PASSED, BLOCKED, REFUSED = 0, 1, 2


@dataclass(frozen=True)
class Step:
    """One of the Stack profile's commands in the fast subset: its name and its run over a Diff."""

    name: str
    run: Callable[[Diff], profile.ToolRun]


@dataclass(frozen=True)
class StepRow:
    """One step's result: whether it passed, and the tail of what its tool printed."""

    name: str
    passed: bool
    tail: tuple[str, ...]


@dataclass(frozen=True)
class FastSubset:
    """What the hook runs over a Diff: the Stack profile's steps, then the Gates marked for it."""

    steps: Sequence[Step]
    gates: Sequence[Gate]


def fast_gates(gates: Sequence[Gate], home: ContextKind = ContextKind.STORMED) -> tuple[Gate, ...]:
    """Return every Gate the judgement set marks for the pre-push hook at a home of a kind.

    At a Legacy home only those whose row names Legacy or both, as a Claim's
    (`gate.runs_at`); in the set's order.
    """
    return tuple(gate for gate in gates if Stage.PRE_PUSH in gate.stages and runs_at(gate, home))


def stack_steps(home: Path) -> tuple[Step, ...]:
    """Return the steps of the Stack profile the home's config names: its tools, then its format.

    The first installs the pinned tools into the Payload's project, which a
    clone has not yet; once they are, it leaves them as they are (ADR-0086).
    """
    match load_target_config(home).stack:
        case Stack.TYPESCRIPT:
            return (Step("pinned tools", _typescript_tools), Step("format", _typescript_format))


def _typescript_tools(_diff: Diff) -> profile.ToolRun:
    """Install the Stack profile's pinned tools in the Payload's project, unless they are."""
    return profile.install()


def _typescript_format(diff: Diff) -> profile.ToolRun:
    """Check the formatting of every TypeScript file the Diff's range adds or edits."""
    changed = set(git.changed_paths(diff.home, diff.base, diff.tip))
    kept = changed - set(git.deleted_paths(diff.home, diff.base, diff.tip))
    return profile.format_check(diff.home, sorted(p for p in kept if profile.format_checked(p)))


def run_step(step: Step, diff: Diff) -> StepRow:
    """Run one step over the Diff; a tool that cannot run fails the step with why."""
    try:
        ran = step.run(diff)
    except profile.ToolError as error:
        return StepRow(step.name, passed=False, tail=(str(error),))
    return StepRow(step.name, ran.passed, () if ran.passed else last_lines(ran.output.splitlines()))


def diff_at(home: Path, base: str) -> Diff:
    """Return the Diff from the base's merge base with the checked-out commit to that commit."""
    tip = git.head(home)
    return Diff(home, git.merge_base(home, base, tip), tip)


def check(diff: Diff, subset: FastSubset) -> tuple[tuple[StepRow, ...], tuple[GateRow, ...]]:
    """Run every step, then every Gate, over the Diff; each runs whatever another found."""
    steps = tuple(run_step(step, diff) for step in subset.steps)
    suppression = suppression_list.read_at(diff.home, diff.base)
    return steps, run_gates(scoped_to(diff, subset.gates), diff, suppression)


def passed(steps: Sequence[StepRow], rows: Sequence[GateRow]) -> bool:
    """Whether the push may go: every step passed, and every Gate."""
    gates = all(row.outcome is Outcome.PASSED for row in rows)
    return gates and all(step.passed for step in steps)


def step_lines(steps: Sequence[StepRow]) -> list[str]:
    """Return each step's result, then each failing step's tail."""
    lines = [f"$ {step.name}: {'passed' if step.passed else 'failed'}" for step in steps]
    for step in steps:
        if not step.passed:
            lines += [f"{step.name}: failed", *(f"  {line}" for line in step.tail)]
    return lines


def parse_arguments(argv: Sequence[str]) -> tuple[Path, str]:
    """Return the home and the base the command line names."""
    parser = argparse.ArgumentParser(prog="pre-push", description="Run the fast subset.")
    parser.add_argument("home", type=Path, help="the context's home")
    parser.add_argument(
        "--base", help="the revision the diff runs from; origin/main if fetched, else main"
    )
    arguments = parser.parse_args(argv)
    return arguments.home, arguments.base or default_base(arguments.home)


def left_to_ci(home: Path, base: str) -> str | None:
    """Return why the hook runs nothing on this branch; None on a Slice branch cut from main."""
    kind = kind_of(git.branch(home))
    if kind is not PullRequestKind.SLICE:
        return f"a {kind}'s branch"
    if is_translation_branch(base):
        return f"a re-fill of {base.removeprefix(git.REMOTE)}"
    return None


def main(argv: Sequence[str], subset: FastSubset | None = None) -> int:
    """Run the fast subset at the home `argv` names; 0 to push, 1 blocked, 2 refused."""
    home, base = parse_arguments(argv)
    dirty = refused(home)
    if dirty:
        print("pre-push: refused; the push sends commits, so commit or drop:")  # noqa: T201 - the hook's report
        print("\n".join(f"  {path}" for path in dirty))  # noqa: T201 - the hook's report
        return REFUSED
    skipped = left_to_ci(home, base)
    if skipped is not None:
        print(f"pre-push: nothing runs here; CI's gate job judges {skipped}")  # noqa: T201 - the hook's report
        return PASSED
    chosen = subset or FastSubset(stack_steps(home), fast_gates(GATES, context_kind(home)))
    steps, rows = check(diff_at(home, base), chosen)
    print("\n".join([*step_lines(steps), *row_lines(rows)]))  # noqa: T201 - the hook's report
    if passed(steps, rows):
        print("pre-push: the fast subset passes")  # noqa: T201 - the hook's report
        return PASSED
    print("pre-push: blocked; fix what failed, commit, and push again")  # noqa: T201 - the hook's report
    return BLOCKED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
