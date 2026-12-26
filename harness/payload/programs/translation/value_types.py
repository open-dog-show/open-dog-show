"""The value types (ADR-0027 row 1, ADR-0059, the Guarantor row): one per field a value types.

A value type's base primitive is mechanical when every example reads as text
and nothing else; otherwise it is a Hole whose options are the primitives the
examples cannot tell apart, its candidate the narrowest. An example reads as a
base when the base holds it, or when the base takes it in, a number base a
number and the date base any text, and every Scenario showing it refuses it as
invalid input naming, first, a violation the base reports itself: its
constructor refuses the value in its own words, as the Scenario expects. A
field whose examples carry attributes is a value with attributes, and which
value type types each attribute is a Hole; each attribute's type is then
derived the same way, its Holes keyed by the attribute's path, such as
`Position.number`. What a single primitive declares, its constraints and the
validation Rules its validate region holds, is a Hole on every value type but
a boolean, judged against the Input gate's violations the Scenarios name
beyond those its base reports; every Rule whose Scenarios refuse the field
stays its evidence. A filled one must answer each of those violations in its
own words: a declared constraint only the violation whose text the generator
writes for it, any other a `validate` Rule, the Rule that names it. Where an
invariant Rule names a declared constraint as its Guarantor, that Hole is the
Guarantor's content.

A field whose examples are lists is a list value type, named from the field,
with no Hole (ADR-0087). The name of its items' type is a Hole, its candidate
the list's singular; a singular that names a known identity types the items by
its id type, with no Hole. The items are derived from every example's items
as any value is, their Holes keyed by the list's element and `[]`, such as
`Layouts[].label`, and a nested list the same way; no Input gate refuses a
list today, a list being refused in a command's fields, so an item's Holes
have no violations to judge against. A list's constraints Hole
offers only its item count and `validate`. A field every example of which is
an empty list shows nothing of its items, so its Slice is returned.
"""

