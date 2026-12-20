"""What the Generator core reads from the Wire mapping: the route of every exposed element.

Stack-neutral (ADR-0048): it looks up each exposed element's route, names which
rejections a command may return, each needing a status, and refuses a mapping
the generator cannot emit every handler and the wire declaration from. An
exposed element without a route, a rejection without a status or with one it
never returns, and a path parameter that names no text field of the Input
record are each a miss; every miss is
named at once. That every entry names an exposed element is the model
constraint's (`model_constraints/wire.py`), which the core runs first.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.code_model import Primitive

if TYPE_CHECKING:
    from payload.programs.code_model import CodeAggregate, CodeCommand, CodeModel, TypedField
    from payload.programs.generator.core import GenerationInput
    from payload.programs.wire_mapping import CommandRoute, ReadModelRoute, Statuses, WireMapping


_NO_STATUSES = "the Wire mapping gives the shared outcomes no status"


class WireMappingError(Exception):
    """The Wire mapping leaves an exposed element unroutable; the message names every miss."""


@dataclass(frozen=True)
class WireCommand:
    """An exposed command on the wire: its aggregate, its route and the statuses it shares."""

    model: CodeModel
    root: CodeAggregate
    command: CodeCommand
    route: CommandRoute
    statuses: Statuses

    @property
    def parameters(self) -> tuple[TypedField, ...]:
        """The Input-record fields the path carries, in the order the path names them."""
        fields = {f.field: f for f in self.command.input_fields}
        return tuple(fields[name] for name in self.route.parameters)

    @property
    def body(self) -> tuple[TypedField, ...]:
        """The Input-record fields the body carries: every one the path does not."""
        return tuple(f for f in self.command.input_fields if f.field not in self.route.parameters)

    @property
    def returnable(self) -> tuple[str, ...]:
        """The name of every rejection the command's decision may return."""
        return returnable(self.root, self.command)


def wire_command(
    model: CodeModel, wire: WireMapping, element: tuple[CodeAggregate, CodeCommand]
) -> WireCommand:
    """Return the exposed command `element`, with its aggregate, on the wire the mapping routes.

    Raises:
        WireMappingError: the mapping leaves it unrouted, which `refuse_unrouted` refuses first.
    """
    root, command = element
    return WireCommand(
        model, root, command, command_route(wire, command.name), shared_statuses(wire)
    )


def returnable(root: CodeAggregate, command: CodeCommand) -> tuple[str, ...]:
    """Return the name of every rejection the command's decision may return.

    Its own rejections come first; a target command of an aggregate with a
    lifecycle may also be refused by the allowed-in guard, which a creating
    command, with no stage to be refused in, never is.
    """
    own = tuple(rejection.name for rejection in command.rejections)
    if root.lifecycle is None or command.creates:
        return own
    return (*own, root.lifecycle.rejection)


def is_text(model: CodeModel, type_name: str) -> bool:
    """Whether a field of `type_name` crosses the wire as one string: an id type or text value."""
    if type_name in model.id_types:
        return True
    value_type = model.value_type(type_name)
    return value_type is not None and value_type.base is Primitive.TEXT


def command_route(wire: WireMapping, name: str) -> CommandRoute:
    """Return the route of the exposed command `name`, which the core has made sure exists.

    Raises:
        WireMappingError: the mapping has none, which `refuse_unrouted` refuses first.
    """
    route = wire.command(name)
    if route is None:
        raise WireMappingError(_unrouted("command", name))
    return route


def read_model_route(wire: WireMapping, name: str) -> ReadModelRoute:
    """Return the route of the exposed read model `name`, which the core has made sure exists.

    Raises:
        WireMappingError: the mapping has none, which `refuse_unrouted` refuses first.
    """
    route = wire.read_model(name)
    if route is None:
        raise WireMappingError(_unrouted("read model", name))
    return route


def shared_statuses(wire: WireMapping) -> Statuses:
    """Return the statuses every exposed element shares, which the core has made sure exist.

    Raises:
        WireMappingError: the mapping has none, which `refuse_unrouted` refuses first.
    """
    if wire.statuses is None:
        raise WireMappingError(_NO_STATUSES)
    return wire.statuses


def refuse_unrouted(generation: GenerationInput) -> None:
    """Raise WireMappingError naming every miss of the Wire mapping, if it has any."""
    misses = unrouted(generation)
    if misses:
        raise WireMappingError("\n".join(misses))


def unrouted(generation: GenerationInput) -> list[str]:
    """Return every reason the generator cannot emit an exposed element's route."""
    model = generation.code_model
    wire = generation.wire_mapping
    misses = [
        *_command_misses(model, wire),
        *_read_model_misses(model, wire),
    ]
    if model.exposes and wire.statuses is None:
        misses.append(_NO_STATUSES)
    return misses


def _unrouted(kind: str, name: str) -> str:
    return f"the exposed {kind} {name!r} has no route in the Wire mapping"


def _command_misses(model: CodeModel, wire: WireMapping) -> list[str]:
    misses = []
    for root, command in model.exposed_commands():
        route = wire.command(command.name)
        if route is None:
            misses.append(_unrouted("command", command.name))
            continue
        misses += _status_misses(route, returnable(root, command))
        texts = {f.field for f in command.input_fields if is_text(model, f.type)}
        misses += [
            f"the route of {command.name!r} names the path parameter {parameter!r},"
            " which is no text field of its Input record"
            for parameter in route.parameters
            if parameter not in texts
        ]
    return misses


def _status_misses(route: CommandRoute, returned: tuple[str, ...]) -> list[str]:
    unmapped = [
        f"the route of {route.element!r} gives no status to its rejection {name!r}"
        for name in returned
        if name not in route.rejections
    ]
    unreturned = [
        f"the route of {route.element!r} gives a status to {name!r}, which it never returns"
        for name in route.rejections
        if name not in returned
    ]
    return unmapped + unreturned


def _read_model_misses(model: CodeModel, wire: WireMapping) -> list[str]:
    misses = []
    for read_model in model.exposed_read_models():
        route = wire.read_model(read_model.name)
        if route is None:
            misses.append(_unrouted("read model", read_model.name))
            continue
        misses += [
            f"the route of {read_model.name!r} names the path parameter {parameter!r},"
            " but a read model's query takes only its reader"
            for parameter in route.parameters
        ]
    return misses
