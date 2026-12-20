"""A re-fill's allowance (ADR-0061, ADR-0074): the reds an open orphan of its Translation explains.

A Slice PR into a Translation branch re-fills an orphan the Translation left
red. While the branch's other orphans stay open, its suite is red, so the
re-fill's Claim reads the open orphans as the generator on the Translation
branch reports them: the post-generation step over the tree at the Diff's
base, a tip that branch had, never the PR's own tree, so a filler cannot widen
the list (`base_orphans`). Which Slice a red names, and which Fill files the
PR changed, are read from the PR's tree, whose Region manifest and Context
model the read-only Gate keeps as the base has them. Its changed Slices are
those changed since the last Translation merged to main, as the generate
program's `--since` reads them.
An orphan the PR changes is the PR's to make green and is allowed nothing, and
so is every Slice a Fill file the PR changes serves: a failing Slice blames
every Fill serving it (ADR-0060). A red that an orphan the PR leaves as it is
explains does not block and appears on the Evidence report: a Scenario test,
or a short count, of a Slice it serves and no Fill the PR changes serves, and
a type error in its own Fill file. Any other red blocks. Two re-fills of a
shared Fill file therefore land in order, the Slice they share first, or
together (ADR-0074).
"""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.context_model import DIRECTORY as CONTEXT_MODEL
from payload.programs.context_model import load_context_model
from payload.programs.gates import scenario_count, scenarios, type_check
from payload.programs.generate import judged_at, last_translation, stack_for
from payload.programs.generator.core import MANIFEST
from payload.programs.region_manifest import load_region_manifest
from payload.programs.revision_tree import tree_at
from payload.programs.target_config import load_target_config

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
    from pathlib import Path

    from payload.programs.evidence.report import GateRow
    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.generator.orphans import BrokenFill, OrphanReport

type Judge = Callable[[Path, Path, frozenset[str]], tuple[OrphanReport, Mapping[str, str]]]
"""What judges a tree read at a root on the tools at another, with the Slices changed in it."""


@dataclass(frozen=True)
class BaseOrphans:
    """What the generator reports of the tree at a re-fill's base: its open orphans, its tests.

    `tests` names the Slice of each Scenario test file, by its path.
    """

    open: tuple[BrokenFill, ...]
    tests: Mapping[str, str]


@dataclass(frozen=True)
class Allowance:
    """The open orphans a re-fill leaves as they are, its own Slices, how a red names its Slice.

    `own` names every Slice a Fill file the re-fill changes serves; `tests`
    names the Slice of each Scenario test file, `sources` of each Slice file in
    the Context model, by its path.
    """

    orphans: tuple[BrokenFill, ...]
    own: frozenset[str]
    tests: Mapping[str, str]
    sources: Mapping[str, str]

    @property
    def slices(self) -> frozenset[str]:
        """Return every Slice an orphan the re-fill leaves as it is serves, and none of its own."""
        served = frozenset(s for orphan in self.orphans for s in orphan.serves)
        return served - self.own

    def allows(self, hit: Hit) -> bool:
        """Whether an open orphan the re-fill leaves as it is explains the hit."""
        if hit.carrier == type_check.ROW:
            return hit.path in {orphan.fill for orphan in self.orphans}
        if hit.carrier == scenarios.ROW:
            return self.tests.get(hit.path) in self.slices
        if hit.carrier == scenario_count.ROW:
            return self.sources.get(hit.path) in self.slices
        return False


def allowance(
    base: BaseOrphans, changed: Mapping[str, Collection[str]], sources: Mapping[str, str]
) -> Allowance:
    """Return the allowance of a re-fill that changes the Fill files `changed`, by their Slices."""
    untouched = tuple(orphan for orphan in base.open if orphan.fill not in changed)
    own = frozenset(s for slices in changed.values() for s in slices)
    return Allowance(untouched, own, base.tests, sources)


def allowed(rows: Sequence[GateRow], given: Allowance) -> tuple[GateRow, ...]:
    """Return each row with the hits `given` allows moved out of its hits into its allowed."""
    split = []
    for row in rows:
        kept = tuple(hit for hit in row.hits if not given.allows(hit))
        moved = tuple(hit for hit in row.hits if given.allows(hit))
        split.append(replace(row, hits=kept, allowed=(*row.allowed, *moved)))
    return tuple(split)


def orphan_lines(orphans: Iterable[BrokenFill]) -> tuple[str, ...]:
    """Return a report line per open orphan: its Fill file, why, and the Slices it serves."""
    return tuple(orphan.described for orphan in orphans)


def slice_sources(home: Path) -> dict[str, str]:
    """Return the Slice of each Slice file in the Context model at `home`, by its path."""
    return {f"{CONTEXT_MODEL}/{s.source}": s.name for s in load_context_model(home).slices}


def judged_on_tools(
    root: Path, tools: Path, changed: frozenset[str]
) -> tuple[OrphanReport, Mapping[str, str]]:
    """Judge the tree at `root` on the Stack profile its config names, installed at `tools`."""
    return judged_at(root, stack_for(load_target_config(root), tools), changed)


def base_orphans(home: Path, revision: str, judge: Judge = judged_on_tools) -> BaseOrphans:
    """Return the open orphans the generate program reports of the tree at `revision`.

    The tree is read from git into a scratch folder and judged by `judge` on
    the tools installed at `home`; nothing at `home` is written. With no
    Translation on main before it, no Slice is changed, and no orphan can be open.
    """
    since = last_translation(home, revision)
    with tree_at(home, revision) as root:
        if not (root / MANIFEST).is_file():
            return BaseOrphans((), {})
        moved = set(git.changed_paths(home, since, revision)) if since else set()
        changed = frozenset(s for path, s in slice_sources(root).items() if path in moved)
        report, tests = judge(root, home, changed)
    return BaseOrphans(report.open, tests)


def refill_allowance(
    diff: Diff, judge: Judge = judged_on_tools
) -> tuple[Allowance, tuple[str, ...]]:
    """Return a re-fill Diff's allowance, and a line per open orphan at its base.

    `judge` judges the tree at the base, by default on the Stack profile's pinned tools.

    Raises:
        UnattributedTypeCheckError: the base fails the type check with no Fill to blame.
        ToolError: a tool of the Stack profile could not run.
    """
    found = base_orphans(diff.home, diff.base, judge)
    if not found.open:
        return Allowance((), frozenset(), {}, {}), ()
    fills = _fills(diff.home)
    moved = git.changed_paths(diff.home, diff.base, diff.tip)
    changed = {path: fills[path] for path in moved if path in fills}
    return allowance(found, changed, slice_sources(diff.home)), orphan_lines(found.open)


def _fills(home: Path) -> dict[str, tuple[str, ...]]:
    """Return every Fill file the Region manifest at `home` lists, with the Slices it serves."""
    if not (home / MANIFEST).is_file():
        return {}
    return {region.fill: region.serves for region in load_region_manifest(home).regions}
