"""The Context model (ADR-0026, as amended) as typed values, parsed once from its YAML documents.

`load_context_model` is the shell that reads a `context-model/` directory;
`parse_context_model` decides. A model is read against its schema in one of
two modes: the strict mode, which the Translation and the generator read,
demands every part the schema marks for the close; the draft mode, mid-storm,
lets such a part be missing, and the typed value then holds it empty or as
None. The cross-element constraints are not checked here.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, TypeIs, cast

from payload.programs.files import read_yaml
from payload.programs.names import pascal
from payload.programs.schemas import Definition, Mode, ModelInvalidError, findings

if TYPE_CHECKING:
    from pathlib import Path

SCHEMA = "context-model.schema.json"
DIRECTORY = "context-model"
CONTEXT_FILE = "context.yml"
NEXT_IDS = "the next ids are"
CLOCK_READS = "the clock reads"
INPUTS = "the inputs are"
FROM_THE_ACTOR = "from the Actor"

# One document's raw mapping, as the schema has already shaped it.
type _Doc = Mapping[str, Any]

type Datum = str | Mapping[str, Datum] | Sequence[Datum]
"""One example value: text as the outside would write it, a value's attributes by name, or a list.

A list's items are in order (ADR-0087); a list given directly inside a list is
the model check's to refuse.
"""

type Data = Mapping[str, Datum]
"""Example values by field name."""


def is_list(datum: Datum) -> TypeIs[Sequence[Datum]]:
    """Whether an example value is a list: neither text nor a value with attributes."""
    return not isinstance(datum, str | Mapping)


class BoardMark(StrEnum):
    """The clock's or the id generator's glyph carried onto a field."""

    CLOCK = "clock"
    ID_GENERATOR = "id generator"


@dataclass(frozen=True)
class FromTheActor:
    """A command field the Actor supplies: its identity or one of its acts-for names."""

    binds: str


type Mark = BoardMark | FromTheActor


@dataclass(frozen=True)
class Actor:
    """A business role with its own identity field and the names of what it acts for."""

    name: str
    identity: str | None
    acts_for: tuple[str, ...]


@dataclass(frozen=True)
class Command:
    """A command sticky: its name, the actors allowed to issue it, its fields and their marks.

    `calls` names the domain services of its context its decide calls (ADR-0063),
    a grouping in the domain's language rather than design; a command an
    external system fulfils has no decide, so it calls none.
    """

    name: str
    actors: tuple[str, ...]
    fields: tuple[str, ...]
    marks: Mapping[str, Mark] = field(default_factory=dict)
    calls: tuple[str, ...] = ()


@dataclass(frozen=True)
class Event:
    """A domain event: its field names and the marks on those the clock or id generator produce."""

    name: str
    fields: tuple[str, ...]
    marks: Mapping[str, Mark] = field(default_factory=dict)

    @property
    def id_generated(self) -> frozenset[str]:
        """The fields the id generator produces."""
        return frozenset(f for f, mark in self.marks.items() if mark is BoardMark.ID_GENERATOR)


@dataclass(frozen=True)
class Invariant:
    """A truth about an aggregate, stated once and referenced by name from invariant Rules."""

    name: str
    statement: str | None


@dataclass(frozen=True)
class Lifecycle:
    """An aggregate's stages: allowed-in per command and moves-to per event (ADR-0053)."""

    states: tuple[str, ...]
    initial: str | None
    allowed_in: Mapping[str, tuple[str, ...]]
    moves_to: Mapping[str, str]


@dataclass(frozen=True)
class Aggregate:
    """An aggregate with its identity field, responsibilities, invariants, commands and events."""

    name: str
    identity: str | None
    responsibilities: tuple[str, ...]
    invariants: tuple[Invariant, ...]
    commands: tuple[Command, ...]
    events: tuple[Event, ...]
    lifecycle: Lifecycle | None = None


@dataclass(frozen=True)
class ReadModel:
    """The information a decision needs: its fields, their marks and its readers."""

    name: str
    fields: tuple[str, ...]
    readers: tuple[str, ...]
    marks: Mapping[str, Mark] = field(default_factory=dict)


@dataclass(frozen=True)
class Policy:
    """Whenever its trigger events, then its one command, consulting a read model or none."""

    name: str
    triggers: tuple[str, ...]
    issues: str | None
    consults: str | None


