"""A policy's condition (ADR-0062): its service, how it is fed, and who else may call it.

A policy that names a condition calls a port-less domain service whose one
boolean result decides whether the mapped command is issued, each of its inputs
taken from a trigger field. The service is the policy Slice's own Fill, so it is
no Slice of its own and nothing but its policy calls it: no command names it
among the services its decide calls (ADR-0063), in either model, and no other
policy names it as its condition. A policy cannot issue nothing without a
condition: fan-out over consulted rows, which ADR-0062 lets issue nothing too,
is not rendered yet, and the generator refuses a policy that consults. A name
nothing declares is the names check's, not this one's.
"""

from typing import TYPE_CHECKING

from payload.programs.code_model import CONTEXT_PATH, Primitive, aggregate_path
from payload.programs.context_model import CONTEXT_FILE, DIRECTORY, Issued
from payload.programs.model_constraints.violation import Violation

if TYPE_CHECKING:
    from collections.abc import Iterator

    from payload.programs.code_model import CodeModel, DomainService, Policy, PolicyCondition
    from payload.programs.model_constraints.models import Models

RESULT = "condition-result-not-one-boolean"
UNMAPPED = "condition-input-unmapped"
SLICED = "condition-service-sliced"
CALLED = "condition-service-called-elsewhere"
ISSUES_NOTHING = "issued-nothing-without-condition"
RULES = (RESULT, UNMAPPED, SLICED, CALLED, ISSUES_NOTHING)
"""The tool rule of every condition check."""

# The Context model's file, where a command that calls a service names it under `calls`.
_CONTEXT_MODEL_PATH = f"{DIRECTORY}/{CONTEXT_FILE}"


def conditions(models: Models) -> list[Violation]:
    """Return a violation per condition amiss, then per policy issuing nothing without one."""
    code = models.code
    services = {service.name: service for service in code.domain_services}
    found: list[Violation] = []
    claimed: set[str] = set()
    for policy in code.policies:
        condition = policy.condition
        if condition is None or condition.service not in services:
            continue
        service = services[condition.service]
        if service.name in claimed:
            continue
        claimed.add(service.name)
        found += _condition(models, policy, (condition, service))
    found += _issuing_nothing(models)
    return found


def _condition(
    models: Models, policy: Policy, condition_and_service: tuple[PolicyCondition, DomainService]
) -> Iterator[Violation]:
    condition, service = condition_and_service
    where = f"the condition service {service.name!r} of policy {policy.name!r}"
    if not _one_boolean(models.code, service):
        reason = f"{where} does not return one field typed by a value type on the boolean base"
        yield Violation(RESULT, CONTEXT_PATH, reason)
    for unmapped in (f.field for f in service.inputs if f.field not in condition.inputs):
        reason = (
            f"the condition of policy {policy.name!r} maps no trigger field"
            f" to the input {unmapped!r}"
        )
        yield Violation(UNMAPPED, CONTEXT_PATH, reason)
    yield from _sliced(models, service, where)
    yield from _called_elsewhere(models, (policy, service), where)


def _one_boolean(code: CodeModel, service: DomainService) -> bool:
    if len(service.result) != 1:
        return False
    value_type = code.value_type(service.result[0].type)
    return value_type is not None and value_type.base is Primitive.BOOLEAN


def _sliced(models: Models, service: DomainService, where: str) -> Iterator[Violation]:
    """Yield the condition service's own Slice: one the Code model gives it, or a Storm design."""
    if service.slice is not None:
        reason = f"{where} is a Slice of its own: the Code model gives it {service.slice!r}"
        yield Violation(SLICED, CONTEXT_PATH, reason)
    if any(designed.name == service.name for designed in models.context.domain_services):
        reason = f"{where} is a Slice of its own: the Context model designs it as a domain service"
        yield Violation(SLICED, CONTEXT_PATH, reason)


def _called_elsewhere(
    models: Models, policy_and_service: tuple[Policy, DomainService], where: str
) -> Iterator[Violation]:
    """Yield each command, in either model, and each other policy that calls the service."""
    policy, service = policy_and_service
    for aggregate in models.code.aggregates:
        for command in aggregate.commands:
            if service.name in command.services:
                reason = f"{where} is also called by the command {command.name!r}"
                yield Violation(CALLED, aggregate_path(aggregate.name), reason)
    for designed in models.context.aggregates:
        for designed_command in designed.commands:
            if service.name in designed_command.calls:
                reason = f"{where} is also called by the command {designed_command.name!r}"
                yield Violation(CALLED, _CONTEXT_MODEL_PATH, reason)
    for other in models.code.policies:
        condition = other.condition
        if other is not policy and condition is not None and condition.service == service.name:
            reason = f"{where} is also the condition of policy {other.name!r}"
            yield Violation(CALLED, CONTEXT_PATH, reason)


def _issuing_nothing(models: Models) -> Iterator[Violation]:
    """Yield each Scenario in which a policy with no condition issues nothing."""
    slices = {slice_.name: slice_ for slice_ in models.context.slices}
    for policy in models.code.policies:
        slice_ = slices.get(policy.slice or policy.name)
        if slice_ is None or policy.condition is not None:
            continue
        for scenario in (s for rule in slice_.rules for s in rule.scenarios):
            then = scenario.then
            if isinstance(then, Issued) and then.command is None:
                reason = (
                    f"policy {policy.name!r} issues nothing in {scenario.title!r},"
                    " but has no condition to decide it"
                )
                yield Violation(ISSUES_NOTHING, CONTEXT_PATH, reason)
