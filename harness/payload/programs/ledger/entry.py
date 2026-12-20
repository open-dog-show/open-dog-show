"""One Slice's trust ledger entry (ADR-0035): its typed values and the YAML document they write.

The entry traces each Rule to its Scenarios and each Scenario to its test by
file and name; each invariant Rule to its homes, the statements that build its
rejection, and to the Decision model it decides over; each validation Rule to
its Input-gate homes; each Rule that names a Guarantor to the declaration that
holds it; and each actor to its generated check. It lists the Slice's Fill
files and generated files, the conditional save where a Decision model exists,
and points at the Translation ledger for the design behind every declaration.
Every location is a file and a symbol, never a line, and nothing in it is what
a test run produces, so an ordinary Fill edit changes no entry. What the
derivation cannot link is listed under `unresolved`, which the ledger Gate
fails; its shape is `payload/schemas/trust-ledger-entry.schema.json`.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any, cast

from payload.programs.code_model import DIRECTORY, TRANSLATION_LEDGER
from payload.programs.names import kebab
from payload.programs.scenario_names import SEPARATOR, full_name

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from payload.programs.context_model import GuarantorKind
    from payload.programs.region_manifest import ManifestRegion

LEDGER = "trust-ledger"
TRANSLATION = f"{DIRECTORY}/{TRANSLATION_LEDGER}"
"""The Translation ledger every entry points at for the design behind its declarations."""


class Made(StrEnum):
    """Who wrote a home's code: the generator, or a Fill."""

    GENERATED = "generated"
    FILLED = "filled"


class HomeKind(StrEnum):
    """Where a Rule's assertion lives: a Fill, a value type, a generated check."""

    DECIDE = "decide"
    VALIDATE = "validate"
    VALUE_TYPE = "value type"
    ACTOR_CHECK = "actor check"
    EXISTENCE_CHECK = "existence check"


class Gap(StrEnum):
    """A link the derivation could not make; the ledger Gate maps each kind to its row."""

    NO_TEST = "no test"
    NO_FILL = "no Fill"
    NO_REJECTION = "no rejection"
    NO_HOME = "no invariant home"
    NO_VALIDATION_HOME = "no validation home"
    NO_GUARANTOR = "no Guarantor"
    NO_ACTOR_CHECK = "no actor check"
    NO_CONDITIONAL_SAVE = "no conditional save"


@dataclass(frozen=True)
class Unresolved:
    """One link the derivation could not make: its kind, and what it names.

    `fill` is the Fill file whose content the link was searched for in, so the
    ledger Gate tells a link a region at its scaffold leaves open; None where
    no Fill was searched. The entry's document writes the text alone.
    """

    gap: Gap
    text: str
    fill: str | None = None


@dataclass(frozen=True)
class Location:
    """A file and a symbol in it: a declaration of code, or a key path of a model file."""

    file: str
    symbol: str


@dataclass(frozen=True)
class Home:
    """One home of a Rule: its kind, who wrote it, where it is, and what it builds there.

    `builds` is a rejection's generated name or a validate Fill's violation,
    None for a value type's constructor; `via` names the same-file helpers the
    search followed to the export, outermost first.
    """

    kind: HomeKind
    made: Made
    at: Location
    builds: str | None = None
    via: tuple[str, ...] = ()


@dataclass(frozen=True)
class GuarantorTrace:
    """A Rule's Guarantor resolved: its kind, the declarations that hold it, its checks."""

    kind: GuarantorKind
    declarations: tuple[Location, ...] = ()
    checks: tuple[str, ...] = ()


@dataclass(frozen=True)
class NamedTest:
    """One test as its file declares it: the file and its titles, outermost first."""

    file: str
    titles: tuple[str, ...]


@dataclass(frozen=True)
class ScenarioTrace:
    """A Scenario and its test, None when no test carries its titles."""

    title: str
    test: NamedTest | None


@dataclass(frozen=True)
class RuleTrace:
    """A Rule, its category as the Context model states it, its Scenarios and where it holds.

    `invariant` is an invariant Rule's invariant; `decides_over` the events of
    the Decision model its command decides over.
    """

    name: str
    category: str
    scenarios: tuple[ScenarioTrace, ...]
    invariant: str | None = None
    homes: tuple[Home, ...] = ()
    decides_over: tuple[str, ...] = ()
    guarantor: GuarantorTrace | None = None


@dataclass(frozen=True)
class ActorCheck:
    """An actor the Slice allows, and the generated check that lets it in."""

    actor: str
    at: Location


@dataclass(frozen=True)
class Entry:
    """A Slice's entry: its Rules traced, its actors' checks, its files, and what is unresolved."""

    slice: str
    rules: tuple[RuleTrace, ...]
    fills: tuple[ManifestRegion, ...]
    generated: tuple[str, ...]
    unresolved: tuple[Unresolved, ...] = ()
    actors: tuple[ActorCheck, ...] = ()
    conditional_save: tuple[Location, ...] = ()