@dataclass(frozen=True)
class DomainService:
    """A stateless operation of the model: its inputs and its result by field name."""

    name: str
    inputs: tuple[str, ...]
    result: tuple[str, ...]


@dataclass(frozen=True)
class ExternalSystem:
    """The pink sticky: the commands it fulfils, the events it triggers, the commands it issues."""

    name: str
    fulfils: tuple[Command, ...]
    triggers: tuple[Event, ...]
    issues: tuple[str, ...]


@dataclass(frozen=True)
class ConsumedEvent:
    """An event of another context, with the field names this context sees."""

    name: str
    source: str | None
    fields: tuple[str, ...]


@dataclass(frozen=True)
class Advisory:
    """An advisory rule, unenforced, keyed by the Spec it belongs to."""

    spec: str
    rule: str


@dataclass(frozen=True)
class ScopedAdvisory:
    """An `advisory` entry with the name of the context whose model holds it."""

    context: str
    advisory: Advisory


class HotSpotKind(StrEnum):
    """What kind of question a Hot spot holds (ADR-0041)."""

    UNSURE = "unsure"
    DISAGREEMENT = "disagreement"
    RISK = "risk"
    BRANCH = "branch"
    ASSUMPTION = "assumption"


class Basis(StrEnum):
    """What a Hot spot's raiser rests it on (ADR-0037)."""

    GIVEN = "given"
    BELIEF = "belief"
    SUSPICION = "suspicion"


@dataclass(frozen=True)
class Raised:
    """The storm that raised a Hot spot: its feature and its date."""

    feature: str
    date: str


@dataclass(frozen=True)
class HotSpot:
    """An open Hot spot in ADR-0041's format."""

    name: str
    question: str
    kind: HotSpotKind
    about: tuple[str, ...]
    raised_by: str
    basis: Basis
    basis_detail: str
    why: str
    answer_by: str
    boundary: bool
    raised: Raised
    ticket: int | None = None


@dataclass(frozen=True)
class GivenEvent:
    """A past event of a Given, with its data."""

    event: str
    data: Data


@dataclass(frozen=True)
class NextIds:
    """A Given that fixes the ids the id generator produces next."""

    ids: tuple[str, ...]


@dataclass(frozen=True)
class ClockReads:
    """A Given that fixes the instant the clock reads."""

    instant: str


@dataclass(frozen=True)
class Inputs:
    """A domain-service Scenario's Given: the inputs, as data."""

    data: Data


type Given = GivenEvent | NextIds | ClockReads | Inputs


@dataclass(frozen=True)
class Issuer:
    """The Actor of a When, or the reader of a read-model Scenario, with its data."""

    name: str
    data: Data


@dataclass(frozen=True)
class CommandWhen:
    """A command issued, with its actor when it has one, and the command's data."""

    command: str
    actor: Issuer | None
    data: Data


@dataclass(frozen=True)
class ServiceWhen:
    """A domain service called."""

    service: str


type When = CommandWhen | ServiceWhen


@dataclass(frozen=True)
class EventOutcome:
    """One event of a Scenario's Then, with its data."""

    event: str
    data: Data


@dataclass(frozen=True)
class Recorded:
    """A Then that records events."""

    events: tuple[EventOutcome, ...]


@dataclass(frozen=True)
class Rejected:
    """A Then that refuses the command, naming its reason with optional data."""

    reason: str
    data: Data


# The Input gate's two refusals, as a Scenario's reason reads in PascalCase.
INVALID_INPUT = "InvalidInput"
NOT_AUTHORISED = "NotAuthorised"


def gate_refusal(then: object) -> bool:
    """Whether a Then is one of the Input gate's two refusals: invalid input or not authorised."""
    return isinstance(then, Rejected) and pascal(then.reason) in {INVALID_INPUT, NOT_AUTHORISED}


@dataclass(frozen=True)
class Issued:
    """A policy's Then: the command it issues with its data, or None when it issues nothing."""

    command: str | None
    data: Data


@dataclass(frozen=True)
class Rows:
    """A read model's Then: its rows."""

    rows: tuple[Data, ...]


@dataclass(frozen=True)
class Result:
    """A domain service's Then: its result."""

    data: Data


type Then = Recorded | Rejected | Issued | Rows | Result


