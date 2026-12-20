"""The Mutation signal, HAR-SIG-MUTANT (ADR-0023, ADR-0030, ADR-0033): mutants in Fill files.

Coverage shows a Fill's line ran, not that any test would notice it change.
The signal is incremental within a Slice: it runs the Stack profile's
mutation tool over the lines the Diff adds or edits in Fill files, "targeting
lines that are changed and covered" as Google does (ADR-0072), so another
Slice's lines in a shared Fill are not judged again; generated code never,
with its default operators less those the Suppression list rules out, and
only the killing set runs against each mutant: every generated test of the
context's unit suite, its Scenario tests and its Contract tests' fake halves,
never a test the agent wrote. Every mutant on a covered line counts, the
others are passed over: a line no generated test runs, since its mutants
"would inevitably survive because the code is not tested"; a mutant the tool
could not compile or run; a single mutant the list names. A covered line is
then reported once (ADR-0072): by its smallest Survivor when any of its
mutants survives, the least code changed, else by its smallest mutant, the
line killed. The tool runs every mutant anyway, so the choice is made after
the run: one mutant chosen before it would hide a line where one mutant dies
and another lives, as a boundary operator's often does.

A Survivor, a mutant no generated test kills, reported for its line, is a
candidate for the disposition class: a missing Scenario, a Stop that returns the Slice to its
Storm; speculative code, deleted; or an equivalent mutant, suppressed by a
single-mutant entry. There is no threshold: the job is green with any number
of Survivors, and the closure Gate waits on their Dispositions.
Each is a hit on its Fill file carrying the mutated lines as its hunk, beside
the mutant whole, by its region, operator and text, which a single-mutant
entry keys, and the Slices the region serves, whose Rules and Scenarios the
disposition class reads. A Legacy context has no Fill file, and the signal
plants nothing.
"""

from collections import defaultdict
from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.gates.fill_files import fill_files
from payload.programs.gates.hit import Rule
from payload.programs.gates.hunk import Span, read_hunk
from payload.programs.generator.core import MANIFEST
from payload.programs.mutation_tool import MutantStatus, MutationScope
from payload.programs.region_manifest import load_region_manifest
from payload.programs.target_config import Stack, load_target_config
from payload.programs.typescript import profile

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence
    from pathlib import Path

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.mutation_tool import Mutant
    from payload.programs.region_manifest import ManifestRegion
    from payload.programs.suppression_list import SuppressionList

ROW = "HAR-SIG-MUTANT"
SURVIVOR = Rule(ROW, "survivor", ROW)
RULES = (SURVIVOR,)
# The characters of a mutant's text a Survivor's reason shows; its hunk and its mutant hold
# the text whole.
REASON_TEXT_LIMIT = 60
# What a run ended in when the tool judged the mutant with the tests; any other is unrunnable.
RUNNABLE = frozenset({MutantStatus.KILLED, MutantStatus.TIMED_OUT, MutantStatus.SURVIVED})
KILLS = frozenset({MutantStatus.KILLED, MutantStatus.TIMED_OUT})

type MutantKey = tuple[str, str, str]
"""A single mutant as the Suppression list names it: its Fill file, its operator, its text."""


@dataclass(frozen=True)
class Planting:
    """The mutant each covered line is reported by, and how many counted or were passed over.

    `lines` holds, per covered line in file and line order, its smallest
    Survivor, or its smallest mutant when every one was killed. `counted`
    counts the mutants on covered lines the tool could run and no single-mutant
    entry names, `timed_out` those of them a test run timed out on, each a kill;
    the rest count those passed over. With the tool's coverage analysis off,
    every one was given to the tool: a mutant is passed over after the run.
    """

    lines: tuple[Mutant, ...] = ()
    counted: int = 0
    timed_out: int = 0
    uncovered: int = 0
    unrunnable: int = 0
    suppressed: int = 0


