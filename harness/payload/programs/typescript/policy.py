"""The view of a policy's template: whenever its triggers, then the command it issues.

A policy has no Filled region (ADR-0024): its command is built from the
trigger's fields by the declared mapping, and the policy's handler issues it
through the outgoing port of the external system that fulfils it (ADR-0028).
A policy with a condition first calls its condition service, the domain
service whose one boolean result decides whether the command is issued, with
each input taken from a trigger field, and issues nothing when it does not
hold (ADR-0062); the service's Fill is the policy Slice's. It is a use case of
its own, "another handler behind a subscription adapter" (ADR-0024), and an
exception leaving the port or the service is a crash. The Generator core
refuses a policy that consults a read model or issues an aggregate's command
before anything renders.
"""

from typing import TYPE_CHECKING

from payload.programs.generator.plan import FileKind
from payload.programs.names import camel, pascal
from payload.programs.typescript.primitives import ts_object

if TYPE_CHECKING:
    from payload.programs.code_model import PolicyCondition
    from payload.programs.typescript.rendering import Rendering, View


def policy(element: str, rendering: Rendering) -> View:
    """A policy: its triggers, condition, the command each maps to, its handler over the port."""
    found = rendering.policy(element)
    command = ts_object((field, f"event.{source}") for field, source in found.mapping.items())
    return {
        "policy": found,
        "triggers": [pascal(trigger) for trigger in found.triggers],
        "command": command,
        "condition": None if found.condition is None else _condition(rendering, found.condition),
        "imports": {
            "crash": rendering.imports(FileKind.CRASH),
            "events": rendering.event_imports(found.triggers),
            "port": rendering.imports(FileKind.RECORDING_PORT, found.issues),
        },
    }


def _condition(rendering: Rendering, condition: PolicyCondition) -> dict[str, str]:
    """The condition service's import, its call over the trigger's fields, and what decides.

    The model check holds the service to one result field (ADR-0062).
    """
    service = rendering.domain_service(condition.service)
    function = camel(service.name)
    inputs = ts_object((field, f"event.{source}") for field, source in condition.inputs.items())
    return {
        "service": service.name,
        "function": function,
        "path": rendering.imports(FileKind.DOMAIN_SERVICE, service.name),
        "holds": f"{function}({inputs}).{service.result[0].field}",
    }
