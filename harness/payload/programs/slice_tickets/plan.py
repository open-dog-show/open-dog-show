"""The Slice-ticket plan (ADR-0038, ADR-0043): which tickets open, what each fills, what blocks it.

The plan has no Holes; it decides from the models at the Translation's merge
and what the tracker holds. Each signed Spec of the context, oldest Feature
ticket first, gets one ticket per Slice it added or changed, in the Spec's
order, unless the Code model lacks the Slice, its Feature ticket already has
its ticket, or an open ticket of the context already fills it. A Slice two
Specs list is ticketed once, under the older.

A region's owner is the Slice whose element is its home: a command's decide
belongs to its command Slice, a projection to its read-model Slice, a domain
service to its domain-service Slice, and a policy's condition to its policy
Slice (ADR-0062). A value type's validation is no Slice's home: an open
ticket already filling it owns it, else the first Slice it serves among the
tickets in the order they open. A ticket lists the model files its session
loads to start, at most four (ADR-0026): its Slice's file and `context.yml`,
then the Code model's aggregate file for a command and its context file; and
the Fill files it fills, its own regions and the validations it owns. It is
blocked by the ticket that fills each region serving its Slice, open or
opened here, under whichever Feature ticket of the context it hangs; a
region filled on main gives no edge, and neither does a command an external
system fulfils, which has no region. An edge to another context's ticket
waits for a consumed domain service, which neither model holds yet: the
manifest read is the context's own.

The Walking skeleton labels the tickets its Journey test needs, taken
transitively within the Specs its journey crosses: the Slices its steps
name, the owners of the regions serving those, and the policies their
events trigger.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.code_model import CONTEXT_PATH, aggregate_path
from payload.programs.context_constraints.board import Board, SliceKind
from payload.programs.context_model import CONTEXT_FILE, DIRECTORY
from payload.programs.journeys import CommandSent
from payload.programs.ledger.entry import entry_path
from payload.programs.region_manifest import RegionHome
from payload.programs.slice_tickets.ticket import SliceTicket

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from payload.programs.code_model import CodeModel
    from payload.programs.context_model import ContextModel
    from payload.programs.journeys import Journey
    from payload.programs.region_manifest import ManifestRegion, RegionManifest
    from payload.programs.slice_tickets.ticket import NamedSlice


@dataclass(frozen=True)
class Translated:
    """The translated context at the merge: its two models, its manifest, its filled regions.

    `filled` names each region whose Fill file is no longer its scaffold.
    """

    model: ContextModel
    code: CodeModel
    manifest: RegionManifest
    filled: frozenset[str] = frozenset()


@dataclass(frozen=True)
class SignedSpec:
    """A signed Spec of the context, as its Feature ticket holds it.

    `number` is the Feature ticket, `name` its title; `slices` are those the
    Spec added or changed, in its order; `ticketed` those its Feature ticket
    already has a ticket for; `skeleton` is its effort's Walking skeleton.
    """

    number: int
    name: str
    slices: tuple[str, ...]
    journeys: tuple[str, ...] = ()
    ticketed: frozenset[str] = frozenset()
    skeleton: Journey | None = None


@dataclass(frozen=True)
class OpenTicket:
    """A Slice ticket open in the tracker, of any context, and what its body names."""

    number: int
    named: NamedSlice


@dataclass(frozen=True)
class PlannedTicket:
    """A ticket to open under its Spec's Feature ticket, its blockers and its label.

    `blocked_by_open` are open tickets; `blocked_by_new` name the Slices of
    tickets this plan opens.
    """

    spec: int
    ticket: SliceTicket
    blocked_by_open: tuple[int, ...] = ()
    blocked_by_new: tuple[str, ...] = ()
    walking_skeleton: bool = False


@dataclass(frozen=True)
class Plan:
    """Every ticket to open, in order, and each listed Slice the Code model lacks, by its Spec."""

    tickets: tuple[PlannedTicket, ...]
    untranslated: tuple[tuple[int, str], ...]


@dataclass(frozen=True)
class Owner:
    """Who fills a region: its Slice, and the open ticket filling it, None for one opened here."""

    slice_: str
    ticket: int | None = None


@dataclass(frozen=True)
class _Lookups:
    """The plan's lookups: each translated Slice's kind and Code-model file, each home's owner."""

    kinds: Mapping[str, tuple[SliceKind, str]]
    homes: Mapping[tuple[RegionHome, str], str]

    def home_owner(self, region: ManifestRegion) -> str | None:
        """Return the Slice whose element is the region's home, None for a validation."""
        if region.home is None or region.element is None:
            return None
        return self.homes.get((region.home, region.element))


