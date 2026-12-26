"""A value type's declared checks (ADR-0024): what its constructor tests and what each reports.

Stack-neutral: a check is a kind and its bound, and the Emitter writes the
test in its stack's syntax. The violation text is the Generator core's, never
an Emitter's, because a validation Scenario's Then names it as data: the Input
gate reports, per field, every violation its value type's checks find, joined
in this order, the base primitive's own check first. A check that is gated
is made only when every check before it holds: a date's base checks its
written form, then, gated on it, that the calendar has the date, so a
malformed date reports the one violation and not both. Which dates the
calendar has is the core's to say too: `on_calendar` is the rule an Emitter's
calendar test renders, and the Translation reads an example by it. A list
value type checks only how many items it holds (ADR-0087); each item is its
item type's to check.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from payload.programs.code_model import Primitive

if TYPE_CHECKING:
    from collections.abc import Iterator

    from payload.programs.code_model import Constraints, ValueType

# Joins one field's violations into the one text the Input gate reports for it.
VIOLATION_SEPARATOR = "; "
# A date's written form, checked before whether the calendar has the date.
DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"
# The days of each month of a common year, January first; a leap year's February has one more.
MONTH_LENGTHS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
FEBRUARY = 2


class CheckKind(StrEnum):
    """What a declared check tests."""

    WHOLE = "whole"
    FINITE = "finite"
    DATE_FORM = "date form"
    CALENDAR_DATE = "calendar date"
    MIN_LENGTH = "min length"
    MAX_LENGTH = "max length"
    PATTERN = "pattern"
    MINIMUM = "minimum"
    MAXIMUM = "maximum"
    ONE_OF = "one of"


@dataclass(frozen=True)
class DeclaredCheck:
    """One check of a value type's constructor: its kind, its violation, its bound or options.

    `gated` is True for a check made only when every check before it holds.
    """

    kind: CheckKind
    violation: str
    bound: str = ""
    options: tuple[str, ...] = ()
    gated: bool = False


def declared_checks(value_type: ValueType) -> tuple[DeclaredCheck, ...]:
    """Return the checks a single-primitive or a list value type's constructor makes, in order."""
    if value_type.list_of is not None:
        return tuple(_item_count(value_type.constraints))
    return (*base_checks(value_type.base), *constraint_checks(value_type.constraints))


def _items(count: int) -> str:
    return f"{count} item" if count == 1 else f"{count} items"


def _item_count(constraints: Constraints | None) -> Iterator[DeclaredCheck]:
    """Yield a list's checks of how many items it holds: its schema declares nothing else."""
    if constraints is None:
        return
    if constraints.min_length is not None:
        least = constraints.min_length
        yield DeclaredCheck(CheckKind.MIN_LENGTH, f"must hold at least {_items(least)}", str(least))
    if constraints.max_length is not None:
        most = constraints.max_length
        yield DeclaredCheck(CheckKind.MAX_LENGTH, f"must hold at most {_items(most)}", str(most))


def base_checks(base: Primitive | None) -> tuple[DeclaredCheck, ...]:
    """Return the checks a value type's base makes itself, before any declared constraint."""
    return tuple(_base(base))


def _base(base: Primitive | None) -> Iterator[DeclaredCheck]:
    if base is Primitive.INTEGER:
        yield DeclaredCheck(CheckKind.WHOLE, "must be a whole number")
    elif base is Primitive.DECIMAL:
        yield DeclaredCheck(CheckKind.FINITE, "must be a number")
    elif base is Primitive.DATE:
        yield DeclaredCheck(CheckKind.DATE_FORM, "must be a date written YYYY-MM-DD", DATE_PATTERN)
        yield DeclaredCheck(CheckKind.CALENDAR_DATE, "must be a date that exists", gated=True)


def on_calendar(written: str) -> bool:
    """Whether a date written `YYYY-MM-DD` names a day the Gregorian calendar has.

    Every year of four digits counts, 0000 among them, a leap year by the
    Gregorian rule.
    """
    year, month, day = (int(part) for part in written.split("-"))
    if not 1 <= month <= len(MONTH_LENGTHS):
        return False
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    length = MONTH_LENGTHS[month - 1] + (1 if month == FEBRUARY and leap else 0)
    return 1 <= day <= length


def constraint_checks(constraints: Constraints | None) -> tuple[DeclaredCheck, ...]:
    """Return the checks a value type's declared constraints make, in order."""
    return tuple(_constraints(constraints))


def _characters(count: int) -> str:
    return f"{count} character" if count == 1 else f"{count} characters"


def _constraints(constraints: Constraints | None) -> Iterator[DeclaredCheck]:
    if constraints is None:
        return
    if constraints.min_length is not None:
        least = constraints.min_length
        yield DeclaredCheck(
            CheckKind.MIN_LENGTH, f"must be at least {_characters(least)} long", str(least)
        )
    if constraints.max_length is not None:
        most = constraints.max_length
        yield DeclaredCheck(
            CheckKind.MAX_LENGTH, f"must be at most {_characters(most)} long", str(most)
        )
    if constraints.pattern is not None:
        pattern = constraints.pattern
        yield DeclaredCheck(CheckKind.PATTERN, f"must match {pattern}", pattern)
    if constraints.minimum is not None:
        minimum = constraints.minimum
        yield DeclaredCheck(CheckKind.MINIMUM, f"must be at least {minimum}", minimum)
    if constraints.maximum is not None:
        maximum = constraints.maximum
        yield DeclaredCheck(CheckKind.MAXIMUM, f"must be at most {maximum}", maximum)
    if constraints.one_of is not None:
        options = constraints.one_of
        violation = f"must be one of {', '.join(options)}"
        yield DeclaredCheck(CheckKind.ONE_OF, violation, options=options)
