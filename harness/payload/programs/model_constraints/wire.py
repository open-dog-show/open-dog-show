"""The Wire mapping's one model constraint: every entry names an exposed element (ADR-0024).

The mapping adds a route to what the Code model exposes, so an entry for a
command the model does not expose, or for a read model without readers
(ADR-0042), would put on the wire what the signed model keeps off it. The
converse, an exposed element without a route, leaves the generator nothing to
emit its handler from, and the generator refuses it (`generator/wire.py`).
"""

from typing import TYPE_CHECKING

from payload.programs.model_constraints.violation import Violation
from payload.programs.wire_mapping import HTTP_MAPPING

if TYPE_CHECKING:
    from payload.programs.model_constraints.models import Models

UNEXPOSED = "wire-entry-unexposed"


def unexposed(models: Models) -> list[Violation]:
    """Return a violation per Wire mapping entry that names no exposed element of its kind."""
    commands = {command.name for _root, command in models.code.exposed_commands()}
    read_models = {read_model.name for read_model in models.code.exposed_read_models()}
    entries = [(route.element, "command", commands) for route in models.wire.commands]
    entries += [(route.element, "read model", read_models) for route in models.wire.read_models]
    return [
        Violation(
            UNEXPOSED, HTTP_MAPPING, f"the Wire mapping's entry {name!r} names no exposed {kind}"
        )
        for name, kind, exposed in entries
        if name not in exposed
    ]
