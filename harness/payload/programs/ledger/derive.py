"""Derive one Slice's trust ledger entry (ADR-0035) from values, deciding nothing else.

Each Scenario links to the test its Slice, Rule and Scenario title, each Rule to
where it holds (`homes.py`), and each actor to its check; the Slice's Fill
files and generated files are listed as the Region manifest and the file plan
give them. Every link the derivation cannot make is listed as unresolved.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.context_model import RuleCategory
from payload.programs.ledger.entry import Entry, Gap, RuleTrace, ScenarioTrace, Unresolved
from payload.programs.ledger.homes import Resolver
from payload.programs.scenario_names import scenario_titles

if TYPE_CHECKING:
    from collections.abc import Collection

    from payload.programs.context_model import Rule, Slice
    from payload.programs.ledger.entry import NamedTest
    from payload.programs.ledger.homes import Reading, RuleHomes, SliceFiles
    from payload.programs.region_manifest import ManifestRegion


@dataclass(frozen=True)
class SliceTree:
    """What the committed tree holds for one Slice, read by the ledger program's shell.

    `files.regions` are the regions that serve the Slice, each listed as one of its Fills.
    """

    slice: Slice
    tests: tuple[NamedTest, ...]
    generated: tuple[str, ...]
    files: SliceFiles
    reading: Reading


def derive(tree: SliceTree) -> Entry:
    """Return the Slice's entry, every link it cannot make listed as unresolved."""
    resolver = Resolver(tree.reading, tree.files, tree.slice.name)
    rules: list[RuleTrace] = []
    rule_gaps: list[Unresolved] = []
    for rule in tree.slice.rules:
        held = resolver.rule(rule)
        rules.append(_rule(tree, rule, held.value))
        rule_gaps.extend(held.gaps)
    actors = resolver.actor_checks()
    saves = resolver.conditional_save()
    regions = tree.files.regions
    return Entry(
        slice=tree.slice.name,
        rules=tuple(rules),
        fills=regions,
        generated=tree.generated,
        unresolved=(
            *_untested(rules),
            *_unfilled(regions, tree.files.sources.keys()),
            *rule_gaps,
            *actors.gaps,
            *saves.gaps,
        ),
        actors=actors.value,
        conditional_save=saves.value,
    )


def _rule(tree: SliceTree, rule: Rule, homes: RuleHomes) -> RuleTrace:
    scenarios = tuple(
        ScenarioTrace(
            scenario.title,
            _test_of(scenario_titles(tree.slice.name, rule.name, scenario.title), tree.tests),
        )
        for scenario in rule.scenarios
    )
    return RuleTrace(
        name=rule.name,
        category=rule.category.value,
        scenarios=scenarios,
        invariant=rule.invariant if rule.category is RuleCategory.INVARIANT else None,
        homes=homes.homes,
        decides_over=homes.decides_over,
        guarantor=homes.guarantor,
    )


def _test_of(titles: tuple[str, ...], tests: Collection[NamedTest]) -> NamedTest | None:
    return next((test for test in tests if test.titles == titles), None)


def _untested(rules: Collection[RuleTrace]) -> tuple[Unresolved, ...]:
    return tuple(
        Unresolved(Gap.NO_TEST, f"Scenario {scenario.title!r} of Rule {rule.name!r} has no test")
        for rule in rules
        for scenario in rule.scenarios
        if scenario.test is None
    )


def _unfilled(
    regions: tuple[ManifestRegion, ...], present: Collection[str]
) -> tuple[Unresolved, ...]:
    return tuple(
        Unresolved(Gap.NO_FILL, f"region {region.name!r} has no Fill file at {region.fill}")
        for region in regions
        if region.fill not in present
    )