@dataclass(frozen=True)
class Survivor:
    """A Survivor as the disposition class reads it: its hit, and its region and mutant whole.

    `region` names the Filled region a single-mutant entry keys it by.
    """

    hit: Hit
    region: str
    mutant: Mutant


@dataclass(frozen=True)
class MutationRun:
    """One run of the signal: how many Fill files it mutated, its planting and its Survivors."""

    fills: int
    planting: Planting
    survivors: tuple[Survivor, ...]

    @property
    def killed(self) -> int:
        """Return how many covered lines the generated tests killed every mutant of."""
        return sum(1 for mutant in self.planting.lines if mutant.status in KILLS)

    @property
    def survived(self) -> int:
        """Return how many covered lines a mutant survived on: one Survivor each."""
        return len(self.survivors)


NOTHING_MUTATED = MutationRun(0, Planting(), ())


def mutant_key(mutant: Mutant) -> MutantKey:
    """Return the mutant as a single-mutant entry names it: file, operator, the text it replaced."""
    return (mutant.path, mutant.operator, mutant.original)


def _choice(mutant: Mutant) -> tuple[int, int, str, str]:
    """Order a line's mutants: the least text replaced, then by column, operator and replacement."""
    return (len(mutant.original), mutant.column, mutant.operator, mutant.replacement)


def plant(
    mutants: Iterable[Mutant],
    covered: Mapping[str, frozenset[int]],
    unplanted: frozenset[MutantKey],
) -> Planting:
    """Return each covered line's reporting mutant, of those the tool ran and none names.

    A mutant is on the line it starts on; `covered` holds each file's lines a
    generated test ran, and `unplanted` the single mutants the list names.
    """
    found = list(mutants)
    on_covered = [m for m in found if m.span.first in covered.get(m.path, frozenset())]
    runnable = [m for m in on_covered if m.status in RUNNABLE]
    kept = [m for m in runnable if mutant_key(m) not in unplanted]
    by_line: dict[tuple[str, int], list[Mutant]] = defaultdict(list)
    for mutant in kept:
        by_line[(mutant.path, mutant.span.first)].append(mutant)
    return Planting(
        tuple(_reporting(by_line[line]) for line in sorted(by_line)),
        counted=len(kept),
        timed_out=sum(1 for m in kept if m.status is MutantStatus.TIMED_OUT),
        uncovered=len(found) - len(on_covered),
        unrunnable=len(on_covered) - len(runnable),
        suppressed=len(runnable) - len(kept),
    )


def _reporting(line: Sequence[Mutant]) -> Mutant:
    """Return the mutant a line is reported by: its smallest Survivor, else its smallest."""
    survivors = [mutant for mutant in line if mutant.status is MutantStatus.SURVIVED]
    return min(survivors or line, key=_choice)


def suppressed_keys(
    suppression: SuppressionList, regions: Sequence[ManifestRegion]
) -> frozenset[MutantKey]:
    """Return each single mutant the list names, by its region's Fill file; none if it is gone."""
    return frozenset(
        (region.fill, entry.operator, entry.mutated)
        for entry in suppression.mutants
        for region in regions
        if region.name == entry.region
    )


def excluded_operators(suppression: SuppressionList) -> tuple[str, ...]:
    """Return every operator the list rules unproductive, sorted: the run leaves them out."""
    return tuple(sorted({entry.operator for entry in suppression.operators}))


def _shown(text: str) -> str:
    """Return a mutant's text on one line, cut short at `REASON_TEXT_LIMIT` characters."""
    flat = " ".join(text.split())
    return flat if len(flat) <= REASON_TEXT_LIMIT else f"{flat[:REASON_TEXT_LIMIT]}…"


def _where(region: ManifestRegion | None) -> str:
    if region is None:
        return "the Fill file"
    return f"the region {region.name!r}, serving {', '.join(region.serves)}"


