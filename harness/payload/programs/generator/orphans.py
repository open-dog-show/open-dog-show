"""ADR-0033's post-generation step: which Fill files a regeneration orphans, and which stay red.

After the shell is regenerated, the Stack profile type-checks the tree and runs
the Scenario ring, and the core takes each verdict as a pass or a fail
(ADR-0048); the Slice-level work is the core's. A filled region, one whose Fill
file is no longer its scaffold, fails on every Slice it serves when it does not
type-check, and on each Slice whose Scenarios fail when it serves that Slice:
every filled region serving a failing Slice is blamed, the shared ones too,
since a pass-or-fail ring cannot tell them apart (ADR-0060). A region failing a
Slice that changed since the last Translation merged to main is orphaned, and
every Slice it serves is listed for re-ticketing; one failing only unchanged
Slices is kept and reported red, for the Storm. Both stay in place and red
(ADR-0061): an open orphan holds its Translation off main until it is
re-filled. A filled Fill file whose region is gone is orphaned outright, since
nothing calls it any more, and deleted with nothing to re-fill or hold; one
still at its scaffold is dropped. `post_generation` writes nothing: the shell
deletes the gone regions' Fill files and leaves every other in place.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

import yaml

from payload.programs.generator.core import MANIFEST, scaffold_hash
from payload.programs.region_manifest import parse_region_manifest

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from payload.programs.generator.core import GeneratedTree, StackProfile
    from payload.programs.region_manifest import ManifestRegion, RegionManifest


class Cause(StrEnum):
    """Why a Fill file no longer fits the regenerated shell."""

    TYPE_CHECK = "fails the type check"
    SCENARIOS = "fails its Scenarios"
    REGION_GONE = "has no region"


@dataclass(frozen=True)
class BrokenFill:
    """A Fill file the regenerated shell no longer fits: its region, why, and its Slices."""

    region: str
    fill: str
    cause: Cause
    serves: tuple[str, ...]

    @property
    def described(self) -> str:
        """Return the Fill file as a pull request lists it: its region, why, and its Slices."""
        return f"`{self.fill}` ({self.region}) {self.cause}, serving {', '.join(self.serves)}"


@dataclass(frozen=True)
class OrphanReport:
    """The Fill files a regeneration orphans, and those it keeps red, grouped by cause.

    `dropped` lists the Fill files of gone regions still at their scaffold:
    deleted, with nothing to re-ticket.
    """

    orphaned: tuple[BrokenFill, ...] = ()
    kept_red: tuple[BrokenFill, ...] = ()
    dropped: tuple[str, ...] = ()

    @property
    def open(self) -> tuple[BrokenFill, ...]:
        """The orphans left in place, red: every one but a gone region's, which is deleted."""
        return tuple(b for b in self.orphaned if b.cause is not Cause.REGION_GONE)

    @property
    def gone(self) -> tuple[BrokenFill, ...]:
        """The orphans whose region is gone: deleted, with nothing to re-fill or hold."""
        return tuple(b for b in self.orphaned if b.cause is Cause.REGION_GONE)

    @property
    def retickets(self) -> tuple[str, ...]:
        """Every Slice an open orphan serves, each once, sorted: each gets a re-fill ticket."""
        return tuple(sorted({s for broken in self.open for s in broken.serves}))


@dataclass(frozen=True)
class WorkTree:
    """What the step reads at the context's home besides the generated tree.

    `fills` holds every Fill file present, by path, of the new regions and of
    the `previous` manifest's; `changed` names the Slices whose file changed
    since the last Translation merged to main.
    """

    fills: Mapping[str, bytes]
    changed: frozenset[str]
    previous: RegionManifest | None


class UnattributedTypeCheckError(Exception):
    """The tree fails the type check, yet every filled region passes it alone; names them."""


@dataclass(frozen=True)
class _Failure:
    """A filled region, and the Slices it fails."""

    region: ManifestRegion
    slices: frozenset[str]


