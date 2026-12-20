"""The resolved file plan (ADR-0048): every generated file and every Filled region, by element.

Stack-neutral: a planned file is a kind and the element it renders,
and the Emitter turns each into a path and bytes. A file that belongs to one
Slice alone, its element's handler, policy, read model or domain service and
its Scenario tests, names that Slice; a file every Slice shares names none.
The plan is informal and shaped by what the TypeScript Emitter needs until a
second stack exists.

`build_plan` declares no region's served Slices: a region serves every Slice
whose Scenario test executes it (ADR-0043), which only a run of the tests
shows, so the core runs them and `serve` writes what they executed into the plan.
A domain service's region also serves each command Slice whose `services` name
it (ADR-0063), an edge the Code model declares: decide's probe calls no
service, so a run at the probes would never reach that region once a command
calls one. `declared_edges` holds those edges.

Each aggregate's repository fake simulates its adapter, so the plan gives it
a Contract test (ADR-0021): the Contract's cases, which every half runs, and
the fake's half. The fakes of a context's repositories share one event log,
the context's outbox, a file of its own every Slice shares (ADR-0081). A real
adapter is hand-written residue (ADR-0033), and so is its half. Neither is a
Scenario test file: no Fill is run through a repository.

A policy's condition service is the policy Slice's own Fill (ADR-0062): its
generated file belongs to that Slice, and it has no Scenario tests of its own,
since the policy's Scenarios run it.

Each exposed command and read model has a controller, the Fetch-standard
inbound adapter that serves it over HTTP (ADR-0048), which belongs to its
Slice; the helpers every controller shares are one context file, planned only
when the context exposes something. Neither runs a Fill, so neither has tests.
"""

from dataclasses import dataclass, replace
from enum import StrEnum
from typing import TYPE_CHECKING

from payload.programs.code_model import PortKind

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping

    from payload.programs.code_model import (
        CodeAggregate,
        CodeModel,
        DomainService,
        Policy,
        ReadModel,
    )


class FileKind(StrEnum):
    """What a generated file holds."""

    VALUE_TYPES = "value types"
    ACTORS = "actors"
    DECISION = "decision"
    DEEP_READONLY = "deep readonly"
    REGION_UNFILLED = "region-unfilled error"
    CRASH = "crash"
    AGGREGATE = "aggregate"
    REPOSITORY_PORT = "repository port"
    ACTOR_INPUT = "actor input"
    CONTROLLING_PORT = "controlling port"
    COMMAND_HANDLER = "command handler"
    REPOSITORY_FAKE = "repository fake"
    EVENT_LOG_FAKE = "event log fake"
    REPOSITORY_CONTRACT = "repository contract"
    FAKE_CONTRACT_TESTS = "fake contract tests"
    CONTROLLING_FAKE = "controlling fake"
    RECORDING_PORT = "recording port"
    RECORDING_FAKE = "recording fake"
    DOMAIN_SERVICE = "domain service"
    POLICY = "policy"
    READ_MODEL = "read model"
    READ_MODEL_STORE = "read model store"
    READ_MODEL_FAKE = "read model fake"
    HTTP_WIRE = "http wire"
    COMMAND_CONTROLLER = "command controller"
    READ_MODEL_CONTROLLER = "read model controller"
    SCAFFOLD_CHECK = "scaffold check"
    SCENARIO_TESTS = "scenario tests"
    SERVICE_TESTS = "service scenario tests"
    POLICY_TESTS = "policy scenario tests"
    READ_MODEL_TESTS = "read model scenario tests"


# The kinds of a Slice's Scenario test file: one per Slice kind, each with its own shape.
SCENARIO_TEST_KINDS = frozenset(
    {
        FileKind.SCENARIO_TESTS,
        FileKind.SERVICE_TESTS,
        FileKind.POLICY_TESTS,
        FileKind.READ_MODEL_TESTS,
    }
)


class RegionHome(StrEnum):
    """Where a Filled region's code lives (ADR-0024): decide, a projection, validate, a service."""

    DECIDE = "decide"
    PROJECT = "project"
    VALIDATE = "validate"
    SERVICE = "service"


