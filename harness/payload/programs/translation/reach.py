"""The Slices a Hole's evidence reaches: what its prompts carry, and what "no option fits" returns.

A Hole reaches the Slice its element or an evidence name of kind slice or
element names, the Slice holding a Rule or a Scenario it names, and each Slice
whose Scenarios record an event it names, as an event or as an element, the
Slice that produces it: a member's identity drawn from the id generator is
declared by its event alone. A Hole whose evidence reaches no Slice, such as
the context's pattern, rests on the whole context, so it reaches every Slice.
"""

from collections import defaultdict
from typing import TYPE_CHECKING

from payload.programs.context_model import Recorded
from payload.programs.translation.holes import EvidenceKind

if TYPE_CHECKING:
    from payload.programs.context_model import ContextModel, Scenario, Slice
    from payload.programs.translation.holes import Hole

NAMING = (EvidenceKind.SLICE, EvidenceKind.ELEMENT)


def reached_slices(context: ContextModel, hole: Hole) -> tuple[Slice, ...]:
    """Return the Slices `hole`'s evidence reaches, in file order; every Slice when none."""
    named: defaultdict[EvidenceKind, set[str]] = defaultdict(set)
    for evidence in hole.evidence:
        named[evidence.kind].add(evidence.name)
    named[EvidenceKind.ELEMENT].add(hole.element)
    reached = tuple(s for s in context.slices if _reaches(s, named))
    return reached or context.slices


def _reaches(slice_: Slice, named: defaultdict[EvidenceKind, set[str]]) -> bool:
    if any(slice_.name in named[kind] for kind in NAMING):
        return True
    if any(rule.name in named[EvidenceKind.RULE] for rule in slice_.rules):
        return True
    scenarios = [scenario for _rule, scenario in slice_.ruled_scenarios]
    if any(scenario.title in named[EvidenceKind.SCENARIO] for scenario in scenarios):
        return True
    events = named[EvidenceKind.EVENT] | named[EvidenceKind.ELEMENT]
    return any(event in events for event in _recorded(scenarios))


def _recorded(scenarios: list[Scenario]) -> set[str]:
    """Return every event the Scenarios' Thens record."""
    return {
        outcome.event
        for scenario in scenarios
        if isinstance(scenario.then, Recorded)
        for outcome in scenario.then.events
    }
