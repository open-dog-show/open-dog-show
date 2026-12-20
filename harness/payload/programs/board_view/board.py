"""A Context model's board as the viewer lays it out: flows left to right, grouped by aggregate.

The actors come first, each with its identity and what it acts for. Each
aggregate's group holds one flow per command, from the actors who issue
it through the command and the aggregate to the events its Scenarios record,
in the order the aggregate declares them; its events no Scenario records yet
follow in a flow of their own, and an aggregate with neither stands alone.
A command names the fields the Actor supplies and, when its aggregate has
stages, the stages it is allowed in; an event names the stage it moves the
aggregate to. A flow is a row of columns, and a column stacks the
alternatives at one step, such as a command's actors or a policy's trigger
events, so an arrow joins only steps. The policies, read models, domain services, external systems,
the events from elsewhere and the stickies not yet grouped each have a group
after the aggregates, and an empty group is left out. A flow whose element
names a Slice carries that Slice, to be opened to its stories, Rules and
Scenarios; a Slice that names no element is listed apart. An element, Rule
or Slice an open Hot spot is about is marked hot. The view takes the model
and returns values: nothing here reads a file.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.board_view.stickies import (
    HotSpotView,
    Sticky,
    StickyKind,
    hot_names,
    hot_spot_views,
)
from payload.programs.context_constraints.board import Board
from payload.programs.context_model import FromTheActor
from payload.programs.gherkin import NOT_WRITTEN, guarantor_line, scenario_steps, statement

if TYPE_CHECKING:
    from collections.abc import Iterable

    from payload.programs.context_model import (
        Actor,
        Aggregate,
        Command,
        ContextModel,
        DomainService,
        Event,
        ExternalSystem,
        Lifecycle,
        Policy,
        ReadModel,
        Rule,
        Slice,
    )
    from payload.programs.gherkin import Statement, Step


@dataclass(frozen=True)
class ScenarioView:
    """A Scenario as its title and its Given, When and Then steps."""

    title: str
    steps: tuple[Step, ...]


@dataclass(frozen=True)
class RuleView:
    """A Rule with its category, its statement, its Guarantor's line and its Scenarios."""

    name: str
    category: str
    statement: Statement
    guarantor: str | None
    scenarios: tuple[ScenarioView, ...]
    hot: bool


@dataclass(frozen=True)
class SliceView:
    """A Slice with its file, its stories and its Rules, opened from the flow of its element."""

    name: str
    source: str
    stories: tuple[str, ...]
    rules: tuple[RuleView, ...]
    hot: bool


type Column = tuple[Sticky, ...]
"""The stickies stacked at one step of a flow: its alternatives, such as a command's actors."""


@dataclass(frozen=True)
class Flow:
    """One row of columns read left to right, with the Slice its element names when it has one."""

    columns: tuple[Column, ...]
    slice: SliceView | None = None


@dataclass(frozen=True)
class Note:
    """A labelled list under a group's title, such as an aggregate's invariants."""

    label: str
    items: tuple[str, ...]


@dataclass(frozen=True)
class Group:
    """A titled part of the board: an aggregate's flows, or every flow of one other kind."""

    title: str
    flows: tuple[Flow, ...]
    notes: tuple[Note, ...] = ()
    hot: bool = False


@dataclass(frozen=True)
class BoardView:
    """The whole board: open Hot spots first, then the groups, then the Slices naming nothing."""

    context: str
    hot_spots: tuple[HotSpotView, ...]
    groups: tuple[Group, ...]
    loose_slices: tuple[SliceView, ...]


def board_view(model: ContextModel) -> BoardView:
    """Return the model's board, laid out for the viewer."""
    layout = _Layout(Board(model), hot_names(model.hot_spots))
    groups = (
        _group("Actors", [_flow((layout.actor(actor),)) for actor in model.actors]),
        *(_aggregate_group(aggregate, layout) for aggregate in model.aggregates),
        _group("Policies", [_policy_flow(p, layout) for p in model.policies]),
        _group("Read models", [_read_model_flow(r, layout) for r in model.read_models]),
        _group("Domain services", [_service_flow(d, layout) for d in model.domain_services]),
        _group(
            "External systems", [f for s in model.external_systems for f in _external(s, layout)]
        ),
        _group("Events from elsewhere", _events_from_elsewhere(model, layout)),
        _group("Not yet grouped", _ungrouped(model, layout)),
    )
    return BoardView(
        context=model.name,
        hot_spots=hot_spot_views(model.hot_spots),
        groups=tuple(group for group in groups if group.flows),
        loose_slices=tuple(layout.slice_view(s) for s in model.slices if layout.names_nothing(s)),
    )