@dataclass(frozen=True)
class Scenario:
    """One example under a Rule: its title, Given, When or reader, and Then."""

    title: str
    given: tuple[Given, ...]
    when: When | None
    then: Then | None
    reader: Issuer | None = None

    @property
    def command_when(self) -> CommandWhen | None:
        """The When when it issues a command, else None."""
        return self.when if isinstance(self.when, CommandWhen) else None

    @property
    def next_ids(self) -> tuple[str, ...]:
        """The ids the Given fixes the id generator to produce, in order."""
        return tuple(id_ for g in self.given if isinstance(g, NextIds) for id_ in g.ids)


class RuleCategory(StrEnum):
    """A Rule's category (ADR-0040)."""

    HAPPY_PATH = "happy path"
    ALTERNATIVE_PATH = "alternative path"
    INVARIANT = "invariant"
    VALIDATION = "validation"
    POLICY = "policy"


class GuarantorKind(StrEnum):
    """What holds a Rule its Scenarios can only illustrate (ADR-0025)."""

    DECLARED_CONSTRAINT = "declared constraint"
    CODE_MODEL_CONSTRAINT = "Code-model constraint"
    ENFORCEMENT_CHECK = "enforcement check"
    ILLUSTRATED_ONLY = "illustrated only"


@dataclass(frozen=True)
class Guarantor:
    """A Rule's Guarantor: its kind and, where the Storm gave one, its detail."""

    kind: GuarantorKind
    detail: str | None


@dataclass(frozen=True)
class Rule:
    """A named Rule of one category: a statement, or for an invariant Rule its invariant's name."""

    name: str
    category: RuleCategory
    statement: str | None
    scenarios: tuple[Scenario, ...]
    invariant: str | None = None
    guarantor: Guarantor | None = None


@dataclass(frozen=True)
class Slice:
    """One element with its behaviour: its stories and Rules, named by the element.

    `source` is its file, relative to `context-model/`, such as `slices/register-room.yml`.
    """

    name: str
    stories: tuple[str, ...]
    rules: tuple[Rule, ...]
    source: str

    @property
    def ruled_scenarios(self) -> tuple[tuple[Rule, Scenario], ...]:
        """Each Scenario with the Rule it sits under, in file order."""
        return tuple((rule, scenario) for rule in self.rules for scenario in rule.scenarios)


@dataclass(frozen=True)
class Ungrouped:
    """Commands and events not yet grouped under an aggregate or an external system."""

    commands: tuple[Command, ...] = ()
    events: tuple[Event, ...] = ()


@dataclass(frozen=True)
class ContextModel:
    """One bounded context's Context model: `context.yml` plus its Slices in file-name order."""

    name: str
    actors: tuple[Actor, ...]
    aggregates: tuple[Aggregate, ...]
    slices: tuple[Slice, ...]
    read_models: tuple[ReadModel, ...] = ()
    policies: tuple[Policy, ...] = ()
    domain_services: tuple[DomainService, ...] = ()
    external_systems: tuple[ExternalSystem, ...] = ()
    consumed_events: tuple[ConsumedEvent, ...] = ()
    time_triggered_events: tuple[Event, ...] = ()
    ungrouped: Ungrouped = Ungrouped()
    advisory: tuple[Advisory, ...] = ()
    hot_spots: tuple[HotSpot, ...] = ()
    journeys: tuple[str, ...] = ()

    def invariant(self, name: str) -> Invariant | None:
        """Return the aggregate invariant named `name`, or None when no aggregate states it."""
        for aggregate in self.aggregates:
            for invariant in aggregate.invariants:
                if invariant.name == name:
                    return invariant
        return None


@dataclass(frozen=True)
class ContextModelDocuments:
    """The raw documents of a `context-model/` directory, each Slice keyed by its path."""

    context: object
    slices: Mapping[str, object]


def read_documents(home: Path) -> ContextModelDocuments:
    """Read the `context-model/` directory at the context's home, parsing nothing."""
    directory = home / DIRECTORY
    slices = {
        path.relative_to(directory).as_posix(): read_yaml(path)
        for path in sorted((directory / "slices").glob("*.yml"))
    }
    return ContextModelDocuments(read_yaml(directory / CONTEXT_FILE), slices)


def load_context_model(home: Path, mode: Mode = Mode.STRICT) -> ContextModel:
    """Read and parse the `context-model/` directory at the context's home in `mode`."""
    return parse_context_model(read_documents(home), mode)


