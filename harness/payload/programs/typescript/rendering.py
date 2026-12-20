"""What a TypeScript view is built from: the file it renders, the models and the plan.

A view builder takes the element's name and a Rendering and returns the View
its template lays out; the Rendering resolves names to model elements and
spells imports relative to the file.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.generator.plan import FileKind
from payload.programs.generator.resolve import UnresolvedNameError
from payload.programs.names import pascal
from payload.programs.typescript.layout import import_path, path_of

if TYPE_CHECKING:
    from collections.abc import Iterable

    from payload.programs.code_model import (
        CodeAggregate,
        CodeCommand,
        CodeModel,
        DomainService,
        Policy,
        Port,
        ReadModel,
    )
    from payload.programs.context_model import Slice
    from payload.programs.generator.core import RenderInputs
    from payload.programs.wire_mapping import WireMapping

# What a template renders from: names to model elements and resolved values.
type View = Mapping[str, object]


@dataclass(frozen=True)
class Rendering:
    """One file being rendered: its path and everything it is rendered from."""

    path: str
    inputs: RenderInputs

    @property
    def model(self) -> CodeModel:
        """The Code model being generated."""
        return self.inputs.generation.code_model

    @property
    def wire_mapping(self) -> WireMapping:
        """The Wire mapping the inbound adapter is routed by."""
        return self.inputs.generation.wire_mapping

    def imports(self, kind: FileKind, element: str = "") -> str:
        """Return the specifier this file imports the generated file of `kind` by.

        A context-wide file, such as the value types, needs no element.
        """
        return import_path(self.path, path_of(kind, element))

    def event_imports(self, events: Iterable[str]) -> list[dict[str, object]]:
        """Return each named event's type to import, grouped by the aggregate that declares it."""
        wanted = frozenset(events)
        found: list[dict[str, object]] = []
        for aggregate in self.model.aggregates:
            types = sorted(pascal(event.name) for event in aggregate.events if event.name in wanted)
            if types:
                path = self.imports(FileKind.AGGREGATE, aggregate.name)
                found.append({"path": path, "types": types})
        return found

    def aggregate(self, name: str) -> CodeAggregate:
        """Return the aggregate named `name`."""
        for aggregate in self.model.aggregates:
            if aggregate.name == name:
                return aggregate
        raise UnresolvedNameError(_unresolved("aggregate", name))

    def command(self, name: str) -> tuple[CodeAggregate, CodeCommand]:
        """Return the command named `name` with the aggregate it sits under."""
        for aggregate in self.model.aggregates:
            for command in aggregate.commands:
                if command.name == name:
                    return aggregate, command
        raise UnresolvedNameError(_unresolved("command", name))

    def domain_service(self, name: str) -> DomainService:
        """Return the domain service named `name`, or whose Slice is."""
        return _sliced("domain service", self.model.domain_services, name)

    def policy(self, name: str) -> Policy:
        """Return the policy named `name`, or whose Slice is."""
        return _sliced("policy", self.model.policies, name)

    def read_model(self, name: str) -> ReadModel:
        """Return the read model named `name`, or whose Slice is."""
        return _sliced("read model", self.model.read_models, name)

    def port(self, name: str) -> Port:
        """Return the declared port named `name`."""
        for port in self.model.ports:
            if port.name == name:
                return port
        raise UnresolvedNameError(_unresolved("port", name))

    def slice(self, name: str) -> Slice:
        """Return the Context model's Slice named `name`."""
        for slice_ in self.inputs.generation.context_model.slices:
            if slice_.name == name:
                return slice_
        raise UnresolvedNameError(_unresolved("Slice", name))


def _sliced[T: (DomainService, Policy, ReadModel)](
    kind: str, elements: Iterable[T], name: str
) -> T:
    """Return the element named `name`, or whose Slice is: a Slice's tests name it by its Slice."""
    for element in elements:
        if name in {element.name, element.slice}:
            return element
    raise UnresolvedNameError(_unresolved(kind, name))


def _unresolved(kind: str, name: str) -> str:
    return f"the Code model names the {kind} {name!r}, which does not exist"