@dataclass(frozen=True)
class PlannedFile:
    """One generated file: its kind, the element it renders, and the Slice it belongs to alone.

    `slice` is None for a file every Slice shares, such as a port or a fake.
    """

    kind: FileKind
    element: str
    slice: str | None = None


@dataclass(frozen=True)
class PlannedRegion:
    """One Filled region: its home, the element it fills, its aggregate and the Slices it serves.

    A value type's validate region, a domain service's region and a read
    model's projection belong to no aggregate, so their `aggregate` is None.
    `serves` stays empty until `serve` fills it from the Scenario tests' run.
    """

    home: RegionHome
    element: str
    aggregate: str | None
    serves: tuple[str, ...] = ()

    @property
    def name(self) -> str:
        """The region's name: its element and its home, `Register room decide`."""
        return f"{self.element} {self.home.value}"


@dataclass(frozen=True)
class FilePlan:
    """Every file the generator writes for one context and every region the shell calls."""

    context: str
    files: tuple[PlannedFile, ...]
    regions: tuple[PlannedRegion, ...]

    @property
    def test_files(self) -> tuple[PlannedFile, ...]:
        """Every Slice's Scenario test file, whatever the Slice's kind, in plan order."""
        return tuple(f for f in self.files if f.kind in SCENARIO_TEST_KINDS)

    @property
    def tested_slices(self) -> tuple[str, ...]:
        """The Slices with a Scenario test file, in plan order."""
        return tuple(f.element for f in self.test_files)

    def files_of(self, slice_: str) -> tuple[PlannedFile, ...]:
        """The files that belong to the Slice alone, in plan order."""
        return tuple(f for f in self.files if f.slice == slice_)


def service_region(service: str) -> PlannedRegion:
    """Return the region of the domain service named `service`, serving no Slice yet."""
    return PlannedRegion(RegionHome.SERVICE, service, None)


class UnservedRegionError(Exception):
    """A region no Scenario test executed: no Slice would wait on its Fill file or prove it."""


def serve(plan: FilePlan, executed: Mapping[str, Collection[str]]) -> FilePlan:
    """Return `plan` with each region serving every Slice whose Scenario tests executed it.

    `executed` maps a Slice to the names of the regions its Scenario tests ran.
    The served Slices follow the plan's order, so every run writes the same list.

    Raises:
        UnservedRegionError: a region no Scenario test executed, each one named.
    """
    regions = tuple(
        replace(region, serves=_serving(plan, executed, region.name)) for region in plan.regions
    )
    unserved = [
        f"region {region.name!r}: no Scenario test executes it, so no Slice is served by it"
        for region in regions
        if not region.serves
    ]
    if unserved:
        raise UnservedRegionError("\n".join(unserved))
    return replace(plan, regions=regions)


def declared_edges(model: CodeModel) -> dict[str, frozenset[str]]:
    """Return, per command Slice that calls a domain service, the regions of those it calls."""
    return {
        command.slice: frozenset(service_region(service).name for service in command.services)
        for aggregate in model.aggregates
        for command in aggregate.commands
        if command.services
    }


def _serving(
    plan: FilePlan, executed: Mapping[str, Collection[str]], region: str
) -> tuple[str, ...]:
    return tuple(s for s in plan.tested_slices if region in executed.get(s, ()))