@dataclass(frozen=True)
class _Layout:
    """What every flow is drawn from: the model indexed by name, and the names that are hot.

    It makes each sticky, marked hot when an open Hot spot is about its name,
    and each Slice's view, so the flow builders never reach into the index.
    """

    board: Board
    hot: frozenset[str]

    def sticky(self, kind: StickyKind, name: str, lines: tuple[str, ...] = ()) -> Sticky:
        return Sticky(kind, name, lines, name in self.hot)

    def event(self, name: str, *rules: str) -> Sticky:
        """Return an event's sticky: its field names, when the context knows it, then its rules."""
        known = self.board.events.get(name)
        fields = _fields(known.fields) if known else ()
        return self.sticky(StickyKind.EVENT, name, (*fields, *rules))

    def declared_event(self, event: Event, *notes: str) -> Sticky:
        """Return the sticky of an event as declared, its notes before its field names."""
        return self.sticky(StickyKind.EVENT, event.name, (*notes, *_fields(event.fields)))

    def command(self, command: Command, *rules: str) -> Sticky:
        """Return a command's sticky: its fields, the domain services it calls, then its rules.

        A field the Actor supplies names the Actor's field it comes from.
        """
        fields = _fields(_command_field(command, f) for f in command.fields)
        calls = (f"calls {', '.join(command.calls)}",) if command.calls else ()
        return self.sticky(StickyKind.COMMAND, command.name, (*fields, *calls, *rules))

    def actor(self, actor: Actor) -> Sticky:
        """Return an actor's sticky as declared: its identity field and what it acts for."""
        identity = (f"identity {actor.identity}",) if actor.identity else ()
        acts_for = (f"acts for {', '.join(actor.acts_for)}",) if actor.acts_for else ()
        return self.sticky(StickyKind.ACTOR, actor.name, (*identity, *acts_for))

    def actors(self, names: Iterable[str]) -> Column:
        return tuple(self.sticky(StickyKind.ACTOR, name) for name in names)

    def recorded_by(self, command: str) -> frozenset[str]:
        """Return the events the Scenarios of `command`'s Slice record."""
        return self.board.recorded_by(command)

    def handler(self, command: str) -> Column:
        """Return the aggregate or external system that takes `command`, when the context has it."""
        owner = self.board.owners.get(command)
        if owner is not None:
            return (self.sticky(StickyKind.AGGREGATE, owner.name),)
        fulfiller = self.board.fulfillers.get(command)
        if fulfiller is not None:
            return (self.sticky(StickyKind.EXTERNAL_SYSTEM, fulfiller.name),)
        return ()

    def names_nothing(self, slice_: Slice) -> bool:
        """Whether `slice_` is named by no element a Slice can be named by."""
        return self.board.kind(slice_) is None

    def slice_of(self, element: str) -> SliceView | None:
        """Return the view of the first Slice `element` names, or None when it names none."""
        named = self.board.slices_of(element)
        return self.slice_view(named[0]) if named else None

    def slice_view(self, slice_: Slice) -> SliceView:
        return SliceView(
            name=slice_.name,
            source=slice_.source,
            stories=slice_.stories,
            rules=tuple(self._rule(rule, slice_.name) for rule in slice_.rules),
            hot=slice_.name in self.hot,
        )

    def _rule(self, rule: Rule, slice_: str) -> RuleView:
        return RuleView(
            name=rule.name,
            category=rule.category.value,
            statement=statement(rule, self.board.model),
            guarantor=guarantor_line(rule),
            scenarios=tuple(
                ScenarioView(s.title, scenario_steps(s, slice_)) for s in rule.scenarios
            ),
            hot=rule.name in self.hot,
        )


def _fields(fields: Iterable[str]) -> tuple[str, ...]:
    listed = ", ".join(fields)
    return (listed,) if listed else ()


def _command_field(command: Command, name: str) -> str:
    """Return a command field's name, saying which of the Actor's names supplies it, if one does.

    The clock's and the id generator's marks are left off: they say how a
    value is made, not who may give it.
    """
    mark = command.marks.get(name)
    return f"{name} from the actor's {mark.binds}" if isinstance(mark, FromTheActor) else name


def _flow(*columns: Column, slice_: SliceView | None = None) -> Flow:
    """Return a flow of the columns that hold a sticky, an empty one dropped."""
    return Flow(tuple(column for column in columns if column), slice_)


def _group(title: str, flows: Iterable[Flow]) -> Group:
    return Group(title, tuple(flows))


def _aggregate_group(aggregate: Aggregate, layout: _Layout) -> Group:
    sticky = layout.sticky(StickyKind.AGGREGATE, aggregate.name)
    flows = [_command_flow(command, aggregate, layout) for command in aggregate.commands]
    recorded = {e for c in aggregate.commands for e in layout.recorded_by(c.name)}
    unrecorded = tuple(
        layout.event(e.name, *_moves_to(e.name, aggregate.lifecycle))
        for e in aggregate.events
        if e.name not in recorded
    )
    if unrecorded or not flows:
        flows.append(_flow((sticky,), unrecorded))
    return Group(aggregate.name, tuple(flows), _aggregate_notes(aggregate), sticky.hot)


