"""The Code-model constraint Gate, HAR-GATE-MODEL (ADR-0024, ADR-0042, ADR-0053).

The Code model is the generator's input, so a model that breaks its own rules
generates a shell that compiles and means something else. This Gate holds it
to its schema, to its names, every one declared once and every cited one
declared, and to its shape: every state field set by some event, every member
entity identified by an id type and every member an event adds fully set, every
lifecycle state reachable and every command allowed in some state, every
read-model field traced to an event field, and every field bound from the
Actor carried by every allowed actor, and every list value type's items no list
(ADR-0087); every Existence check on another
aggregate, its field typed by that aggregate's id type and its rejection one
of the command's, carrying only fields the command carries (ADR-0078);
and to its policies' conditions (ADR-0062):
a condition service returns one boolean field, takes every input from a
trigger field, is no Slice of its own and is called by its policy alone, and a
policy that issues nothing in a Scenario has a condition to decide it. Its
schema refusal also holds a domain service to declaring no port (ADR-0063): a
model that names one never reads.
It also holds the Wire mapping to ADR-0024's constraint that every entry
names an exposed element. HAR-MODEL-ONEREJ carries its own row and Gate.
"""

from typing import TYPE_CHECKING

from payload.programs.gates.constraint import GateConstraints, constraint_gate, read_models
from payload.programs.gates.gate import GATE_JOB_AND_TRANSLATION_PR
from payload.programs.gates.hit import Rule
from payload.programs.model_constraints import conditions, existence, names, shape, wire

if TYPE_CHECKING:
    from payload.programs.model_constraints.models import Models
    from payload.programs.model_constraints.violation import Violation

ROW = "HAR-GATE-MODEL"
INVALID = Rule(ROW, "model-invalid", ROW)
DUPLICATE = Rule(ROW, names.DUPLICATE, ROW)
UNRESOLVED = Rule(ROW, names.UNRESOLVED, ROW)
STATE_UNSET = Rule(ROW, shape.STATE_UNSET, ROW)
MEMBER_IDENTITY_NOT_AN_ID = Rule(ROW, shape.MEMBER_IDENTITY_NOT_AN_ID, ROW)
MEMBER_FIELD_UNSET = Rule(ROW, shape.MEMBER_FIELD_UNSET, ROW)
UNREACHABLE = Rule(ROW, shape.UNREACHABLE, ROW)
ALLOWED_NOWHERE = Rule(ROW, shape.ALLOWED_NOWHERE, ROW)
UNTRACED = Rule(ROW, shape.UNTRACED, ROW)
NOT_CARRIED = Rule(ROW, shape.NOT_CARRIED, ROW)
DRAWN_UNWIRED = Rule(ROW, shape.DRAWN_UNWIRED, ROW)
LIST_OF_LIST = Rule(ROW, shape.LIST_OF_LIST, ROW)
EXISTENCE_NOT_AN_IDENTITY = Rule(ROW, existence.NOT_AN_IDENTITY, ROW)
EXISTENCE_UNDECLARED = Rule(ROW, existence.UNDECLARED, ROW)
EXISTENCE_UNBUILDABLE = Rule(ROW, existence.UNBUILDABLE, ROW)
CONDITION_RESULT = Rule(ROW, conditions.RESULT, ROW)
CONDITION_UNMAPPED = Rule(ROW, conditions.UNMAPPED, ROW)
CONDITION_SLICED = Rule(ROW, conditions.SLICED, ROW)
CONDITION_CALLED = Rule(ROW, conditions.CALLED, ROW)
ISSUES_NOTHING = Rule(ROW, conditions.ISSUES_NOTHING, ROW)
WIRE_UNEXPOSED = Rule(ROW, wire.UNEXPOSED, ROW)
RULES = (
    INVALID,
    DUPLICATE,
    UNRESOLVED,
    STATE_UNSET,
    MEMBER_IDENTITY_NOT_AN_ID,
    MEMBER_FIELD_UNSET,
    UNREACHABLE,
    ALLOWED_NOWHERE,
    UNTRACED,
    NOT_CARRIED,
    DRAWN_UNWIRED,
    LIST_OF_LIST,
    EXISTENCE_NOT_AN_IDENTITY,
    EXISTENCE_UNDECLARED,
    EXISTENCE_UNBUILDABLE,
    CONDITION_RESULT,
    CONDITION_UNMAPPED,
    CONDITION_SLICED,
    CONDITION_CALLED,
    ISSUES_NOTHING,
    WIRE_UNEXPOSED,
)


def check(models: Models) -> list[Violation]:
    """Return every violation of the Code model's names, shape, checks, conditions and mapping."""
    return [
        *names.duplicates(models.code),
        *names.unresolved(models),
        *shape.shape(models.code),
        *existence.existence_checks(models.code),
        *conditions.conditions(models),
        *wire.unexposed(models),
    ]


GATE = constraint_gate(
    GateConstraints(
        ROW, RULES, read_models, check, unreadable=INVALID, stages=GATE_JOB_AND_TRANSLATION_PR
    )
)