def check_documents(documents: ContextModelDocuments, mode: Mode) -> tuple[str, ...]:
    """Return every place a document misfits the schema in `mode`, each naming its file."""
    found = findings(documents.context, Definition(SCHEMA, "context", mode), CONTEXT_FILE)
    for source in sorted(documents.slices):
        slice_ = documents.slices[source]
        found += findings(slice_, Definition(SCHEMA, "slice", mode), source)
    return found


def parse_context_model(documents: ContextModelDocuments, mode: Mode = Mode.STRICT) -> ContextModel:
    """Validate every document against the schema in `mode` and return the typed model.

    Raises:
        ModelInvalidError: a document does not fit the schema in `mode`; names its file.
    """
    found = check_documents(documents, mode)
    if found:
        raise ModelInvalidError(found[0])
    context = cast("_Doc", documents.context)
    slices = cast("Mapping[str, _Doc]", documents.slices)
    return ContextModel(
        name=context["context"],
        actors=tuple(_actor(a) for a in context.get("actors", ())),
        aggregates=tuple(_aggregate(a) for a in context.get("aggregates", ())),
        slices=tuple(_slice(source, slices[source]) for source in sorted(slices)),
        read_models=tuple(_read_model(r) for r in context.get("read_models", ())),
        policies=tuple(_policy(p) for p in context.get("policies", ())),
        domain_services=tuple(_domain_service(s) for s in context.get("domain_services", ())),
        external_systems=tuple(_external(s) for s in context.get("external_systems", ())),
        consumed_events=tuple(_consumed(e) for e in context.get("consumed_events", ())),
        time_triggered_events=tuple(_event(e) for e in context.get("time_triggered_events", ())),
        ungrouped=_ungrouped(context.get("ungrouped", {})),
        advisory=tuple(Advisory(a["spec"], a["rule"]) for a in context.get("advisory", ())),
        hot_spots=tuple(parse_hot_spot(h) for h in context.get("hot_spots", ())),
        journeys=_tuple(context, "journeys"),
    )


def _tuple(document: _Doc, key: str) -> tuple[str, ...]:
    return tuple(document.get(key, ()))


def _consumed(document: _Doc) -> ConsumedEvent:
    return ConsumedEvent(document["name"], document.get("source"), _tuple(document, "fields"))


def _actor(document: _Doc) -> Actor:
    return Actor(document["name"], document.get("identity"), _tuple(document, "acts_for"))


def _marks(document: _Doc) -> dict[str, Mark]:
    marks: Mapping[str, Any] = document.get("marks", {})
    return {
        name: FromTheActor(mark[FROM_THE_ACTOR]) if isinstance(mark, dict) else BoardMark(mark)
        for name, mark in marks.items()
    }


def _command(document: _Doc) -> Command:
    return Command(
        document["name"],
        _tuple(document, "actors"),
        _tuple(document, "fields"),
        _marks(document),
        _tuple(document, "calls"),
    )


def _event(document: _Doc) -> Event:
    return Event(document["name"], _tuple(document, "fields"), _marks(document))


def _aggregate(document: _Doc) -> Aggregate:
    lifecycle = document.get("lifecycle")
    return Aggregate(
        name=document["name"],
        identity=document.get("identity"),
        responsibilities=_tuple(document, "responsibilities"),
        invariants=tuple(
            Invariant(i["name"], i.get("statement")) for i in document.get("invariants", ())
        ),
        commands=tuple(_command(c) for c in document.get("commands", ())),
        events=tuple(_event(e) for e in document.get("events", ())),
        lifecycle=_lifecycle(lifecycle) if lifecycle is not None else None,
    )


def _lifecycle(document: _Doc) -> Lifecycle:
    allowed_in: Mapping[str, list[str]] = document.get("allowed_in", {})
    return Lifecycle(
        states=_tuple(document, "states"),
        initial=document.get("initial"),
        allowed_in={command: tuple(states) for command, states in allowed_in.items()},
        moves_to=dict(document.get("moves_to", {})),
    )


def _read_model(document: _Doc) -> ReadModel:
    return ReadModel(
        document["name"], _tuple(document, "fields"), _tuple(document, "readers"), _marks(document)
    )


def _policy(document: _Doc) -> Policy:
    return Policy(
        document["name"],
        _tuple(document, "triggers"),
        document.get("issues"),
        document.get("consults"),
    )