def plan(
    translated: Translated, specs: Sequence[SignedSpec], open_tickets: Sequence[OpenTicket]
) -> Plan:
    """Return the tickets the merge opens, their Fill files, edges and labels, in opening order."""
    lookups = _lookups(translated.code)
    mine = [t for t in open_tickets if t.named.context == translated.model.name]
    held = {t.named.slice_: t.number for t in mine}
    order, untranslated = _order(specs, lookups, held)
    filling = {fill: t for t in mine for fill in t.named.fills}
    opening = _Opening(tuple(slice_ for _spec, slice_ in order), held, filling)
    owners = _owners(translated, lookups, opening)
    needs = _needs(specs, Reach(translated, owners, Board(translated.model)))
    derivation = _Derivation(translated, lookups, owners, opening, needs)
    return Plan(tuple(_planned(spec, slice_, derivation) for spec, slice_ in order), untranslated)


@dataclass(frozen=True)
class _Opening:
    """The tickets around the plan: those it opens, in order, and the context's open ones.

    `held` gives each open ticket by its Slice, `filling` by each Fill file it lists.
    """

    slices: tuple[str, ...]
    held: Mapping[str, int]
    filling: Mapping[str, OpenTicket]


@dataclass(frozen=True)
class _Derivation:
    """What each planned ticket is derived from."""

    translated: Translated
    lookups: _Lookups
    owners: Mapping[str, Owner]
    opening: _Opening
    needs: Mapping[str, frozenset[str]]


def _lookups(code: CodeModel) -> _Lookups:
    kinds: dict[str, tuple[SliceKind, str]] = {}
    homes: dict[tuple[RegionHome, str], str] = {}
    for aggregate in code.aggregates:
        for command in aggregate.commands:
            kinds.setdefault(command.slice, (SliceKind.COMMAND, aggregate_path(aggregate.name)))
            homes[(RegionHome.DECIDE, command.name)] = command.slice
    for service in code.domain_services:
        if service.slice:
            kinds.setdefault(service.slice, (SliceKind.DOMAIN_SERVICE, CONTEXT_PATH))
            homes[(RegionHome.SERVICE, service.name)] = service.slice
    for read_model in code.read_models:
        if read_model.slice:
            kinds.setdefault(read_model.slice, (SliceKind.READ_MODEL, CONTEXT_PATH))
            homes[(RegionHome.PROJECT, read_model.name)] = read_model.slice
    for policy in code.policies:
        if policy.slice:
            kinds.setdefault(policy.slice, (SliceKind.POLICY, CONTEXT_PATH))
            if policy.condition is not None:
                homes.setdefault((RegionHome.SERVICE, policy.condition.service), policy.slice)
    return _Lookups(kinds, homes)


def _order(
    specs: Sequence[SignedSpec], lookups: _Lookups, held: Mapping[str, int]
) -> tuple[list[tuple[SignedSpec, str]], tuple[tuple[int, str], ...]]:
    """Return each (Spec, Slice) to ticket in opening order, and each Slice the Code model lacks."""
    order: list[tuple[SignedSpec, str]] = []
    untranslated: list[tuple[int, str]] = []
    taken: set[str] = set(held)
    for spec in sorted(specs, key=lambda s: s.number):
        for slice_ in spec.slices:
            if slice_ not in lookups.kinds:
                untranslated.append((spec.number, slice_))
            elif slice_ not in taken and slice_ not in spec.ticketed:
                taken.add(slice_)
                order.append((spec, slice_))
    return order, tuple(untranslated)


def _owners(translated: Translated, lookups: _Lookups, opening: _Opening) -> dict[str, Owner]:
    """Return each region's owner by its name; a validation with none to fill it has none."""
    owners: dict[str, Owner] = {}
    for region in translated.manifest.regions:
        home = lookups.home_owner(region)
        if home is not None:
            owners[region.name] = Owner(home, opening.held.get(home))
        elif region.name not in translated.filled:
            owner = _validation_owner(region, opening)
            if owner is not None:
                owners[region.name] = owner
    return owners


def _validation_owner(region: ManifestRegion, opening: _Opening) -> Owner | None:
    """Return the open ticket filling the region, else the first served Slice in opening order."""
    ticket = opening.filling.get(region.fill)
    if ticket is not None:
        return Owner(ticket.named.slice_, ticket.number)
    first = next((slice_ for slice_ in opening.slices if slice_ in region.serves), None)
    return Owner(first) if first is not None else None


def _planned(spec: SignedSpec, slice_: str, derivation: _Derivation) -> PlannedTicket:
    """Return the Slice's ticket under its Spec, with what blocks it and whether it is labelled."""
    blockers = _blockers(slice_, derivation)
    skeleton = spec.skeleton
    labelled = (
        skeleton is not None
        and spec.name in skeleton.features
        and slice_ in derivation.needs[skeleton.name]
    )
    return PlannedTicket(
        spec.number,
        _ticket(spec, slice_, derivation),
        tuple(dict.fromkeys(b.ticket for b in blockers if b.ticket is not None)),
        tuple(dict.fromkeys(b.slice_ for b in blockers if b.ticket is None)),
        labelled,
    )