def entry_path(slice_: str) -> str:
    """Return the entry's path at the context's home: `trust-ledger/register-room.yml`."""
    return f"{LEDGER}/{kebab(slice_)}.yml"


def touched(entries: Sequence[Entry], paths: Collection[str]) -> tuple[Entry, ...]:
    """Return each entry that names a file of `paths`, its own path among them, in order."""
    changed = frozenset(paths)
    return tuple(entry for entry in entries if changed & _files_of(entry))


def rules_by_file(entries: Sequence[Entry]) -> dict[str, tuple[str, ...]]:
    """Return what each file of the entries is set against, sorted by file.

    A file a Rule is homed in is set against every such Rule, by its trail
    name, the Slice's and the Rule's joined as a test's full name joins its
    titles; a Fill file that homes no Rule, against each Slice it serves.
    """
    found: dict[str, list[str]] = {}
    for entry in entries:
        for rule in entry.rules:
            for file in dict.fromkeys(home.at.file for home in rule.homes):
                found.setdefault(file, []).append(f"{entry.slice}{SEPARATOR}{rule.name}")
    homed = frozenset(found)
    for entry in entries:
        for region in entry.fills:
            if region.fill not in homed:
                found.setdefault(region.fill, []).append(f"{entry.slice}, its Fill")
    return {file: tuple(dict.fromkeys(found[file])) for file in sorted(found)}


def _files_of(entry: Entry) -> frozenset[str]:
    """Return every file the entry names: its own, its Fills, generated files, homes and tests."""
    homes = (home.at.file for rule in entry.rules for home in rule.homes)
    tests = (s.test.file for rule in entry.rules for s in rule.scenarios if s.test is not None)
    return frozenset(
        {
            entry_path(entry.slice),
            *(region.fill for region in entry.fills),
            *entry.generated,
            *homes,
            *tests,
            *(check.at.file for check in entry.actors),
        }
    )


def entry_document(entry: Entry) -> dict[str, object]:
    """Return the entry as the YAML document the ledger program writes."""
    document: dict[str, object] = {
        "slice": entry.slice,
        "rules": [_rule_document(rule) for rule in entry.rules],
        "actors": [
            {"actor": check.actor, **_location_document(check.at)} for check in entry.actors
        ],
        "fills": [{"region": region.name, "file": region.fill} for region in entry.fills],
        "generated": list(entry.generated),
    }
    if entry.conditional_save:
        document["conditional_save"] = [_location_document(at) for at in entry.conditional_save]
    document["translation"] = TRANSLATION
    document["unresolved"] = [item.text for item in entry.unresolved]
    return document


class LedgerEntryError(Exception):
    """A committed entry misfits the document `entry_document` writes; the message names it."""


def scenario_test_files(document: object, source: str) -> tuple[str, ...]:
    """Return the test file of each Scenario a committed entry traces to one, sorted, each once.

    `document` is the entry's YAML as read; `source` names it in an error.

    Raises:
        LedgerEntryError: the document misfits the shape `entry_document` writes.
    """
    try:
        rules = cast("dict[str, Any]", document)["rules"]
        found = {
            scenario["test"]["file"]
            for rule in rules
            for scenario in rule["scenarios"]
            if scenario["test"] is not None
        }
    except (KeyError, TypeError) as misfit:
        msg = f"{source}: not a ledger entry as the ledger program writes one: {misfit!r}"
        raise LedgerEntryError(msg) from misfit
    return tuple(sorted(found))


def _rule_document(rule: RuleTrace) -> dict[str, object]:
    document: dict[str, object] = {"name": rule.name, "category": rule.category}
    if rule.invariant is not None:
        document["invariant"] = rule.invariant
    document["scenarios"] = [_scenario_document(scenario) for scenario in rule.scenarios]
    if rule.homes:
        document["homes"] = [_home_document(home) for home in rule.homes]
    if rule.decides_over:
        document["decides_over"] = list(rule.decides_over)
    if rule.guarantor is not None:
        document["guarantor"] = _guarantor_document(rule.guarantor)
    return document


def _scenario_document(scenario: ScenarioTrace) -> dict[str, object]:
    test = scenario.test
    if test is None:
        return {"title": scenario.title, "test": None}
    return {"title": scenario.title, "test": {"file": test.file, "name": full_name(test.titles)}}


def _home_document(home: Home) -> dict[str, object]:
    document: dict[str, object] = {
        "kind": home.kind.value,
        "made": home.made.value,
        **_location_document(home.at),
    }
    if home.builds is not None:
        document["builds"] = home.builds
    if home.via:
        document["via"] = list(home.via)
    return document


def _guarantor_document(guarantor: GuarantorTrace) -> dict[str, object]:
    document: dict[str, object] = {"kind": guarantor.kind.value}
    if guarantor.declarations:
        document["declarations"] = [_location_document(at) for at in guarantor.declarations]
    if guarantor.checks:
        document["checks"] = list(guarantor.checks)
    return document


def _location_document(at: Location) -> dict[str, str]:
    return {"file": at.file, "symbol": at.symbol}
