"""The context's other elements (ADR-0027 rows 7, 10 and 11, ADR-0028, ADR-0062, ADR-0063).

Mechanical: the id generator port where an event marks an id generated or a
Given fixes the next ids, and a recording port per command an external system
fulfils, its fields as input; each domain service with its Slice; a read
model's sources, the Given events of its Scenarios that carry its whole key,
mapped by field name, after Dilger's completeness check returns a field no
Given event carries to the Storm; a policy's mapping, each field of the command
it issues from the trigger's same-named field.

A Given event that lacks a field of the key names no row, so it is no source:
the dogfood's Scenario "The one where rooms are registered and none is booked"
gives `Room registered` and expects no row, as its Rule says, "Before the first
booking the room bookings list nothing, however many rooms are registered"
(#345). Updating the rows such an event selects by part of their key is a
construct no Scenario has asked for. A key that leaves a field to no source
makes a Code model the model check refuses as `read-model-field-untraced`.

A source that carries the key and only some fields updates those fields on the
row its key names, and leaves the rest as they were: the dogfood's "The one
where the Garden Room grows to sixteen" gives `Room registered` then `Capacity
changed` and expects the one `room-1` row at capacity 16, as its Rule says, "A
room whose capacity changed is listed at its new capacity and price a day"
(#390). When no row has its key, it adds none, for it cannot fill the fields
it does not carry. No Scenario gives such an event before its row, and none
can: a room's capacity is changed only once it is registered, and never once
it is withdrawn, as "The one where the withdrawn Garden Room is changed to
seat sixteen" is rejected `Room not bookable`. A source
that carries the key alone, such as `Room withdrawn`, sets nothing: it stays a
source only so that the read model's projection Fill takes its event, for
what its Rule asks, "A room leaves Room availability once it is withdrawn", no
mapping states. The generator refuses one on a read model with no Filled
projection; the Fill takes each source's event and the row its key names
once the mapping is applied (#391).

Holes: a read model's key, its candidate the fields whose values tell the rows
apart in every Then; a policy's form, when a Scenario's Given holds more than
its triggers and the history of the issued command's aggregate; and a policy's
condition, when a Scenario issues nothing: the domain service whose boolean
result decides it, declared here as the policy's design, with its inputs.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.code_model import (
    ID_GENERATOR_PORT,
    DomainService,
    Policy,
    PolicyCondition,
    Port,
    PortKind,
    Primitive,
    ReadModel,
    ReadModelSource,
    TypedField,
    ValueType,
)
from payload.programs.context_constraints import read_models
from payload.programs.context_model import BoardMark, ClockReads, GivenEvent, Issued, Rows
from payload.programs.names import pascal
from payload.programs.translation import choices
from payload.programs.translation.holes import EvidenceKind, Hole, HoleKind, evidence
from payload.programs.translation.refusals import NotDerivedError, SliceReturnedError

if TYPE_CHECKING:
    from collections.abc import Iterator

    from payload.programs.context_model import Data, Rule, Scenario
    from payload.programs.context_model import Policy as StormedPolicy
    from payload.programs.context_model import ReadModel as StormedReadModel
    from payload.programs.translation.drafting import Drafting
    from payload.programs.translation.holes import Evidence

STATELESS = "stateless"
READS_ITS_READ_MODEL = "reads its read model"
PROCESS = "process"


@dataclass(frozen=True)
class Condition:
    """A policy's condition with the domain service and the value type it declares."""

    condition: PolicyCondition
    service: DomainService
    result: ValueType