def build_plan(model: CodeModel) -> FilePlan:
    """Return the file plan of `model`, in a fixed order so every run emits the same files."""
    files = _context_files(model)
    for port in model.ports:
        recording = port.kind is PortKind.RECORDING
        port_kind = FileKind.RECORDING_PORT if recording else FileKind.CONTROLLING_PORT
        fake_kind = FileKind.RECORDING_FAKE if recording else FileKind.CONTROLLING_FAKE
        files += [PlannedFile(port_kind, port.name), PlannedFile(fake_kind, port.name)]
    regions = []
    for aggregate in model.aggregates:
        files += _aggregate_files(aggregate)
        regions += [
            PlannedRegion(RegionHome.DECIDE, command.name, aggregate.name)
            for command in aggregate.commands
        ]
    conditions = _condition_slices(model)
    for service in model.domain_services:
        if service.name in conditions:
            files.append(
                PlannedFile(FileKind.DOMAIN_SERVICE, service.name, conditions[service.name])
            )
        else:
            files += _element_files(service, FileKind.DOMAIN_SERVICE, FileKind.SERVICE_TESTS)
        regions.append(service_region(service.name))
    for policy in model.policies:
        files += _element_files(policy, FileKind.POLICY, FileKind.POLICY_TESTS)
    for read_model in model.read_models:
        files += _read_model_files(read_model)
        if read_model.project is not None:
            regions.append(PlannedRegion(RegionHome.PROJECT, read_model.name, None))
    regions += [
        PlannedRegion(RegionHome.VALIDATE, value_type.name, None)
        for value_type in model.value_types
        if value_type.validate is not None
    ]
    return FilePlan(model.context, tuple(files), tuple(regions))


def _context_files(model: CodeModel) -> list[PlannedFile]:
    """The files every Slice shares; the HTTP helpers only when the context exposes something."""
    context = model.context
    kinds = [
        FileKind.VALUE_TYPES,
        FileKind.ACTORS,
        FileKind.DECISION,
        FileKind.DEEP_READONLY,
        FileKind.REGION_UNFILLED,
        FileKind.CRASH,
        FileKind.ACTOR_INPUT,
        FileKind.SCAFFOLD_CHECK,
    ]
    if model.aggregates:
        kinds.append(FileKind.EVENT_LOG_FAKE)
    if model.exposes:
        kinds.append(FileKind.HTTP_WIRE)
    return [PlannedFile(kind, context) for kind in kinds]


def _aggregate_files(aggregate: CodeAggregate) -> list[PlannedFile]:
    """An aggregate's shared files, then per command its handler, controller and tests."""
    name = aggregate.name
    kinds = [
        FileKind.AGGREGATE,
        FileKind.REPOSITORY_PORT,
        FileKind.REPOSITORY_FAKE,
        FileKind.REPOSITORY_CONTRACT,
        FileKind.FAKE_CONTRACT_TESTS,
    ]
    files = [PlannedFile(kind, name) for kind in kinds]
    for command in aggregate.commands:
        files.append(PlannedFile(FileKind.COMMAND_HANDLER, command.name, command.slice))
        if command.exposed:
            files.append(PlannedFile(FileKind.COMMAND_CONTROLLER, command.name, command.slice))
        files.append(PlannedFile(FileKind.SCENARIO_TESTS, command.slice, command.slice))
    return files


def _read_model_files(read_model: ReadModel) -> list[PlannedFile]:
    """A read model's file and tests, its store and fake, and its controller when exposed."""
    files = _element_files(read_model, FileKind.READ_MODEL, FileKind.READ_MODEL_TESTS)
    files.append(PlannedFile(FileKind.READ_MODEL_STORE, read_model.name))
    files.append(PlannedFile(FileKind.READ_MODEL_FAKE, read_model.name))
    if read_model.exposed:
        slice_ = read_model.slice or read_model.name
        files.append(PlannedFile(FileKind.READ_MODEL_CONTROLLER, read_model.name, slice_))
    return files


def _condition_slices(model: CodeModel) -> dict[str, str]:
    """Return, per domain service a policy names as its condition, that policy's Slice."""
    return {
        policy.condition.service: policy.slice or policy.name
        for policy in model.policies
        if policy.condition is not None
    }


def _element_files(
    element: DomainService | Policy | ReadModel, kind: FileKind, tests: FileKind
) -> list[PlannedFile]:
    """An element with a Slice of its own: its generated file and its Slice's Scenario tests.

    Its Slice is named by the element (ADR-0026) unless the Code model names another.
    """
    slice_ = element.slice or element.name
    return [PlannedFile(kind, element.name, slice_), PlannedFile(tests, slice_, slice_)]