def judge(
    lines: Iterable[Mutant], fills: Mapping[str, str], regions: Mapping[str, ManifestRegion]
) -> list[Survivor]:
    """Return a Survivor per line reported by a mutant no generated test killed, with its lines.

    `fills` holds each Fill file's text by its path, `regions` each one's region.
    """
    return [
        _survivor(mutant, fills[mutant.path], regions.get(mutant.path))
        for mutant in lines
        if mutant.status is MutantStatus.SURVIVED
    ]


def _survivor(mutant: Mutant, text: str, region: ManifestRegion | None) -> Survivor:
    """Return the Survivor a mutant is, its hunk read from its Fill file's `text`."""
    hit = SURVIVOR.hit(
        mutant.path,
        f"line {mutant.span.first}: {mutant.operator} turns `{_shown(mutant.original)}` "
        f"into `{_shown(mutant.replacement)}` in {_where(region)}, "
        "and every generated test still passes: a missing Scenario, a Stop; "
        "speculative code, to delete; or an equivalent mutant, to suppress",
        read_hunk(text, mutant.span),
    )
    return Survivor(hit, region.name if region is not None else "", mutant)


def killing_set(home: Path) -> tuple[str, ...]:
    """Return every generated unit test file the home holds, sorted: the only tests that kill.

    A home with no Region manifest is a Legacy context, which has none.
    """
    if not (home / MANIFEST).is_file():
        return ()
    generated = load_region_manifest(home).generated
    match load_target_config(home).stack:
        case Stack.TYPESCRIPT:
            tests = (path for path in generated if profile.is_unit_test(path))
    return tuple(sorted(path for path in tests if (home / path).is_file()))


def covered_lines(
    home: Path, tests: Sequence[str], sources: Sequence[str]
) -> dict[str, frozenset[int]]:
    """Run the test files `tests` at `home` on its Stack profile; return each line they ran."""
    match load_target_config(home).stack:
        case Stack.TYPESCRIPT:
            return profile.covered_lines(home, tests, sources)


def mutants(home: Path, scope: MutationScope) -> tuple[Mutant, ...]:
    """Run the home's Stack profile's mutation tool over `scope`; return every mutant it ran."""
    match load_target_config(home).stack:
        case Stack.TYPESCRIPT:
            return profile.mutants(home, scope)


def changed_fills(diff: Diff) -> tuple[dict[str, str], tuple[tuple[str, Span], ...]]:
    """Return each Fill file the Diff's range adds or edits lines in, and those lines.

    The files come by path with their text; the lines as runs, by file and in order.
    """
    changed = git.changed_lines(diff.home, diff.base, diff.tip)
    fills = {fill.path: fill.text for fill in fill_files(diff.home) if fill.path in changed}
    lines = tuple(
        (path, Span(first, last)) for path in sorted(fills) for first, last in changed[path]
    )
    return fills, lines


def signal(
    *,
    cover: Callable[[Path, Sequence[str], Sequence[str]], Mapping[str, frozenset[int]]] = (
        covered_lines
    ),
    mutate: Callable[[Path, MutationScope], Sequence[Mutant]] = mutants,
) -> Callable[[Diff, SuppressionList], MutationRun]:
    """Return the signal's run over the lines a Diff changes in Fill files, under the list.

    It reads the work tree at the Diff's home. `cover` runs the given test
    files at a home and returns each line of the given sources they ran;
    `mutate` runs the mutation tool over a scope and returns every mutant with
    how its run ended.
    """

    def run(diff: Diff, suppression: SuppressionList) -> MutationRun:
        fills, lines = changed_fills(diff)
        if not fills:
            return NOTHING_MUTATED
        regions = load_region_manifest(diff.home).regions
        tests = killing_set(diff.home)
        sources = tuple(sorted(fills))
        covered = cover(diff.home, tests, sources)
        scope = MutationScope(lines, tests, excluded_operators(suppression))
        planting = plant(mutate(diff.home, scope), covered, suppressed_keys(suppression, regions))
        by_fill = {region.fill: region for region in regions}
        return MutationRun(len(fills), planting, tuple(judge(planting.lines, fills, by_fill)))

    return run


SIGNAL = signal()
