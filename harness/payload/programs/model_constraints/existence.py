"""Existence checks (ADR-0078): another aggregate's identity, and a rejection the command builds.

An Existence check loads the aggregate whose identity the command's field
holds, through that aggregate's repository port, and refuses with the
rejection when none exists. So the field is one the command carries, typed by
the id type of an aggregate the model declares, and the rejection is one the
command declares: the handler returns it, and the trust ledger finds the
existence Rule's home by it. The aggregate is another than the command's own,
whose identity a creating command makes and a target command's own load
already answers. The handler builds the rejection from the command alone,
with no Fill, so each field the rejection carries is one the command declares:
an identity the generator gives a creating command is the new aggregate's, so
a rejection field of that name holds another value.
"""

from typing import TYPE_CHECKING

from payload.programs.code_model import aggregate_path
from payload.programs.model_constraints.violation import Violation

if TYPE_CHECKING:
    from collections.abc import Iterator

    from payload.programs.code_model import CodeCommand, CodeModel, ExistenceCheck

NOT_AN_IDENTITY = "existence-check-not-an-identity"
UNDECLARED = "existence-check-rejection-undeclared"
UNBUILDABLE = "existence-check-rejection-unbuildable"
RULES = (NOT_AN_IDENTITY, UNDECLARED, UNBUILDABLE)
"""The tool rule of every Existence-check check."""


def existence_checks(code: CodeModel) -> list[Violation]:
    """Return a violation per Existence check whose field, aggregate or rejection misfits."""
    id_types = {aggregate.name: aggregate.identity.type for aggregate in code.aggregates}
    return [
        Violation(rule, aggregate_path(aggregate.name), reason)
        for aggregate in code.aggregates
        for command in aggregate.commands
        for check in command.existence_checks
        for rule, reason in _misses(
            command,
            check,
            None if check.aggregate == aggregate.name else id_types.get(check.aggregate),
        )
    ]


def _misses(
    command: CodeCommand, check: ExistenceCheck, id_type: str | None
) -> Iterator[tuple[str, str]]:
    """Yield the tool rule and reason for each way `check` misfits its command and aggregate.

    `id_type` is None when the aggregate is the command's own or no aggregate of the model.
    """
    where = f"command {command.name!r} checks that {check.aggregate!r} exists"
    typed = next((f for f in command.fields if f.field == check.field), None)
    if id_type is None:
        yield NOT_AN_IDENTITY, f"{where}, which is no other aggregate of the model"
    elif typed is None:
        yield NOT_AN_IDENTITY, f"{where} by {check.field!r}, which is no field of the command"
    elif typed.type != id_type:
        reason = f"{where} by {check.field!r}, a {typed.type},"
        yield NOT_AN_IDENTITY, f"{reason} not {check.aggregate}'s id type {id_type}"
    rejection = next((r for r in command.rejections if r.name == check.rejection), None)
    if rejection is None:
        yield (
            UNDECLARED,
            f"{where} and refuses with {check.rejection!r}, which is no rejection of the command",
        )
        return
    for field in (f for f in rejection.fields if f not in command.fields):
        reason = f"{where} and refuses with {check.rejection!r}, whose {field.field!r}"
        yield UNBUILDABLE, f"{reason} the command does not carry as a {field.type}"