def post_generation(tree: GeneratedTree, work: WorkTree, profile: StackProfile) -> OrphanReport:
    """Return which Fill files the regenerated `tree` orphans and which it keeps red.

    The whole tree is type-checked first, and each filled region alone, with
    every other at its scaffold, only when that fails: a Fill file imports its
    types from the generated file it fills (CONTEXT.md), so a Fill that fails
    alone is the one the shell no longer fits. The ring then runs with every Fill
    file the type check judged back at its scaffold, since the test runner does
    not type-check and such a Fill would fail the Slices it shares with others,
    and it judges the regions the type check passed. With no filled region, no
    tool runs.

    Raises:
        UnattributedTypeCheckError: the tree fails the type check with no
            filled region failing it alone.
    """
    regions = parse_region_manifest(yaml.safe_load(tree.generated[MANIFEST])).regions
    gone = _gone(regions, work)
    filled = {r: work.fills[r.fill] for r in regions if _is_filled(r, tree, work)}
    if not filled:
        return gone
    compiled = _judge(_not_compiling(tree, filled, profile), Cause.TYPE_CHECK, work.changed)
    judged = {broken.fill for broken in (*compiled.orphaned, *compiled.kept_red)}
    in_place = {region: fill for region, fill in filled.items() if region.fill not in judged}
    failing = _failing_scenarios(tree, in_place, profile) if in_place else ()
    ringed = _judge(failing, Cause.SCENARIOS, work.changed)
    return OrphanReport(
        orphaned=(*gone.orphaned, *compiled.orphaned, *ringed.orphaned),
        kept_red=(*compiled.kept_red, *ringed.kept_red),
        dropped=gone.dropped,
    )


def _gone(regions: Iterable[ManifestRegion], work: WorkTree) -> OrphanReport:
    """Orphan each filled Fill file of a region the new manifest no longer has; drop the rest."""
    fills = {region.fill for region in regions}
    old = work.previous.regions if work.previous else ()
    present = [r for r in old if r.fill not in fills and r.fill in work.fills]
    unfilled = [r for r in present if scaffold_hash(work.fills[r.fill]) == r.scaffold_hash]
    return OrphanReport(
        orphaned=tuple(
            BrokenFill(r.name, r.fill, Cause.REGION_GONE, r.serves)
            for r in present
            if r not in unfilled
        ),
        dropped=tuple(r.fill for r in unfilled),
    )


def _is_filled(region: ManifestRegion, tree: GeneratedTree, work: WorkTree) -> bool:
    fill = work.fills.get(region.fill)
    return fill is not None and scaffold_hash(fill) != scaffold_hash(tree.scaffolds[region.fill])


def _with_fills(tree: GeneratedTree, fills: Mapping[ManifestRegion, bytes]) -> dict[str, bytes]:
    """Return the generated files with every region at its scaffold but those in `fills`."""
    return {**tree.generated, **tree.scaffolds, **{r.fill: fill for r, fill in fills.items()}}


def _not_compiling(
    tree: GeneratedTree, filled: Mapping[ManifestRegion, bytes], profile: StackProfile
) -> tuple[_Failure, ...]:
    """Return each filled region that fails the type check alone, failing every Slice it serves."""
    if profile.type_checks(_with_fills(tree, filled)):
        return ()
    failures = tuple(
        _Failure(region, frozenset(region.serves))
        for region, fill in filled.items()
        if not profile.type_checks(_with_fills(tree, {region: fill}))
    )
    if not failures:
        names = ", ".join(region.fill for region in filled)
        msg = f"the tree fails the type check, yet each of {names} passes it alone"
        raise UnattributedTypeCheckError(msg)
    return failures


def _failing_scenarios(
    tree: GeneratedTree, in_place: Mapping[ManifestRegion, bytes], profile: StackProfile
) -> tuple[_Failure, ...]:
    """Return each region in place that serves a Slice whose Scenarios fail, with those Slices."""
    failing = profile.failing_tests(_with_fills(tree, in_place), sorted(tree.tests))
    slices = frozenset(tree.tests[test] for test in failing)
    failures = (_Failure(region, slices.intersection(region.serves)) for region in in_place)
    return tuple(failure for failure in failures if failure.slices)


def _judge(failures: Iterable[_Failure], cause: Cause, changed: frozenset[str]) -> OrphanReport:
    """Orphan each region failing a changed Slice; keep the rest red, every one with its Slices."""
    orphaned: list[BrokenFill] = []
    kept_red: list[BrokenFill] = []
    for failure in failures:
        region = failure.region
        broken = BrokenFill(region.name, region.fill, cause, region.serves)
        (orphaned if failure.slices & changed else kept_red).append(broken)
    return OrphanReport(tuple(orphaned), tuple(kept_red))
