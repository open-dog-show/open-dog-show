"""An aggregate's commands (ADR-0027 rows 2, 6, 7, 9, 14 and 15, ADR-0042, ADR-0063, ADR-0084).

Mechanical: a command that does not carry its aggregate's identity creates
the aggregate and draws the identity from the id generator port, and a
command draws from it too each other field an event it records marks as the
id generator's, such as a member's identity, a field the handler fills and
the actor never sends; its actors, its fields typed, each field the Actor
binds, the domain services its decide calls and its Slice's Rules are copied;
each reason a Scenario refuses it with, other than the Input gate's two and
the lifecycle guard's, is a rejection under that Scenario's Rule, its payload
the refusal's data typed.

Its Existence checks are mechanical too (`existence`, ADR-0078), and the
events that start the aggregate a check loads are read by that check.

Two Holes. A Decision model is needed where a Scenario's Given holds an event
of the context that is not the history of the instance the When targets, nor
read by an Existence check; one Hole per command and such event confirms its
key, the candidate being the event's fields whose values coincide with the
command's in every Scenario that refuses the command, and declares the state
the decision reads. Every such event has a key: HAR-GATE-DMCOV fails a spanning
event the handler never reads, so "not needed" is no option. The exposure
default, a command with an actor or one an external system issues exposed and
any other not, is the other.

Another aggregate's lifecycle joins the Decision model with no Hole (ADR-0081):
where the model reads, under a key that holds that aggregate's identity, an
event its lifecycle moves on or that starts it, the state also holds the
lifecycle, in a field named for the aggregate and the lifecycle's field, which
the generator sets from moves-to.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.code_model import (
    ID_GENERATOR_PORT,
    CodeCommand,
    DecisionEvent,
    DecisionLifecycle,
    DecisionModel,
    Rejection,
)
from payload.programs.context_model import (
    CommandWhen,
    FromTheActor,
    GivenEvent,
    Rejected,
    gate_refusal,
)
from payload.programs.names import camel
from payload.programs.translation import choices
from payload.programs.translation.existence import Existence
from payload.programs.translation.holes import EvidenceKind, Hole, HoleKind, evidence
from payload.programs.translation.lifecycle import STATUS_FIELD
from payload.programs.translation.refusals import NotDerivedError

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from payload.programs.code_model import TypedField
    from payload.programs.context_model import Aggregate, Command, Data, Rule, Scenario, Slice
    from payload.programs.translation.drafting import Drafting
    from payload.programs.translation.holes import Choice

EXPOSED = "exposed"
NOT_EXPOSED = "not exposed"


@dataclass(frozen=True)
class _Span:
    """A Given event of a command Scenario that is not the target instance's history."""

    rule: Rule
    scenario: Scenario
    given: GivenEvent
    values: Data
    """The command's values: its data with the fields the Actor binds."""