def _command_flow(command: Command, aggregate: Aggregate, layout: _Layout) -> Flow:
    recorded = layout.recorded_by(command.name)
    declared = [e.name for e in aggregate.events]
    events = [name for name in declared if name in recorded]
    events += sorted(recorded - set(declared))
    lifecycle = aggregate.lifecycle
    return _flow(
        layout.actors(command.actors),
        (layout.command(command, *_allowed_in(command.name, lifecycle)),),
        (layout.sticky(StickyKind.AGGREGATE, aggregate.name),),
        *((layout.event(name, *_moves_to(name, lifecycle)),) for name in events),
        slice_=layout.slice_of(command.name),
    )


def _allowed_in(command: str, lifecycle: Lifecycle | None) -> tuple[str, ...]:
    """Return the line naming the stages `command` is allowed in, when its aggregate has stages."""
    states = lifecycle.allowed_in.get(command) if lifecycle else None
    return (f"allowed in {', '.join(states)}",) if states else ()


def _moves_to(event: str, lifecycle: Lifecycle | None) -> tuple[str, ...]:
    """Return the line naming the stage `event` moves its aggregate to, when it moves it."""
    state = lifecycle.moves_to.get(event) if lifecycle else None
    return (f"moves to {state}",) if state else ()


def _aggregate_notes(aggregate: Aggregate) -> tuple[Note, ...]:
    notes = [
        Note("Identity", (aggregate.identity,)) if aggregate.identity else None,
        Note("Responsibilities", aggregate.responsibilities),
        Note(
            "Invariants",
            tuple(f"{i.name}: {i.statement or NOT_WRITTEN}" for i in aggregate.invariants),
        ),
    ]
    lifecycle = aggregate.lifecycle
    if lifecycle is not None:
        stages = tuple(
            f"{state} (first)" if state == lifecycle.initial else state
            for state in lifecycle.states
        )
        notes.append(Note("Stages", stages))
    return tuple(note for note in notes if note is not None and note.items)


def _policy_flow(policy: Policy, layout: _Layout) -> Flow:
    consults = (f"consults {policy.consults}",) if policy.consults else ()
    issued: tuple[Column, ...] = ()
    if policy.issues is not None:
        issued = (
            (layout.sticky(StickyKind.COMMAND, policy.issues),),
            layout.handler(policy.issues),
        )
    return _flow(
        tuple(layout.event(trigger) for trigger in policy.triggers),
        (layout.sticky(StickyKind.POLICY, policy.name, consults),),
        *issued,
        slice_=layout.slice_of(policy.name),
    )


def _read_model_flow(read_model: ReadModel, layout: _Layout) -> Flow:
    sticky = layout.sticky(StickyKind.READ_MODEL, read_model.name, _fields(read_model.fields))
    readers = layout.actors(read_model.readers)
    return _flow((sticky,), readers, slice_=layout.slice_of(read_model.name))


def _service_flow(service: DomainService, layout: _Layout) -> Flow:
    lines = (f"inputs {', '.join(service.inputs)}", f"result {', '.join(service.result)}")
    sticky = layout.sticky(StickyKind.DOMAIN_SERVICE, service.name, lines)
    return _flow((sticky,), slice_=layout.slice_of(service.name))


def _external(system: ExternalSystem, layout: _Layout) -> list[Flow]:
    sticky = layout.sticky(StickyKind.EXTERNAL_SYSTEM, system.name)
    flows = [_flow((layout.command(command),), (sticky,)) for command in system.fulfils]
    if system.triggers:
        flows.append(_flow((sticky,), tuple(layout.event(e.name) for e in system.triggers)))
    if system.issues:
        issued = tuple(layout.sticky(StickyKind.COMMAND, name) for name in system.issues)
        flows.append(_flow((sticky,), issued))
    if not flows:
        flows.append(_flow((sticky,)))
    return flows


def _events_from_elsewhere(model: ContextModel, layout: _Layout) -> list[Flow]:
    stickies = [layout.declared_event(e, "time-triggered") for e in model.time_triggered_events]
    stickies += [
        layout.sticky(StickyKind.EVENT, e.name, (_consumed_from(e.source), *_fields(e.fields)))
        for e in model.consumed_events
    ]
    return [_flow((sticky,)) for sticky in stickies]


def _consumed_from(source: str | None) -> str:
    return f"from {source}" if source else "consumed"


def _ungrouped(model: ContextModel, layout: _Layout) -> list[Flow]:
    """Return each sticky not yet grouped as a flow of its own, since nothing links it yet."""
    return [
        *(_flow((layout.command(command),)) for command in model.ungrouped.commands),
        *(_flow((layout.declared_event(event),)) for event in model.ungrouped.events),
    ]
