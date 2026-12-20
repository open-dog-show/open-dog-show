"""What the Scenario-ring Gates read (ADR-0020, ADR-0021): the Scenario test files and their run.

A context's Scenario tests are the generated files the Region manifest lists
that its Stack profile names Scenario tests, so a hand-written test, an Inner
test among them, is never one. HAR-GATE-SCEN and HAR-GATE-TESTCOUNT each run
the unit suite, shuffled by the Claim's seed, so both run it in one order;
HAR-GATE-COVER runs the Scenario tests alone, with coverage. A home with no
Region manifest is a Legacy context, which has no Scenario ring.

A Slice's Scenario tests skip while a region serving it is still its scaffold,
which is how a Slice not yet filled lands without a red suite (ADR-0033). A
Slice a never-filled region holds, one whose Fill file is its scaffold at the
Diff's base and at its tip, is another ticket's: its skip and its short count
are no hit (`never_filled`). A Fill file the Diff put back at its scaffold
holds nothing, so that skip stays a hit (ADR-0074). Nor does a never-filled
region hold a Slice the pull request's Slice ticket names, the Diff's
`ticket_slices`: that Slice is the pull request's own, so a Slice PR whose
own Slice's tests still skip is red.
"""

from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.files import read_bytes
from payload.programs.generator.core import MANIFEST, scaffold_hash
from payload.programs.region_manifest import load_region_manifest
from payload.programs.target_config import Stack, load_target_config
from payload.programs.typescript import profile

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from payload.programs.gates.gate import Diff
    from payload.programs.region_manifest import ManifestRegion
    from payload.programs.suite_report import FileResult, UncoveredBranch


def scenario_tests(home: Path) -> tuple[str, ...]:
    """Return every generated Scenario test file at the home, sorted; none in a Legacy context."""
    if not (home / MANIFEST).is_file():
        return ()
    generated = load_region_manifest(home).generated
    match load_target_config(home).stack:
        case Stack.TYPESCRIPT:
            return tuple(sorted(path for path in generated if profile.is_scenario_test(path)))


def never_filled(diff: Diff) -> frozenset[str]:
    """Return every Slice a region holds at its scaffold at both the Diff's base and its tip.

    A Slice the Diff's tickets name is never held. Outside a repository, or
    from a base git cannot resolve, no region's past is known, so none is
    held; a Legacy context has no region.
    """
    home = diff.home
    if not (home / MANIFEST).is_file() or git.toplevel(home) is None:
        return frozenset()
    if not git.resolves(home, diff.base):
        return frozenset()
    regions = load_region_manifest(home).regions
    held = (s for region in regions if _never_filled(diff, region) for s in region.serves)
    return frozenset(held) - diff.ticket_slices


def _never_filled(diff: Diff, region: ManifestRegion) -> bool:
    """Whether the region's Fill file is its scaffold at the tip, and was its scaffold or none."""
    tip = read_bytes(diff.home / region.fill)
    if tip is None or scaffold_hash(tip) != region.scaffold_hash:
        return False
    base = git.show_optional(diff.home, diff.base, region.fill)
    return base is None or scaffold_hash(base) == region.scaffold_hash


def run_unit_tests(home: Path, seed: int | None) -> tuple[FileResult, ...]:
    """Run the unit suite at `home` on its Stack profile, shuffled by `seed` if any."""
    match load_target_config(home).stack:
        case Stack.TYPESCRIPT:
            return profile.run_unit_tests(home, seed)


def uncovered_branches(
    home: Path, tests: Sequence[str], sources: Sequence[str]
) -> tuple[UncoveredBranch, ...]:
    """Run the test files `tests` at `home` on its Stack profile; return each arm left unrun."""
    match load_target_config(home).stack:
        case Stack.TYPESCRIPT:
            return profile.uncovered_branches(home, tests, sources)