import re
from collections import Counter
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from payload.programs.code_model import Constraints, Primitive, TypedField, ValueType
from payload.programs.context_model import GuarantorKind, Rejected, is_list
from payload.programs.generator.checks import (
    DATE_PATTERN,
    VIOLATION_SEPARATOR,
    base_checks,
    constraint_checks,
    on_calendar,
)
from payload.programs.names import pascal
from payload.programs.translation import choices
from payload.programs.translation.examples import (
    attribute_violations,
    invalid_input,
    texts,
    with_attributes,
)
from payload.programs.translation.holes import EvidenceKind, Hole, HoleKind, evidence
from payload.programs.translation.refusals import (
    ChoiceInvalidError,
    NotDerivedError,
    SliceReturnedError,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from payload.programs.context_model import Datum
    from payload.programs.generator.checks import DeclaredCheck
    from payload.programs.translation.drafting import Drafting
    from payload.programs.translation.examples import Violation
    from payload.programs.translation.holes import Evidence

# What a list value type may declare: how many items it holds, and its validate Rules.
LIST_FORMS = ("min_length", "max_length", "validate")
CONSTRAINT_FORMS = (
    "min_length",
    "max_length",
    "pattern",
    "minimum",
    "maximum",
    "one_of",
    "validate",
)

# What an example could be read as besides text, each reading's primitives;
# a date's reading holds only when the calendar has the day, too.
_DAY = re.compile(DATE_PATTERN)
_READINGS = (
    (re.compile(r"-?\d+"), {Primitive.INTEGER, Primitive.DECIMAL}),
    (re.compile(r"-?\d+[.,]\d+"), {Primitive.DECIMAL}),
    (_DAY, {Primitive.DATE}),
    (re.compile(r"\d{4}-\d{2}-\d{2}T.+"), {Primitive.TIMESTAMP}),
    (re.compile(r"true|false", re.IGNORECASE), {Primitive.BOOLEAN}),
)
# From narrowest to widest: the candidate is the first every example reads as.
_NARROWEST = (
    Primitive.INTEGER,
    Primitive.DECIMAL,
    Primitive.BOOLEAN,
    Primitive.DATE,
    Primitive.TIMESTAMP,
    Primitive.TEXT,
)
# Each base that refuses in its own words a value it does not hold, and the
# reading of a value it takes in to refuse: the integer base a number, the date
# base any text. The decimal base holds every number it takes in.
_TAKES_IN = {
    Primitive.INTEGER: Primitive.DECIMAL,
    Primitive.DATE: Primitive.TEXT,
}


@dataclass(frozen=True)
class _Spot:
    """Where a value type is derived: its name, its Holes' element, its field and its data."""

    name: str
    element: str
    field: str
    data: tuple[Datum, ...]
    violations: tuple[Violation, ...]
    guarantors: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Item:
    """A list's item type: its name, and, for a value type, the element its Holes sit on."""

    name: str
    element: str | None = None


def item_candidate(name: str) -> str:
    """Return the singular of a list's name, the candidate for its item type's name.

    No rule turns every plural into its singular, so a name with no plural
    ending gives `<name>Item`, and the filler names it.
    """
    if name.endswith("ies"):
        return f"{name[:-3]}y"
    if name.endswith(("sses", "xes", "ches", "shes", "zes")):
        return name[:-2]
    if name.endswith("s") and not name.endswith("ss"):
        return name[:-1]
    return f"{name}Item"


def value_types(drafting: Drafting, names: Iterable[str]) -> tuple[ValueType, ...]:
    """Return the value type of every field among `names` a value types, attributes' among them.

    Raises:
        SliceReturnedError: a Rule names a declared constraint and no field it constrains.
        NotDerivedError: a declared constraint guarantees a value with attributes.
        ChoiceInvalidError: an attributes choice names other attributes than the examples show,
            or a constraints choice leaves a violation unanswered in its own words.
    """
    deriving = _ValueTypes(drafting, guarantors(drafting))
    found: dict[str, ValueType] = {}
    for name in names:
        for value_type in deriving.of_field(name):
            found.setdefault(value_type.name, value_type)
    return tuple(found[name] for name in sorted(found))


def guarantors(drafting: Drafting) -> dict[str, tuple[str, ...]]:
    """Return each field a declared constraint guarantees, with the Rules that name it."""
    found: dict[str, list[str]] = {}
    for slice_ in drafting.board.model.slices:
        for rule in slice_.rules:
            if (
                rule.guarantor is None
                or rule.guarantor.kind is not GuarantorKind.DECLARED_CONSTRAINT
            ):
                continue
            fields = [
                name
                for scenario in rule.scenarios
                if isinstance(scenario.then, Rejected) and invalid_input(scenario.then)
                for name in scenario.then.data
            ]
            if not fields:
                question = (
                    f"Rule {rule.name!r} names a declared constraint as its Guarantor,"
                    " but no Scenario of it names the field the constraint is declared on"
                )
                raise SliceReturnedError(slice_.name, question)
            for name in dict.fromkeys(fields):
                found.setdefault(name, []).append(rule.name)
    return {name: tuple(rules) for name, rules in found.items()}


@dataclass(frozen=True)
class _ValueTypes:
    drafting: Drafting
    guarantors: Mapping[str, tuple[str, ...]]

    def of_field(self, name: str) -> list[ValueType]:
        examples = self.drafting.examples
        spot = _Spot(
            name=pascal(name),
            element=pascal(name),
            field=name,
            data=examples.values.get(name, ()),
            violations=examples.violations.get(name, ()),
            guarantors=self.guarantors.get(name, ()),
        )
        return self.derive(spot)

    def derive(self, spot: _Spot) -> list[ValueType]:
        if any(is_list(datum) for datum in spot.data):
            return self.listed(spot)
        if with_attributes(spot.data):
            return self.with_attributes(spot)
        return [self.single(spot)]

    def listed(self, spot: _Spot) -> list[ValueType]:
        """Return the list value type of `spot`, then its item type's, nested ones among them."""
        items = tuple(item for datum in spot.data if is_list(datum) for item in datum)
        if not items:
            question = (
                f"every example of {spot.element!r} is an empty list, which shows nothing of"
                " what it holds: what are its items?"
            )
            raise SliceReturnedError(self.slice_showing(spot.field), question)
        item = self.item_type(spot)
        derived = [self.list_type(spot, item.name)]
        if item.element is None:
            return derived
        item_spot = _Spot(item.name, item.element, spot.field, items, violations=())
        return [*derived, *self.derive(item_spot)]

    def item_type(self, spot: _Spot) -> _Item:
        """Return the list's item type: its name, and where its Holes sit unless an id type."""
        candidate = item_candidate(spot.name)
        identities = {pascal(name) for name in self.drafting.types.identities}
        if candidate in identities:
            return _Item(candidate)
        hole = Hole(
            element=spot.element,
            kind=HoleKind.ITEM_TYPE,
            options=(candidate,),
            candidate=candidate,
            evidence=self.shown(spot),
        )
        name = choices.text(self.drafting.judge.choose(hole), hole)
        return _Item(name) if name in identities else _Item(name, f"{spot.element}[]")

    def list_type(self, spot: _Spot, item: str) -> ValueType:
        """Return the list value type of `item`s: how many it holds, and its validate Rules.

        Raises:
            ChoiceInvalidError: the choice declares any other constraint.
        """
        hole = Hole(
            element=spot.element,
            kind=HoleKind.GUARANTOR if spot.guarantors else HoleKind.CONSTRAINTS,
            options=LIST_FORMS,
            candidate={},
            evidence=self.shown(spot),
        )
        choice = self.drafting.judge.choose(hole)
        declared = choices.constraints(choice, hole)
        counted = replace(declared or Constraints(), min_length=None, max_length=None)
        if counted != Constraints():
            msg = (
                f"the {hole.kind} of list {spot.element!r} declare more than how many items:"
                " a list declares only how many items it holds"
            )
            raise ChoiceInvalidError(msg)
        validate = choices.optional_names(choices.mapping(choice, hole), "validate", hole)
        return ValueType(spot.name, constraints=declared, validate=validate, list_of=item)

    def slice_showing(self, field: str) -> str:
        """Return the name of the first Slice whose Rules show `field`.

        Raises:
            NotDerivedError: no Slice's Rules show the field.
        """
        rules = set(self.drafting.examples.rules.get(field, ()))
        found = next(
            (
                s.name
                for s in self.drafting.board.model.slices
                if any(r.name in rules for r in s.rules)
            ),
            None,
        )
        if found is None:
            msg = f"no Slice's Rules show the field {field!r}"
            raise NotDerivedError(msg)
        return found

    def with_attributes(self, spot: _Spot) -> list[ValueType]:
        if spot.guarantors:
            msg = f"a declared constraint on {spot.name!r}, a value with attributes, is not derived"
            raise NotDerivedError(msg)
        values = with_attributes(spot.data)
        attributes = tuple(dict.fromkeys(a for value in values for a in value))
        hole = Hole(
            element=spot.element,
            kind=HoleKind.ATTRIBUTES,
            options=attributes,
            candidate={a: pascal(a) for a in attributes},
            evidence=self.shown(spot),
            inputs=attributes,
        )
        types = choices.renames(self.drafting.judge.choose(hole), hole)
        if set(types) != set(attributes):
            msg = f"the attributes of {spot.element!r} are {list(attributes)}, not {list(types)}"
            raise ChoiceInvalidError(msg)
        derived = [
            ValueType(spot.name, attributes=tuple(TypedField(a, types[a]) for a in attributes))
        ]
        for attribute in attributes:
            attribute_spot = _Spot(
                name=types[attribute],
                element=f"{spot.element}.{attribute}",
                field=spot.field,
                data=tuple(value[attribute] for value in values if attribute in value),
                violations=attribute_violations(spot.violations, attribute),
            )
            derived += self.derive(attribute_spot)
        return derived

    def single(self, spot: _Spot) -> ValueType:
        base = self.base(spot)
        if base is Primitive.BOOLEAN:
            return ValueType(spot.name, base)
        own = _own_violations(base)
        judged = tuple(
            replace(v, text=rest) for v in spot.violations if (rest := _beyond(v.text, own))
        )
        hole = Hole(
            element=spot.element,
            kind=HoleKind.GUARANTOR if spot.guarantors else HoleKind.CONSTRAINTS,
            options=CONSTRAINT_FORMS,
            candidate={},
            evidence=(
                *evidence(EvidenceKind.FIELD, [spot.field]),
                *evidence(EvidenceKind.RULE, self.violation_rules(spot)),
            ),
            inputs=tuple(dict.fromkeys(v.text for v in judged)),
        )
        choice = self.drafting.judge.choose(hole)
        value_type = ValueType(
            spot.name,
            base,
            choices.constraints(choice, hole),
            validate=choices.optional_names(choices.mapping(choice, hole), "validate", hole),
        )
        if self.drafting.judge.settled(hole):
            _refuse_unanswered(hole, value_type, judged)
        return value_type

    def base(self, spot: _Spot) -> Primitive:
        occurrences = Counter(t for t in texts(spot.data) if t)
        shown = tuple(occurrences)
        readings = _readings(occurrences, spot.violations)
        if readings == {Primitive.TEXT}:
            return Primitive.TEXT
        hole = Hole(
            element=spot.element,
            kind=HoleKind.BASE_PRIMITIVE,
            options=tuple(p.value for p in Primitive if p in readings),
            candidate=_candidate(shown, readings).value,
            evidence=self.shown(spot),
            inputs=tuple(sorted(shown)),
        )
        return Primitive(choices.text(self.drafting.judge.choose(hole), hole))

    def shown(self, spot: _Spot) -> tuple[Evidence, ...]:
        rules = self.drafting.examples.rules.get(spot.field, ())
        return (*evidence(EvidenceKind.FIELD, [spot.field]), *evidence(EvidenceKind.RULE, rules))

    def violation_rules(self, spot: _Spot) -> tuple[str, ...]:
        """Return the Rules whose Scenarios refuse the field, and the Guarantors' Rules."""
        violations = self.drafting.examples.violations.get(spot.field, ())
        return tuple(dict.fromkeys((*(v.rule for v in violations), *spot.guarantors)))


def _candidate(shown: tuple[str, ...], readings: set[Primitive]) -> Primitive:
    """Return the narrowest primitive every example reads as; text when none shows the field."""
    return next(p for p in _NARROWEST if p in readings) if shown else Primitive.TEXT


def _readings(occurrences: Counter[str], violations: tuple[Violation, ...]) -> set[Primitive]:
    """Return the primitives every example reads as; every primitive when there is none.

    An example every occurrence of which a Scenario refuses as invalid input
    reads, too, as each base that refuses it in its own words.
    """
    if not occurrences:
        return set(Primitive)
    readings = set(Primitive)
    for example, times in occurrences.items():
        holding = _holding(example)
        refusals = [v.text for v in violations if v.value == example]
        if len(refusals) == times:
            holding |= _refusing(holding, refusals)
        readings &= holding
    return readings


def _holding(example: str) -> set[Primitive]:
    """Return the primitives that hold `example`: text, and each reading it fits."""
    return {Primitive.TEXT}.union(
        *(
            primitives
            for pattern, primitives in _READINGS
            if pattern.fullmatch(example) and (pattern is not _DAY or on_calendar(example))
        )
    )


def _refusing(holding: set[Primitive], refusals: list[str]) -> set[Primitive]:
    """Return the bases that take in a value `holding` holds and refuse it as `refusals` show.

    A base refuses it so when every refusal of the value names, first, a
    violation the base reports itself.
    """
    return {
        base
        for base, taken in _TAKES_IN.items()
        if taken in holding
        and all(text.split(VIOLATION_SEPARATOR)[0] in _own_violations(base) for text in refusals)
    }


def _own_violations(base: Primitive) -> frozenset[str]:
    """Return the violations a value type on `base` reports with no constraint declared."""
    return frozenset(check.violation for check in base_checks(base))


def _refuse_unanswered(hole: Hole, value_type: ValueType, judged: tuple[Violation, ...]) -> None:
    """Refuse a filled Hole that leaves a violation its inputs hold unanswered in its own words.

    The Input gate reports a declared constraint's violation in the generator's
    words, so a constraint answers only the violation whose text is its own; any
    other is answered by naming its Rule under `validate`, whose Fill returns it.

    Raises:
        ChoiceInvalidError: names each violation left, its Rule, and each constraint's own text.
    """
    declared = constraint_checks(value_type.constraints)
    unanswered = _unanswered(value_type, declared, judged)
    if not unanswered:
        return
    left = ", ".join(f"`{part}` of Rule '{rule}'" for part, rule in unanswered)
    reports = "".join(f"; {check.kind} reports `{check.violation}`" for check in declared)
    msg = (
        f"the choice for the {hole.kind} of {hole.element!r} leaves {left} unanswered:"
        " a declared constraint"
        " answers only a violation in its own words, any other its Rule under validate"
        f"{reports}"
    )
    raise ChoiceInvalidError(msg)


def _unanswered(
    value_type: ValueType, declared: tuple[DeclaredCheck, ...], judged: tuple[Violation, ...]
) -> tuple[tuple[str, str], ...]:
    """Return each violation of `judged` no `declared` check reports and no validate Rule owns.

    Each is a violation's text and its Rule, once; a refusal naming several is split.
    """
    own = {check.violation for check in declared}
    validated = set(value_type.validate or ())
    return tuple(
        dict.fromkeys(
            (part, v.rule)
            for v in judged
            if v.rule not in validated
            for part in v.text.split(VIOLATION_SEPARATOR)
            if part not in own
        )
    )


def _beyond(text: str, own: frozenset[str]) -> str:
    """Return the violations of a refusal's `text` beyond the base's own, as one text."""
    return VIOLATION_SEPARATOR.join(
        part for part in text.split(VIOLATION_SEPARATOR) if part not in own
    )
