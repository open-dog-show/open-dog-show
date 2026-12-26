"""The Scenario-literal flag, HAR-SIG-LITERAL (ADR-0021, ADR-0030): a Fill checking for a Scenario.

Special-casing passes a test without the behaviour: the code checks for the
exact case it faces and answers it apart. So the script flags each literal a
Fill file checks a value against (`typescript/checked_literals.py`) that is a
Given or When datum of a Scenario of a Slice the Fill's region serves, as the
Region manifest lists them: what that Scenario feeds the Fill. A Then datum
is what the Fill must produce, a validate Fill's message among them, and is
not flagged. A legitimate domain constant can coincide with a Scenario's
input, so a flag is a candidate disposed at rung 3 as a domain constant or as
special-casing, a defect, never a failure. Special-casing that checks no
literal stays with the Ticket review (ADR-0030).

It reads the work tree; each flag names the Fill file and carries the lines
of the check as its hunk. A Legacy context has no Fill file and no flag.
"""

import re
from collections import defaultdict
from collections.abc import Mapping
from typing import TYPE_CHECKING

from payload.programs.candidates.script import CandidateScript
from payload.programs.context_model import (
    ClockReads,
    CommandWhen,
    GivenEvent,
    Inputs,
    NextIds,
    load_context_model,
)
from payload.programs.gates.fill_files import fill_files
from payload.programs.gates.hit import Rule
from payload.programs.gates.hunk import read_hunk
from payload.programs.region_manifest import load_region_manifest
from payload.programs.scenario_names import full_name
from payload.programs.typescript.checked_literals import find_checked_literals

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from payload.programs.context_model import Data, Datum, Scenario, Slice
    from payload.programs.gates.fill_files import FillFile
    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit

ROW = "HAR-SIG-LITERAL"
SCENARIO_LITERAL = Rule(ROW, "scenario-literal", ROW)
RULES = (SCENARIO_LITERAL,)
# A number as a Scenario datum and a TypeScript literal both spell it.
DECIMAL = re.compile(r"-?(0|[1-9]\d*)(\.\d+)?")


def _values(datum: Datum) -> Iterator[str]:
    if isinstance(datum, str):
        yield datum
    else:
        for nested in datum.values() if isinstance(datum, Mapping) else datum:
            yield from _values(nested)


def _data(data: Data) -> Iterator[str]:
    for datum in data.values():
        yield from _values(datum)


def scenario_inputs(scenario: Scenario) -> Iterator[str]:
    """Yield every datum a Scenario feeds its Slice: its Given's, and its When's or reader's."""
    for given in scenario.given:
        if isinstance(given, GivenEvent | Inputs):
            yield from _data(given.data)
        elif isinstance(given, NextIds):
            yield from given.ids
        elif isinstance(given, ClockReads):
            yield given.instant
    when = scenario.when
    if isinstance(when, CommandWhen):
        yield from _data(when.data)
        if when.actor is not None:
            yield from _data(when.actor.data)
    if scenario.reader is not None:
        yield from _data(scenario.reader.data)


def inputs_by_value(slices: Sequence[Slice]) -> Mapping[str, str]:
    """Return each input datum of the Slices' Scenarios, keyed by value, with its first Scenario.

    A Scenario is named by its Slice and its title; an empty datum checks for nothing and is
    left out.
    """
    found: dict[str, str] = {}
    named = (
        (full_name((slice_.name, scenario.title)), scenario)
        for slice_ in slices
        for _rule, scenario in slice_.ruled_scenarios
    )
    for name, scenario in named:
        for value in filter(None, scenario_inputs(scenario)):
            found.setdefault(value, name)
    return found


def _numeric(value: str) -> float | None:
    """Return the number a plain decimal spells, `-1`, `20` or `2.5`; None for `01` or any other."""
    return float(value) if DECIMAL.fullmatch(value) else None


def _scenario_of(literal: str, inputs: Mapping[str, str]) -> str | None:
    """Return the Scenario whose input the literal spells, a number by its value; None if none."""
    if literal in inputs:
        return inputs[literal]
    number = _numeric(literal)
    if number is None:
        return None
    return next((name for value, name in inputs.items() if _numeric(value) == number), None)


def judge(fill: FillFile, inputs: Mapping[str, str]) -> list[Hit]:
    """Return a flag per literal the Fill file checks that is an input of a Scenario it serves.

    `inputs` maps each input datum of the Scenarios of the Slices the Fill's region serves to
    the Scenario it first appears in.
    """
    hits: list[Hit] = []
    for found in find_checked_literals(fill.text.encode("utf-8")):
        scenario = _scenario_of(found.detail, inputs)
        if scenario is not None:
            reason = (
                f"checks {found.detail!r}, an input of the Scenario {scenario!r}: "
                "a domain constant, or special-casing"
            )
            hits.append(SCENARIO_LITERAL.hit(fill.path, reason, read_hunk(fill.text, found.span)))
    return hits


def _served(home_slices: Sequence[Slice], serves: Sequence[str]) -> list[Slice]:
    return [slice_ for slice_ in home_slices if slice_.name in serves]


def _run(diff: Diff) -> list[Hit]:
    fills = fill_files(diff.home)
    if not fills:
        return []
    serving: defaultdict[str, set[str]] = defaultdict(set)
    for region in load_region_manifest(diff.home).regions:
        serving[region.fill].update(region.serves)
    slices = load_context_model(diff.home).slices
    return [
        hit
        for fill in fills
        for hit in judge(fill, inputs_by_value(_served(slices, sorted(serving[fill.path]))))
    ]


SCRIPT = CandidateScript(ROW, RULES, _run)