@dataclass(frozen=True)
class Commands:
    """Derives the commands of one aggregate, whose lifecycle guard refuses with `guard`."""

    drafting: Drafting
    aggregate: Aggregate
    guard: str | None

    def command(self, command: Command) -> CodeCommand:
        """Return the command's declaration, raising its Decision-model and exposure Holes.

        Raises:
            NotDerivedError: the command has no Slice.
        """
        slice_ = self.drafting.slice_of(command.name)
        if slice_ is None:
            msg = f"command {command.name!r} has no Slice file"
            raise NotDerivedError(msg)
        creates = self.aggregate.identity not in command.fields
        drawn = self.drawn(command)
        checks = Existence(self.drafting, self.aggregate, self.guard).checks(command, slice_)
        read_by_checks = frozenset(event for found in checks for event in found.reads)
        return CodeCommand(
            name=command.name,
            slice=slice_.name,
            creates=creates,
            actors=command.actors,
            fields=self.drafting.types.all_of((*command.fields, *drawn)),
            ports=(ID_GENERATOR_PORT,) if creates or drawn else (),
            rules=tuple(rule.name for rule in slice_.rules),
            exposed=self.exposed(command),
            from_actor=_bindings(command),
            from_id_generator=drawn,
            services=command.calls,
            decision_model=self.decision_model(command, slice_, read_by_checks),
            rejections=self.rejections(slice_),
            existence_checks=tuple(found.check for found in checks),
        )

    def drawn(self, command: Command) -> tuple[str, ...]:
        """Return each field the handler draws from the id generator, in the events' order.

        Each is a field an event the command records marks as the id
        generator's, but for the identity a creating command draws already and
        a field the command sends, which `id-mark-sent` refuses (ADR-0084).
        """
        recorded = self.drafting.board.recorded_by(command.name)
        marked = (
            f
            for e in self.aggregate.events
            if e.name in recorded
            for f in e.fields
            if f in e.id_generated
        )
        sent = {*command.fields, self.aggregate.identity}
        return tuple(dict.fromkeys(f for f in marked if f not in sent))

    def rejections(self, slice_: Slice) -> tuple[Rejection, ...]:
        """Return one rejection per reason the Slice's Scenarios refuse with, under its Rule."""
        found: dict[str, Rejection] = {}
        for rule, scenario in slice_.ruled_scenarios:
            then = scenario.then
            if not isinstance(then, Rejected) or gate_refusal(then) or then.reason == self.guard:
                continue
            fields = self.drafting.types.all_of(then.data)
            found.setdefault(then.reason, Rejection(then.reason, rule.name, fields))
        return tuple(found.values())

    def exposed(self, command: Command) -> bool:
        """Raise the exposure Hole and return whether the command is exposed."""
        hole = Hole(
            element=command.name,
            kind=HoleKind.EXPOSURE,
            options=(EXPOSED, NOT_EXPOSED),
            candidate=EXPOSED if command.actors or self.issued_outside(command) else NOT_EXPOSED,
            evidence=evidence(EvidenceKind.ELEMENT, [command.name]),
            inputs=command.actors,
        )
        return choices.text(self.drafting.judge.choose(hole), hole) == EXPOSED

    def issued_outside(self, command: Command) -> bool:
        """Whether an external system issues the command, which exposes it (ADR-0028)."""
        systems = self.drafting.board.model.external_systems
        return any(command.name in system.issues for system in systems)

    def decision_model(
        self, command: Command, slice_: Slice, read_by_checks: frozenset[str]
    ) -> DecisionModel | None:
        """Raise a key Hole per spanning event and return the Decision model, None for none.

        An event in `read_by_checks` is read by an Existence check, so it spans nothing here.
        """
        spans: dict[str, list[_Span]] = {}
        for span in self.spans(command, slice_):
            if span.given.event not in read_by_checks:
                spans.setdefault(span.given.event, []).append(span)
        events: list[DecisionEvent] = []
        states: dict[str, TypedField] = {}
        for event, shown in spans.items():
            hole = self.key_hole(command, event, tuple(shown))
            decided = choices.mapping(self.drafting.judge.choose(hole), hole)
            state = choices.typed_fields(decided.get("state", []), hole)
            states.update({f.field: f for f in state})
            key = choices.renames(decided["key"], hole)
            evolve = choices.renames(decided.get("evolve", {}), hole)
            events.append(DecisionEvent(event, key, dict(evolve)))
        if not events:
            return None
        return DecisionModel(tuple(states.values()), tuple(events), self.lifecycles(events))

    def lifecycles(self, events: list[DecisionEvent]) -> tuple[DecisionLifecycle, ...]:
        """Return each other aggregate's lifecycle the read events move, once, in event order.

        An event moves it when that lifecycle moves on it or it starts the
        aggregate, and is read under a key that holds the aggregate's identity.
        """
        found: dict[str, DecisionLifecycle] = {}
        for read in events:
            owner = self.drafting.board.event_owners.get(read.event)
            if owner is None or owner.name == self.aggregate.name or owner.lifecycle is None:
                continue
            moving = {*owner.lifecycle.moves_to, *self.drafting.starting_events(owner)}
            if read.event in moving and owner.identity in read.key:
                field = camel(f"{owner.name} {STATUS_FIELD}")
                found.setdefault(owner.name, DecisionLifecycle(owner.name, field))
        return tuple(found.values())

    def spans(self, command: Command, slice_: Slice) -> Iterator[_Span]:
        """Yield every Given event of the command's Scenarios that is not its target's history."""
        identity = self.aggregate.identity or ""
        for rule, scenario in slice_.ruled_scenarios:
            when = scenario.when
            if not isinstance(when, CommandWhen) or when.command != command.name:
                continue
            values = {**when.data, **_bound_values(command, when)}
            target = when.data.get(identity)
            for given in scenario.given:
                if isinstance(given, GivenEvent) and self.spanning(given, target):
                    yield _Span(rule, scenario, given, values)

    def spanning(self, given: GivenEvent, target: object) -> bool:
        """Whether a Given event belongs to another instance or another element than the target."""
        owner = self.drafting.board.event_owners.get(given.event)
        if owner is None or owner.name != self.aggregate.name:
            return True
        return target is None or given.data.get(self.aggregate.identity or "") != target

    def key_hole(self, command: Command, event: str, shown: tuple[_Span, ...]) -> Hole:
        """Return the key Hole of one spanning event, its candidate the coinciding fields.

        The candidate's state is one field the event sets under its own name: its
        aggregate's identity, or else its first key field or its first field. A
        decision sees a selected event only through the state its evolve sets.
        """
        known = self.drafting.board.events.get(event)
        fields = known.fields if known is not None else tuple(shown[0].given.data)
        refusing = tuple(s for s in shown if _refuses(s.scenario))
        coinciding = _coinciding(fields, refusing or shown)
        held = self.held(event, fields, coinciding)
        typed = self.drafting.types.of(held)
        candidate: Choice = {
            "key": {f: f for f in coinciding},
            "state": [{"field": typed.field, "type": typed.type}],
            "evolve": {held: held},
        }
        return Hole(
            element=f"{command.name}: {event}",
            kind=HoleKind.DECISION_KEY,
            options=fields,
            candidate=candidate,
            evidence=(
                *evidence(EvidenceKind.EVENT, [event]),
                *evidence(EvidenceKind.RULE, (s.rule.name for s in shown)),
                *evidence(EvidenceKind.SCENARIO, (s.scenario.title for s in shown)),
            ),
            inputs=coinciding,
        )

    def held(self, event: str, fields: tuple[str, ...], key: tuple[str, ...]) -> str:
        """Return the field the candidate's state holds of a spanning event; see `key_hole`."""
        owner = self.drafting.board.event_owners.get(event)
        identity = owner.identity if owner is not None else None
        if identity is not None and identity in fields:
            return identity
        return (*key, *fields)[0]


def _bindings(command: Command) -> Mapping[str, str]:
    return {f: mark.binds for f, mark in command.marks.items() if isinstance(mark, FromTheActor)}


def _bound_values(command: Command, when: CommandWhen) -> Data:
    actor = when.actor.data if when.actor is not None else {}
    return {f: actor[binds] for f, binds in _bindings(command).items() if binds in actor}


def _refuses(scenario: Scenario) -> bool:
    return isinstance(scenario.then, Rejected) and not gate_refusal(scenario.then)


def _coinciding(fields: tuple[str, ...], shown: tuple[_Span, ...]) -> tuple[str, ...]:
    """Return the event's fields whose value equals the command's in every span shown."""
    return tuple(
        f
        for f in fields
        if all(f in s.values and s.given.data.get(f) == s.values[f] for s in shown)
    )
