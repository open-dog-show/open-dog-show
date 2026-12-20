"""What a Context model's Scenarios show about each field: its example values and its refusals.

A field's examples are every datum its name carries in a Scenario, in a
command's or a reader's data, a Given, a Then's events, rows, result or issued
command, or a refusal's data, except the data of an Input-gate refusal: there
each value is the violation the field's value type reports, not an example of
the value. Those violations are collected apart, each with the Rule whose
Scenario shows it and the value its command gave, since they are what a value
type's base, constraints and validate Rules are judged against.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from payload.programs.context_model import (
    INVALID_INPUT,
    CommandWhen,
    GivenEvent,
    Inputs,
    Issued,
    Recorded,
    Rejected,
    Result,
    Rows,
    gate_refusal,
)
from payload.programs.generator.checks import VIOLATION_SEPARATOR
from payload.programs.names import pascal

if TYPE_CHECKING:
    from collections.abc import Iterator

    from payload.programs.context_model import ContextModel, Data, Datum, Scenario


def invalid_input(then: object) -> bool:
    """Whether a Then is the Input gate's validation refusal."""
    return isinstance(then, Rejected) and pascal(then.reason) == INVALID_INPUT


@dataclass(frozen=True)
class Violation:
    """What an Input-gate refusal names for one field: its Rule, its text, the value refused.

    `value` is the field's datum in the refused command, None when it gives none.
    """

    rule: str
    text: str
    value: Datum | None = None


@dataclass(frozen=True)
class Examples:
    """Per field name: its example data, the Rules showing them, and its violations."""

    values: Mapping[str, tuple[Datum, ...]] = field(default_factory=dict)
    rules: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    violations: Mapping[str, tuple[Violation, ...]] = field(default_factory=dict)


def examples(context: ContextModel) -> Examples:
    """Return what every Scenario of `context` shows about each field."""
    values: dict[str, list[Datum]] = {}
    rules: dict[str, list[str]] = {}
    violations: dict[str, list[Violation]] = {}
    for rule, scenario in (pair for s in context.slices for pair in s.ruled_scenarios):
        for name, datum in (item for data in _shown(scenario) for item in data.items()):
            values.setdefault(name, []).append(datum)
            rules.setdefault(name, []).append(rule.name)
        for name, violation in _violations(rule.name, scenario):
            violations.setdefault(name, []).append(violation)
    return Examples(_frozen(values), _distinct(rules), _frozen(violations))


def _frozen[T](found: dict[str, list[T]]) -> dict[str, tuple[T, ...]]:
    return {name: tuple(data) for name, data in found.items()}


def _distinct(found: dict[str, list[str]]) -> dict[str, tuple[str, ...]]:
    return {name: tuple(dict.fromkeys(texts)) for name, texts in found.items()}


def _shown(scenario: Scenario) -> Iterator[Data]:
    """Yield every set of example data the Scenario shows."""
    for given in scenario.given:
        if isinstance(given, (GivenEvent, Inputs)):
            yield given.data
    if isinstance(scenario.when, CommandWhen):
        yield scenario.when.data
    yield from _then_data(scenario.then)


def _then_data(then: object) -> Iterator[Data]:
    if isinstance(then, Recorded):
        yield from (outcome.data for outcome in then.events)
    elif isinstance(then, Rows):
        yield from then.rows
    elif isinstance(then, (Issued, Result)) or (
        isinstance(then, Rejected) and not gate_refusal(then)
    ):
        yield then.data


def _violations(rule: str, scenario: Scenario) -> Iterator[tuple[str, Violation]]:
    if isinstance(scenario.then, Rejected) and invalid_input(scenario.then):
        command = scenario.command_when
        given = command.data if command is not None else {}
        for name, datum in scenario.then.data.items():
            if isinstance(datum, str):
                yield name, Violation(rule, datum, given.get(name))


def attribute_violations(
    violations: tuple[Violation, ...], attribute: str
) -> tuple[Violation, ...]:
    """Return the violations of one attribute among a value-with-attributes field's (ADR-0059).

    Each text names every failing attribute, a colon and its own violations,
    the attributes joined by `; `. Each violation keeps its Rule, and its value
    is the attribute's own in the value refused.
    """
    prefix = f"{attribute}: "
    return tuple(
        Violation(
            violation.rule,
            part.removeprefix(prefix),
            violation.value.get(attribute) if isinstance(violation.value, Mapping) else None,
        )
        for violation in violations
        for part in violation.text.split(VIOLATION_SEPARATOR)
        if part.startswith(prefix)
    )


def texts(data: tuple[Datum, ...]) -> tuple[str, ...]:
    """Return the data that are text, dropping values with attributes."""
    return tuple(datum for datum in data if isinstance(datum, str))


def with_attributes(data: tuple[Datum, ...]) -> tuple[Mapping[str, Datum], ...]:
    """Return the data that are values with attributes."""
    return tuple(datum for datum in data if isinstance(datum, Mapping))
