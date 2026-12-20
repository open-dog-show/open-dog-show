"""Read a Hole's choice, a YAML value, as the typed part of the Code model it decides.

The ledger's schema shapes each kind's choice, its required keys among it, so
these readers only narrow the type: a value of the wrong type, which reached
them unvalidated, raises ChoiceInvalidError naming the Hole. They do not look
for a key the schema requires.
"""

from typing import TYPE_CHECKING

from payload.programs.code_model import Constraints, TypedField
from payload.programs.translation.refusals import ChoiceInvalidError

if TYPE_CHECKING:
    from payload.programs.translation.holes import Choice, Hole


def _invalid(hole: Hole, wanted: str) -> ChoiceInvalidError:
    return ChoiceInvalidError(f"the {hole.kind} of {hole.element!r} is not {wanted}")


def mapping(choice: Choice, hole: Hole) -> dict[str, Choice]:
    """Return the choice as a mapping."""
    if not isinstance(choice, dict):
        raise _invalid(hole, "a mapping")
    return choice


def text(choice: Choice, hole: Hole) -> str:
    """Return the choice as text."""
    if not isinstance(choice, str):
        raise _invalid(hole, "text")
    return choice


def names(choice: Choice, hole: Hole) -> tuple[str, ...]:
    """Return the choice as a list of names."""
    if not isinstance(choice, list) or not all(isinstance(n, str) for n in choice):
        raise _invalid(hole, "a list of names")
    return tuple(str(n) for n in choice)


def renames(choice: Choice, hole: Hole) -> dict[str, str]:
    """Return the choice as a mapping from name to name."""
    found = mapping(choice, hole)
    return {key: text(value, hole) for key, value in found.items()}


def typed_fields(choice: Choice, hole: Hole) -> tuple[TypedField, ...]:
    """Return the choice, a list of `{field, type}` mappings, as typed fields."""
    if not isinstance(choice, list):
        raise _invalid(hole, "a list of typed fields")
    fields = (renames(item, hole) for item in choice)
    return tuple(TypedField(f["field"], f["type"]) for f in fields)


def optional_names(choice: dict[str, Choice], key: str, hole: Hole) -> tuple[str, ...] | None:
    """Return the names under `key`, or None when the choice has no such key."""
    return names(choice[key], hole) if key in choice else None


def constraints(choice: Choice, hole: Hole) -> Constraints | None:
    """Return the declared constraints a choice's `constraints` mapping holds, None for none."""
    declared = mapping(choice, hole).get("constraints") or {}
    found = mapping(declared, hole)
    if not found:
        return None
    one_of = optional_names(found, "one_of", hole)
    return Constraints(
        min_length=_integer(found.get("min_length"), hole),
        max_length=_integer(found.get("max_length"), hole),
        pattern=_optional_text(found.get("pattern"), hole),
        minimum=_optional_text(found.get("minimum"), hole),
        maximum=_optional_text(found.get("maximum"), hole),
        one_of=one_of,
    )


def _integer(value: object, hole: Hole) -> int | None:
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool):
        raise _invalid(hole, "a whole number where a length is declared")
    return value


def _optional_text(value: Choice, hole: Hole) -> str | None:
    return None if value is None else text(value, hole)
