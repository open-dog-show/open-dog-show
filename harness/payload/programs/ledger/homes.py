"""Where each of a Slice's Rules holds, resolved from the models and the files' syntax (ADR-0035).

An invariant Rule's home is each statement of its command's decide Fill that
builds the Rule's declared rejection, found by the stack's syntax search and
never by matching text (ADR-0054); an existence Rule's, whose rejection an
Existence check of the command refuses with, is that generated check, found
in the handler as the actor check is (ADR-0078). A validation Rule's home is
the Input gate: for a Scenario rejected as not authorised, the generated actor
check; for one rejected as invalid input, each named field's value type, by
its validate Fill where the value type names the Rule among its `validate`
Rules, else by its generated constructor, which for a single primitive must
make a check that reports it; either is found by the violation the Scenario
expects. A Rule
that names a Guarantor has no rejection to find (ADR-0025): its Guarantor
resolves to the Code-model declaration that holds it, a value type's
constraints or the lifecycle's allowed-in guard, to the enforcement checks its
detail names by row id, or to `illustrated only`. Every actor the Slice allows
resolves to its generated check, and a command with a Decision model to its
conditional save. What cannot be resolved is returned unresolved, never
guessed.
"""

from dataclasses import dataclass
from functools import cached_property
from typing import TYPE_CHECKING, Protocol

from payload.programs.code_model import CONTEXT_FILE, DIRECTORY, aggregate_path
from payload.programs.context_model import (
    INVALID_INPUT,
    NOT_AUTHORISED,
    GuarantorKind,
    Rejected,
    RuleCategory,
)
from payload.programs.generator.checks import VIOLATION_SEPARATOR, declared_checks
from payload.programs.generator.plan import RegionHome
from payload.programs.judgement_set.model import ROW_ID
from payload.programs.ledger.entry import (
    ActorCheck,
    Gap,
    GuarantorTrace,
    Home,
    HomeKind,
    Location,
    Made,
    Unresolved,
)
from payload.programs.names import pascal

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from payload.programs.code_model import CodeAggregate, CodeCommand, CodeModel, ValueType
    from payload.programs.context_model import Rule
    from payload.programs.region_manifest import ManifestRegion


@dataclass(frozen=True)
class Site:
    """A build a region's export reaches: its name, and the helpers followed, outermost first."""

    symbol: str
    via: tuple[str, ...] = ()


@dataclass(frozen=True)
class Commanded:
    """The command a Slice is, and the aggregate that owns it."""

    aggregate: CodeAggregate
    command: CodeCommand


class LedgerSyntax(Protocol):
    """What the ledger reads in one stack's files, each answer from the file's syntax tree."""

    def decide_sites(self, source: bytes, rejection: str) -> tuple[Site, ...]:
        """Return each site at which a decide Fill's export builds the rejection `rejection`."""
        ...

    def validate_sites(self, source: bytes, violation: str) -> tuple[Site, ...]:
        """Return each site at which a validate Fill's export returns the violation `violation`."""
        ...

    def builders(self, source: bytes, rejection: str) -> tuple[str, ...]:
        """Return the declarations of a generated file that build the rejection `rejection`."""
        ...

    def actor_checks(self, source: bytes, actor: str) -> tuple[str, ...]:
        """Return the declarations of a generated file that check for the actor `actor`."""
        ...

    def conditional_saves(self, source: bytes) -> tuple[str, ...]:
        """Return the declarations of a generated handler that save on its Decision model."""
        ...

    def constructor(self, source: bytes, value_type: str) -> str | None:
        """Return the declaration of the value-types file that builds `value_type`, if any."""
        ...

    def lines(self, source: bytes, home: Home) -> tuple[int, ...]:
        """Return the lines of the home's file that hold it, from 1: its builds, or its symbol."""
        ...


@dataclass(frozen=True)
class Reading:
    """What every Slice of a context is resolved against: its Code model and the stack's syntax.

    `checks` holds the judgement set's row ids an enforcement-check Guarantor may name.
    """

    model: CodeModel
    syntax: LedgerSyntax
    checks: frozenset[str]


@dataclass(frozen=True)
class SliceFiles:
    """The files a Slice's homes sit in: each one's source the tree holds, by path.

    `regions` are the regions that serve the Slice; `checker` is the generated
    file that checks its actors, its command handler or its read model, None
    for a Slice that allows no actor; `value_types` is the context's value-types file.
    """

    sources: Mapping[str, bytes]
    regions: tuple[ManifestRegion, ...]
    checker: str | None
    value_types: str

    def region(self, element: str, home: RegionHome) -> ManifestRegion | None:
        """Return the region serving the Slice that fills `element` at `home`, if one does."""
        return next((r for r in self.regions if r.name == f"{element} {home.value}"), None)