def _domain_service(document: _Doc) -> DomainService:
    return DomainService(document["name"], _tuple(document, "inputs"), _tuple(document, "result"))


def _external(document: _Doc) -> ExternalSystem:
    return ExternalSystem(
        name=document["name"],
        fulfils=tuple(_command(c) for c in document.get("fulfils", ())),
        triggers=tuple(_event(e) for e in document.get("triggers", ())),
        issues=_tuple(document, "issues"),
    )


def _ungrouped(document: _Doc) -> Ungrouped:
    return Ungrouped(
        tuple(_command(c) for c in document.get("commands", ())),
        tuple(_event(e) for e in document.get("events", ())),
    )


def parse_hot_spot(document: Mapping[str, Any]) -> HotSpot:
    """Return the Hot spot a document in ADR-0041's format holds, as its schema has shaped it."""
    raised = document["raised"]
    return HotSpot(
        name=document["name"],
        question=document["question"],
        kind=HotSpotKind(document["kind"]),
        about=tuple(document["about"]),
        raised_by=document["raised_by"],
        basis=Basis(document["basis"]),
        basis_detail=document["basis_detail"],
        why=document["why"],
        answer_by=document["answer_by"],
        boundary=document["boundary"],
        raised=Raised(raised["feature"], raised["date"]),
        ticket=document.get("ticket"),
    )


def _slice(source: str, document: _Doc) -> Slice:
    return Slice(
        document["slice"],
        _tuple(document, "stories"),
        tuple(_rule(r) for r in document.get("rules", ())),
        source,
    )


def _rule(document: _Doc) -> Rule:
    guarantor = document.get("guarantor")
    return Rule(
        name=document["name"],
        category=RuleCategory(document["category"]),
        statement=document.get("statement"),
        scenarios=tuple(_scenario(s) for s in document.get("scenarios", ())),
        invariant=document.get("invariant"),
        guarantor=_guarantor(guarantor) if guarantor else None,
    )


def _guarantor(document: _Doc) -> Guarantor:
    return Guarantor(GuarantorKind(document["kind"]), document.get("detail"))


def _scenario(document: _Doc) -> Scenario:
    when = document.get("when")
    then = document.get("then")
    reader = document.get("reader")
    return Scenario(
        title=document["title"],
        given=tuple(_given(g) for g in document.get("given", ())),
        when=_when(when) if when is not None else None,
        then=_then(then) if then is not None else None,
        reader=_issuer(reader) if reader is not None else None,
    )


def _data(document: _Doc) -> dict[str, Datum]:
    return dict(document.get("data", {}))


def _issuer(document: _Doc) -> Issuer:
    return Issuer(document["name"], _data(document))


def _given(document: _Doc) -> Given:
    if "event" in document:
        return GivenEvent(document["event"], _data(document))
    if NEXT_IDS in document:
        return NextIds(tuple(document[NEXT_IDS]))
    if CLOCK_READS in document:
        return ClockReads(document[CLOCK_READS])
    return Inputs(dict(document[INPUTS]))


def _when(document: _Doc) -> When:
    if "service" in document:
        return ServiceWhen(document["service"])
    actor = document.get("actor")
    return CommandWhen(
        document["command"], _issuer(actor) if actor is not None else None, _data(document)
    )


def _then(document: _Doc) -> Then:
    # The schema admits exactly one shape key per Then.
    ((shape, value),) = document.items()
    return _THEN_SHAPES[shape](value)


def _recorded(events: list[_Doc]) -> Then:
    return Recorded(tuple(EventOutcome(e["event"], _data(e)) for e in events))


def _rejected(rejected: _Doc) -> Then:
    return Rejected(rejected["reason"], _data(rejected))


def _issued(issued: _Doc | str) -> Then:
    if isinstance(issued, str):
        return Issued(None, {})
    return Issued(issued["command"], _data(issued))


def _rows(rows: list[_Doc]) -> Then:
    return Rows(tuple(dict(row) for row in rows))


def _result(result: _Doc) -> Then:
    return Result(dict(result))


_THEN_SHAPES: Mapping[str, Callable[[Any], Then]] = MappingProxyType(
    {
        "events": _recorded,
        "rejected": _rejected,
        "issued": _issued,
        "rows": _rows,
        "result": _result,
    }
)