def _ticket(spec: SignedSpec, slice_: str, derivation: _Derivation) -> SliceTicket:
    """Return what the Slice's ticket names: its files, those it fills, its Spec and journeys."""
    translated = derivation.translated
    regions = translated.manifest.regions
    owned = [r for r in regions if derivation.owners.get(r.name) == Owner(slice_)]
    kind, code_file = derivation.lookups.kinds[slice_]
    source = next(s.source for s in translated.model.slices if s.name == slice_)
    model_files = (f"{DIRECTORY}/{source}", f"{DIRECTORY}/{CONTEXT_FILE}", code_file, CONTEXT_PATH)
    return SliceTicket(
        slice_=slice_,
        context=translated.model.name,
        kind=kind,
        model_files=tuple(dict.fromkeys(model_files)),
        fills=tuple(r.fill for r in owned),
        ledger_entry=entry_path(slice_),
        spec=spec.number,
        journeys=spec.journeys,
    )


def _blockers(slice_: str, derivation: _Derivation) -> list[Owner]:
    """Return the owner of each unfilled region serving the Slice that another ticket fills."""
    found = []
    for region in derivation.translated.manifest.regions_serving(slice_):
        owner = derivation.owners.get(region.name)
        if region.name in derivation.translated.filled or owner is None or owner.slice_ == slice_:
            continue
        if owner.ticket is not None or owner.slice_ in derivation.opening.slices:
            found.append(owner)
    return found


@dataclass(frozen=True)
class Reach:
    """What a Slice reaches: the regions serving it, their owners, and the events it records."""

    translated: Translated
    owners: Mapping[str, Owner]
    board: Board

    def reached(self, slice_: str) -> set[str]:
        """Return the owners of the regions serving the Slice, and the policies it triggers."""
        regions = self.translated.manifest.regions_serving(slice_)
        serving = {self.owners[r.name].slice_ for r in regions if r.name in self.owners}
        events = self.board.recorded_by(slice_)
        policies = self.translated.code.policies
        return serving | {p.slice for p in policies if p.slice and events & set(p.triggers)}


def reach_of_open(translated: Translated, open_tickets: Sequence[OpenTicket]) -> Reach:
    """Return what each Slice reaches while no ticket is opened, its regions' owners those open.

    It is the reach of the plan of a merge that opens nothing, for labelling
    the Slice tickets already open when the Walking skeleton is chosen.
    """
    lookups = _lookups(translated.code)
    mine = [t for t in open_tickets if t.named.context == translated.model.name]
    held = {t.named.slice_: t.number for t in mine}
    filling = {fill: t for t in mine for fill in t.named.fills}
    owners = _owners(translated, lookups, _Opening((), held, filling))
    return Reach(translated, owners, Board(translated.model))


def _needs(specs: Sequence[SignedSpec], reach: Reach) -> dict[str, frozenset[str]]:
    """Return, by each Walking skeleton's journey, every Slice its Journey test needs.

    The walk stays within the Specs the journey crosses: the Slices of every
    signed Spec its `features` name.
    """
    journeys = {spec.skeleton.name: spec.skeleton for spec in specs if spec.skeleton is not None}
    return {name: needed(journey, reach, specs) for name, journey in journeys.items()}


def _crossed(journey: Journey, specs: Sequence[SignedSpec]) -> frozenset[str]:
    """Return the Slices of every Spec the journey crosses."""
    return frozenset(s for spec in specs if spec.name in journey.features for s in spec.slices)


def needed(journey: Journey, reach: Reach, specs: Sequence[SignedSpec]) -> frozenset[str]:
    """Return every Slice the journey's Journey test needs, transitively, in the Specs it crosses.

    The Specs it crosses are those of `specs` its `features` name.
    """
    crossed = _crossed(journey, specs)
    found = set(_step_slices(journey, reach.translated.model)) & crossed
    frontier = sorted(found)
    while frontier:
        fresh = sorted((reach.reached(frontier.pop()) & crossed) - found)
        found.update(fresh)
        frontier.extend(fresh)
    return frozenset(found)


def _step_slices(journey: Journey, model: ContextModel) -> Iterable[str]:
    """Yield each Slice of the context a step of the journey names: a command or a read model."""
    names = {slice_.name for slice_ in model.slices}
    for step in journey.steps:
        when = step.when
        name = when.command if isinstance(when, CommandSent) else when.read_model
        if when.context == model.name and name in names:
            yield name