@dataclass(frozen=True)
class Resolved[T]:
    """A resolved value, and the links that could not be made while resolving it."""

    value: T
    gaps: tuple[Unresolved, ...] = ()


@dataclass(frozen=True)
class RuleHomes:
    """Where one Rule holds: its homes, its Decision model's events, or its Guarantor."""

    homes: tuple[Home, ...] = ()
    decides_over: tuple[str, ...] = ()
    guarantor: GuarantorTrace | None = None


@dataclass(frozen=True)
class Resolver:
    """Resolves one Slice's Rules, actors and conditional save against its files."""

    reading: Reading
    files: SliceFiles
    slice: str

    @cached_property
    def commanded(self) -> Commanded | None:
        """The command the Slice is, with its aggregate; None for a Slice of another kind."""
        commands = (Commanded(a, c) for a in self.reading.model.aggregates for c in a.commands)
        return next((found for found in commands if found.command.slice == self.slice), None)

    @property
    def actors(self) -> tuple[str, ...]:
        """The actors the Slice allows: its command's, or its read model's readers; else none."""
        if self.commanded is not None:
            return self.commanded.command.actors
        read_models = self.reading.model.read_models
        read_model = next((r for r in read_models if (r.slice or r.name) == self.slice), None)
        return read_model.readers if read_model is not None else ()

    def rule(self, rule: Rule) -> Resolved[RuleHomes]:
        """Return where `rule` holds: its Guarantor, or else its invariant or validation homes."""
        if rule.guarantor is not None:
            guarantor = self.guarantor(rule, rule.guarantor.kind)
            return Resolved(RuleHomes(guarantor=guarantor.value), guarantor.gaps)
        if rule.category is RuleCategory.INVARIANT:
            return self.invariant(rule)
        if rule.category is RuleCategory.VALIDATION:
            homes = self.validation_homes(rule)
            return Resolved(RuleHomes(homes.value), homes.gaps)
        return Resolved(RuleHomes())

    def invariant(self, rule: Rule) -> Resolved[RuleHomes]:
        """Return an invariant Rule's homes: its Existence check, or else its decide statements."""
        checked = self.existence_rejection(rule)
        if checked is not None:
            homes = self.existence_homes(rule, checked)
            return Resolved(RuleHomes(homes.value), homes.gaps)
        homes = self.invariant_homes(rule)
        return Resolved(RuleHomes(homes.value, self.decides_over()), homes.gaps)

    def invariant_homes(self, rule: Rule) -> Resolved[tuple[Home, ...]]:
        """Return each statement of the command's decide Fill that builds the Rule's rejection."""
        command = self.commanded.command if self.commanded is not None else None
        rejections = command.rejections if command is not None else ()
        rejection = next((r for r in rejections if r.rule == rule.name), None)
        if command is None or rejection is None:
            return _gap(
                Gap.NO_REJECTION, f"invariant Rule {rule.name!r} declares no rejection to find"
            )
        name = pascal(rejection.name)
        region = self.files.region(command.name, RegionHome.DECIDE)
        source = self.files.sources.get(region.fill) if region is not None else None
        if region is None or source is None:
            return _gap(Gap.NO_HOME, f"invariant Rule {rule.name!r} has no decide Fill to search")
        sites = self.reading.syntax.decide_sites(source, name)
        if not sites:
            return _gap(
                Gap.NO_HOME,
                f"invariant Rule {rule.name!r}: its rejection {name} is built nowhere "
                f"the export of {region.fill} reaches",
                region.fill,
            )
        fill = region.fill
        return Resolved(
            tuple(
                Home(HomeKind.DECIDE, Made.FILLED, Location(fill, site.symbol), name, site.via)
                for site in sites
            )
        )

    def existence_rejection(self, rule: Rule) -> str | None:
        """Return the rejection of `rule` an Existence check of the command refuses with, if any."""
        command = self.commanded.command if self.commanded is not None else None
        if command is None:
            return None
        ruled = {rejection.name for rejection in command.rejections if rejection.rule == rule.name}
        return next((c.rejection for c in command.existence_checks if c.rejection in ruled), None)

    def existence_homes(self, rule: Rule, rejection: str) -> Resolved[tuple[Home, ...]]:
        """Return each declaration of the generated handler that builds the check's rejection."""
        name = pascal(rejection)
        homes = self._generated(HomeKind.EXISTENCE_CHECK, name)
        if not homes:
            return _gap(
                Gap.NO_HOME,
                f"invariant Rule {rule.name!r}: no generated Existence check builds {name}",
            )
        return Resolved(homes)

    def _generated(self, kind: HomeKind, rejection: str) -> tuple[Home, ...]:
        """Return a home of `kind` per declaration of the checker file that builds `rejection`."""
        checker = self.files.checker
        source = self.files.sources.get(checker) if checker is not None else None
        if checker is None or not source:
            return ()
        symbols = self.reading.syntax.builders(source, rejection)
        return tuple(
            Home(kind, Made.GENERATED, Location(checker, symbol), rejection) for symbol in symbols
        )

    def decides_over(self) -> tuple[str, ...]:
        """Return the events of the Decision model the command decides over; none without one."""
        model = self.commanded.command.decision_model if self.commanded is not None else None
        return tuple(event.event for event in model.events) if model is not None else ()

    def validation_homes(self, rule: Rule) -> Resolved[tuple[Home, ...]]:
        """Return the Input-gate homes of each Scenario of `rule` that is rejected there."""
        found = [self._rejected_at(rule, then) for then in _rejections(rule)]
        # Each Scenario names its home again, and a gap again, so each is listed once.
        homes = tuple(dict.fromkeys(home for resolved in found for home in resolved.value))
        gaps = tuple(dict.fromkeys(gap for resolved in found for gap in resolved.gaps))
        if not homes and not gaps:
            gaps = (
                Unresolved(
                    Gap.NO_VALIDATION_HOME,
                    f"validation Rule {rule.name!r}: no Scenario is rejected at the Input gate",
                ),
            )
        return Resolved(homes, gaps)

    def _rejected_at(self, rule: Rule, then: Rejected) -> Resolved[tuple[Home, ...]]:
        reason = pascal(then.reason)
        if reason == NOT_AUTHORISED:
            return self._actor_check_home(rule)
        if reason == INVALID_INPUT:
            found = [self._field_home(rule, field, then.data[field]) for field in then.data]
            homes = tuple(home for resolved in found for home in resolved.value)
            return Resolved(homes, tuple(gap for resolved in found for gap in resolved.gaps))
        return _gap(
            Gap.NO_VALIDATION_HOME,
            f"validation Rule {rule.name!r} is rejected as {then.reason!r}, not at the Input gate",
        )

    def _actor_check_home(self, rule: Rule) -> Resolved[tuple[Home, ...]]:
        homes = self._generated(HomeKind.ACTOR_CHECK, NOT_AUTHORISED)
        if not homes:
            return _gap(
                Gap.NO_VALIDATION_HOME,
                f"validation Rule {rule.name!r}: no generated actor check builds {NOT_AUTHORISED}",
            )
        return Resolved(homes)

    def _field_home(self, rule: Rule, field: str, violation: object) -> Resolved[tuple[Home, ...]]:
        value_type = self._value_type_of(field)
        if value_type is None:
            return _gap(
                Gap.NO_VALIDATION_HOME,
                f"validation Rule {rule.name!r}: field {field!r} has no value type of the command",
            )
        if rule.name in (value_type.validate or ()):
            return self._validate_home(rule, value_type.name, violation)
        if not value_type.attributes and not _reports(value_type, violation):
            return _gap(
                Gap.NO_VALIDATION_HOME,
                f"validation Rule {rule.name!r}: {value_type.name}'s constructor never reports "
                f"{violation!r}",
            )
        return self._constructor_home(rule, value_type.name)

    def _value_type_of(self, field: str) -> ValueType | None:
        fields = self.commanded.command.input_fields if self.commanded is not None else ()
        typed = next((f for f in fields if f.field == field), None)
        return self.reading.model.value_type(typed.type) if typed is not None else None

    def _validate_home(
        self, rule: Rule, value_type: str, violation: object
    ) -> Resolved[tuple[Home, ...]]:
        region = self.files.region(value_type, RegionHome.VALIDATE)
        source = self.files.sources.get(region.fill) if region is not None else None
        sites = (
            self.reading.syntax.validate_sites(source, violation)
            if source is not None and isinstance(violation, str)
            else ()
        )
        if region is None or not sites:
            return _gap(
                Gap.NO_VALIDATION_HOME,
                f"validation Rule {rule.name!r}: {value_type}'s validate Fill returns "
                f"{violation!r} nowhere its export reaches",
                region.fill if region is not None else None,
            )
        fill, built = region.fill, str(violation)
        return Resolved(
            tuple(
                Home(HomeKind.VALIDATE, Made.FILLED, Location(fill, site.symbol), built, site.via)
                for site in sites
            )
        )

    def _constructor_home(self, rule: Rule, value_type: str) -> Resolved[tuple[Home, ...]]:
        path = self.files.value_types
        source = self.files.sources.get(path)
        symbol = self.reading.syntax.constructor(source, value_type) if source else None
        if symbol is None:
            return _gap(
                Gap.NO_VALIDATION_HOME,
                f"validation Rule {rule.name!r}: {path} builds no {value_type}",
            )
        return Resolved((Home(HomeKind.VALUE_TYPE, Made.GENERATED, Location(path, symbol)),))

    def guarantor(self, rule: Rule, kind: GuarantorKind) -> Resolved[GuarantorTrace]:
        """Return the Rule's Guarantor resolved to its declarations or checks."""
        match kind:
            case GuarantorKind.DECLARED_CONSTRAINT:
                declarations = self._constraints_of(rule)
            case GuarantorKind.CODE_MODEL_CONSTRAINT:
                declarations = self._lifecycle_guard_of(rule)
            case GuarantorKind.ENFORCEMENT_CHECK:
                return self._checks_of(rule)
            case GuarantorKind.ILLUSTRATED_ONLY:
                return Resolved(GuarantorTrace(kind))
        trace = GuarantorTrace(kind, declarations)
        if declarations:
            return Resolved(trace)
        return Resolved(
            trace,
            (
                Unresolved(
                    Gap.NO_GUARANTOR,
                    f"Rule {rule.name!r}: its {kind.value} resolves to no declaration",
                ),
            ),
        )

    def _constraints_of(self, rule: Rule) -> tuple[Location, ...]:
        """Return the constraints of each value type the Rule's rejected Scenarios name."""
        context = f"{DIRECTORY}/{CONTEXT_FILE}"
        named = (self._value_type_of(field) for then in _rejections(rule) for field in then.data)
        constrained = (v.name for v in named if v is not None and v.constraints is not None)
        return tuple(
            Location(context, f"value_types.{name}.constraints")
            for name in dict.fromkeys(constrained)
        )

    def _lifecycle_guard_of(self, rule: Rule) -> tuple[Location, ...]:
        """Return the command's allowed-in guard, when the Rule is rejected as it rejects."""
        commanded = self.commanded
        lifecycle = commanded.aggregate.lifecycle if commanded is not None else None
        if commanded is None or lifecycle is None:
            return ()
        aggregate, command = commanded.aggregate, commanded.command
        guarded = command.name in lifecycle.allowed_in
        reasons = {then.reason for then in _rejections(rule)}
        if not guarded or lifecycle.rejection not in reasons:
            return ()
        return (Location(aggregate_path(aggregate.name), f"lifecycle.allowed_in.{command.name}"),)

    def _checks_of(self, rule: Rule) -> Resolved[GuarantorTrace]:
        detail = rule.guarantor.detail if rule.guarantor is not None else None
        named = ROW_ID.findall(detail or "")
        checks = tuple(dict.fromkeys(row for row in named if row in self.reading.checks))
        trace = GuarantorTrace(GuarantorKind.ENFORCEMENT_CHECK, checks=checks)
        if checks:
            return Resolved(trace)
        return Resolved(
            trace,
            (
                Unresolved(
                    Gap.NO_GUARANTOR,
                    f"Rule {rule.name!r}: its enforcement check names no row of the judgement set",
                ),
            ),
        )

    def actor_checks(self) -> Resolved[tuple[ActorCheck, ...]]:
        """Return the generated check of each actor the Slice allows."""
        checker = self.files.checker
        source = self.files.sources.get(checker) if checker is not None else None
        found = [
            (actor, self.reading.syntax.actor_checks(source, actor) if source else ())
            for actor in self.actors
        ]
        checks = tuple(
            ActorCheck(actor, Location(str(checker), symbol))
            for actor, symbols in found
            for symbol in symbols
        )
        gaps = tuple(
            Unresolved(Gap.NO_ACTOR_CHECK, f"actor {actor!r} has no generated check in {checker}")
            for actor, symbols in found
            if not symbols
        )
        return Resolved(checks, gaps)

    def conditional_save(self) -> Resolved[tuple[Location, ...]]:
        """Return the generated conditional save of a command with a Decision model, if any."""
        if self.commanded is None or self.commanded.command.decision_model is None:
            return Resolved(())
        checker = self.files.checker
        source = self.files.sources.get(checker) if checker is not None else None
        symbols = self.reading.syntax.conditional_saves(source) if source else ()
        if checker is None or not symbols:
            return _gap(
                Gap.NO_CONDITIONAL_SAVE,
                f"{self.slice!r} has a Decision model and no generated conditional save",
            )
        return Resolved(tuple(Location(checker, symbol) for symbol in symbols))


def _rejections(rule: Rule) -> Iterator[Rejected]:
    """Yield the Then of each of the Rule's Scenarios that is rejected, in order."""
    for scenario in rule.scenarios:
        if isinstance(scenario.then, Rejected):
            yield scenario.then


def _gap[T](gap: Gap, text: str, fill: str | None = None) -> Resolved[tuple[T, ...]]:
    return Resolved((), (Unresolved(gap, text, fill),))


def _reports(value_type: ValueType, violation: object) -> bool:
    """Whether a single primitive's constructor reports `violation`, each of its joined texts."""
    reported = {check.violation for check in declared_checks(value_type)}
    return isinstance(violation, str) and set(violation.split(VIOLATION_SEPARATOR)) <= reported