@dataclass(frozen=True)
class Elements:
    """Derives the context's ports, domain services, read models and policies."""

    drafting: Drafting

    def ports(self) -> tuple[Port, ...]:
        """Return the id generator port where one is needed, then each recording port.

        Raises:
            NotDerivedError: the context reads a clock, whose port is not derived yet.
        """
        model = self.drafting.board.model
        scenarios = tuple(self.scenarios())
        clocked = any(
            BoardMark.CLOCK in e.marks.values() for a in model.aggregates for e in a.events
        )
        if clocked or any(isinstance(g, ClockReads) for s in scenarios for g in s.given):
            msg = f"{model.name!r} reads the clock, whose port is not derived yet"
            raise NotDerivedError(msg)
        marked = any(e.id_generated for a in model.aggregates for e in a.events)
        fixed = any(s.next_ids for s in scenarios)
        controlling = (Port(ID_GENERATOR_PORT, PortKind.CONTROLLING),) if marked or fixed else ()
        recording = tuple(
            Port(c.name, PortKind.RECORDING, s.name, self.drafting.types.all_of(c.fields))
            for s in model.external_systems
            for c in s.fulfils
        )
        return controlling + recording

    def scenarios(self) -> Iterator[Scenario]:
        """Yield every Scenario of the context."""
        for slice_ in self.drafting.board.model.slices:
            yield from (scenario for _rule, scenario in slice_.ruled_scenarios)

    def domain_services(self) -> tuple[DomainService, ...]:
        """Return each domain service the Context model declares, with its Slice."""
        types = self.drafting.types
        return tuple(
            DomainService(
                name=s.name,
                inputs=types.all_of(s.inputs),
                result=types.all_of(s.result),
                slice=s.name if self.drafting.slice_of(s.name) else None,
                rules=self.drafting.rules_of(s.name),
            )
            for s in self.drafting.board.model.domain_services
        )

    def read_model(self, read_model: StormedReadModel) -> ReadModel:
        """Return the read model, raising its key Hole, with each source that carries its key.

        Raises:
            SliceReturnedError: a read-model field no source event carries.
        """
        ruled = self.ruled(read_model.name)
        sources = self.sources(read_model, ruled)
        hole = Hole(
            element=read_model.name,
            kind=HoleKind.READ_MODEL_KEY,
            options=read_model.fields,
            candidate={"key": list(_telling(read_model.fields, ruled))},
            evidence=_ruled_evidence(ruled),
            inputs=_telling(read_model.fields, ruled),
        )
        chosen = choices.mapping(self.drafting.judge.choose(hole), hole)
        key = choices.names(chosen["key"], hole)
        return ReadModel(
            name=read_model.name,
            key=key,
            fields=self.drafting.types.all_of(read_model.fields),
            readers=read_model.readers,
            sources=_carrying(sources, key),
            project=choices.optional_names(chosen, "project", hole),
            slice=read_model.name if self.drafting.slice_of(read_model.name) else None,
            rules=self.drafting.rules_of(read_model.name),
        )

    def ruled(self, element: str) -> tuple[tuple[Rule, Scenario], ...]:
        """Return each Scenario of the element's Slice with its Rule; none without a Slice."""
        slice_ = self.drafting.slice_of(element)
        return () if slice_ is None else slice_.ruled_scenarios

    def sources(
        self, read_model: StormedReadModel, ruled: tuple[tuple[Rule, Scenario], ...]
    ) -> tuple[ReadModelSource, ...]:
        """Return the Given events of the read model's Scenarios, each mapped by field name.

        The rule is HAR-STORM-08's `read-model-field-unsourced`, read from the
        same `read_models.read_model_sources`, so the two never disagree on the
        events that carry a field; which of them carry the key, chosen by a Hole
        the storm does not see, `read_model` decides.
        """
        sources = read_models.read_model_sources(self.drafting.board, read_model, ruled)
        for name in read_models.unsourced(read_model, sources):
            raise SliceReturnedError(read_model.name, read_models.no_source(name))
        return tuple(ReadModelSource(s.event, {f: f for f in s.fields}) for s in sources)

    def policy(self, policy: StormedPolicy) -> tuple[Policy, Condition | None]:
        """Return the policy, raising its form and condition Holes, with the condition declared.

        Raises:
            NotDerivedError: the policy issues no command, or is chosen to be a process.
            SliceReturnedError: a field of the issued command no trigger carries.
        """
        if policy.issues is None:
            msg = f"policy {policy.name!r} issues no command"
            raise NotDerivedError(msg)
        ruled = self.ruled(policy.name)
        self.refuse_a_process(policy, ruled)
        condition = self.condition(policy, ruled)
        return (
            Policy(
                name=policy.name,
                triggers=policy.triggers,
                issues=policy.issues,
                mapping=self.mapping(policy, policy.issues),
                consults=policy.consults,
                condition=None if condition is None else condition.condition,
                slice=policy.name if self.drafting.slice_of(policy.name) else None,
                rules=self.drafting.rules_of(policy.name),
            ),
            condition,
        )

    def trigger_fields(self, policy: StormedPolicy) -> tuple[str, ...]:
        """Return every field of the policy's trigger events, once."""
        events = self.drafting.board.events
        return tuple(
            dict.fromkeys(f for t in policy.triggers if t in events for f in events[t].fields)
        )

    def mapping(self, policy: StormedPolicy, issues: str) -> dict[str, str]:
        """Return each field of the issued command from the trigger's same-named field."""
        command = self.drafting.board.commands.get(issues)
        fields = () if command is None else command.fields
        carried = self.trigger_fields(policy)
        for name in fields:
            if name not in carried:
                question = f"field {name!r} of {issues!r} is on none of the policy's triggers"
                raise SliceReturnedError(policy.name, question)
        return {name: name for name in fields}

    def refuse_a_process(
        self, policy: StormedPolicy, ruled: tuple[tuple[Rule, Scenario], ...]
    ) -> None:
        """Raise the form Hole where a Given holds more than the trigger; refuse a process."""
        board = self.drafting.board
        target = board.owners.get(policy.issues or "")
        history = set() if target is None else {e.name for e in target.events}
        beyond = [
            g.event
            for _rule, s in ruled
            for g in s.given
            if isinstance(g, GivenEvent)
            and g.event not in policy.triggers
            and g.event not in history
        ]
        if not beyond:
            return
        hole = Hole(
            element=policy.name,
            kind=HoleKind.POLICY_FORM,
            options=(STATELESS, READS_ITS_READ_MODEL, PROCESS),
            candidate=READS_ITS_READ_MODEL if policy.consults else PROCESS,
            evidence=(*evidence(EvidenceKind.EVENT, beyond), *_ruled_evidence(ruled)),
            inputs=tuple(dict.fromkeys(beyond)),
        )
        judge = self.drafting.judge
        if choices.text(judge.choose(hole), hole) == PROCESS and judge.settled(hole):
            msg = f"policy {policy.name!r} is a process, which the Code model does not hold yet"
            raise NotDerivedError(msg)

    def condition(
        self, policy: StormedPolicy, ruled: tuple[tuple[Rule, Scenario], ...]
    ) -> Condition | None:
        """Raise the condition Hole where a Scenario issues nothing; return the condition chosen."""
        if not any(isinstance(s.then, Issued) and s.then.command is None for _r, s in ruled):
            return None
        carried = self.trigger_fields(policy)
        hole = Hole(
            element=policy.name,
            kind=HoleKind.CONDITION,
            options=carried,
            candidate=None,
            evidence=(*evidence(EvidenceKind.EVENT, policy.triggers), *_ruled_evidence(ruled)),
            inputs=carried,
        )
        choice = self.drafting.judge.choose(hole)
        if choice is None:
            return None
        chosen = choices.mapping(choice, hole)
        inputs = choices.renames(chosen["inputs"], hole)
        service = choices.text(chosen["service"], hole)
        named = choices.text(chosen["result"], hole)
        result = TypedField(named, pascal(named))
        typed = tuple(TypedField(i, self.drafting.types.of(f).type) for i, f in inputs.items())
        return Condition(
            PolicyCondition(service, inputs),
            DomainService(service, typed, (result,)),
            ValueType(result.type, Primitive.BOOLEAN),
        )


def _carrying(
    sources: tuple[ReadModelSource, ...], key: tuple[str, ...]
) -> tuple[ReadModelSource, ...]:
    """Return the sources that map every field of the key: only they name a row."""
    return tuple(s for s in sources if all(k in s.mapping for k in key))


def _telling(fields: tuple[str, ...], ruled: tuple[tuple[Rule, Scenario], ...]) -> tuple[str, ...]:
    """Return the fields whose values tell the rows apart in every Then of rows."""
    tables = [s.then.rows for _rule, s in ruled if isinstance(s.then, Rows)]
    return tuple(f for f in fields if all(_distinct(rows, f) for rows in tables))


def _distinct(rows: tuple[Data, ...], name: str) -> bool:
    values = [str(row.get(name)) for row in rows]
    return len(set(values)) == len(values)


def _ruled_evidence(ruled: tuple[tuple[Rule, Scenario], ...]) -> tuple[Evidence, ...]:
    return (
        *evidence(EvidenceKind.RULE, (r.name for r, _s in ruled)),
        *evidence(EvidenceKind.SCENARIO, (s.title for _r, s in ruled)),
    )
