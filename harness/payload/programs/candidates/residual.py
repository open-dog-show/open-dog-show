"""The seventeen smells with a residual (ADR-0030), each traced to its row and its candidate script.

ADR-0030 gives the rule-compliance and definite-defect classes "the candidate
sets the scripts produce for the seventeen smells the inventory kept with a
residual", citing the judgement inventory (`docs/research/llm-judgement-
mechanizability-inventory.md`, research/llm-judgement-inventory, section 2):
of its 29 class-(b) review smells, those whose verdict is "survives" (3) or
"needs a verifier" (14) keep an LLM residual over a candidate set. They are
listed here in the inventory's order, each with its verdict and the
judgement-set row that carries its residual since ADR-0046 placed the
catalogue, and the script that lists its candidates over a change.

ADR-0031 and ADR-0046 moved three of them off review: a Gate carries their
crisp form and no Review class judges their row in either context kind, so
a script would feed a prompt nothing (a rung-2 rule never enters one), and
each says why it has none. Every other script feeds the class its row's
placement names for the context kind; in the other kind the assembler drops
its candidates (`review/inputs.py`).
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from payload.programs.candidates import (
    avoided_word,
    branch_in_application,
    buried_use_case,
    check_then_act,
    deleted_guard,
    delivery_shape,
    foreign_type,
    guard_in_application,
    misplaced_subject,
    money_number,
    non_atomic_factory,
    overstated_guarantee,
    renamed_clone,
    returned_field,
)
from payload.programs.candidates.script import CandidateScript

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from payload.programs.candidates.changed import Changes
    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit, Rule


class Verdict(StrEnum):
    """The inventory's verdict on a smell that keeps a residual."""

    SURVIVES = "S"
    NEEDS_VERIFIER = "V"


@dataclass(frozen=True)
class Feed:
    """A smell's candidate script: the tool rule its hits come from, and its judge over a change."""

    rule: Rule
    judge: Callable[[Changes], Sequence[Hit]]


@dataclass(frozen=True)
class Smell:
    """One smell of the seventeen: its verdict, the row its residual is judged under, its script.

    `script` is None where no Review class judges the row, and `why_none` says why.
    """

    name: str
    verdict: Verdict
    row: str
    script: Feed | None
    why_none: str = ""


SMELLS = (
    Smell(
        "Misplaced Subject",
        Verdict.SURVIVES,
        misplaced_subject.ROW,
        Feed(misplaced_subject.MISPLACED, misplaced_subject.judge),
    ),
    Smell(
        "Speculative Generality",
        Verdict.NEEDS_VERIFIER,
        "RF-SPEC-01",
        None,
        "CC-G09's and the Coverage gate's Gates carry its crisp forms; the rest is not judged",
    ),
    Smell(
        "Overstated Guarantee",
        Verdict.SURVIVES,
        overstated_guarantee.ROW,
        Feed(overstated_guarantee.PROMISE, overstated_guarantee.judge),
    ),
    Smell(
        "Overridden Safeties",
        Verdict.NEEDS_VERIFIER,
        deleted_guard.ROW,
        Feed(deleted_guard.DELETED_GUARD, deleted_guard.judge),
    ),
    Smell(
        "Check-then-Act Race",
        Verdict.NEEDS_VERIFIER,
        check_then_act.ROW,
        Feed(check_then_act.READ_THEN_WRITE, check_then_act.judge),
    ),
    Smell(
        "Duplicated Code",
        Verdict.NEEDS_VERIFIER,
        renamed_clone.ROW,
        Feed(renamed_clone.RENAMED_CLONE, renamed_clone.judge),
    ),
    Smell(
        "Global Data",
        Verdict.NEEDS_VERIFIER,
        "RF-GLOB-01",
        None,
        "HAR-GATE-MODSTATE fails an exported `let`, a writable static and a mutable singleton",
    ),
    Smell(
        "Mutable Data",
        Verdict.NEEDS_VERIFIER,
        returned_field.ROW,
        Feed(returned_field.RETURNED_FIELD, returned_field.judge),
    ),
    Smell(
        "Unpinned Contract",
        Verdict.NEEDS_VERIFIER,
        "REV-TST-01",
        None,
        "generated tests and the Mutation signal, or the diff-coverage Gate, carry it",
    ),
    Smell(
        "Missing Value Object",
        Verdict.NEEDS_VERIFIER,
        money_number.ROW,
        Feed(money_number.MONEY_FLOAT, money_number.judge),
    ),
    Smell(
        "Invariant Enforced Outside the Root",
        Verdict.NEEDS_VERIFIER,
        guard_in_application.ROW,
        Feed(guard_in_application.GUARD_OUTSIDE_ROOT, guard_in_application.judge),
    ),
    Smell(
        "Non-Atomic Factory",
        Verdict.NEEDS_VERIFIER,
        non_atomic_factory.ROW,
        Feed(non_atomic_factory.COMPLETED_AFTER, non_atomic_factory.judge),
    ),
    Smell(
        "Ubiquitous Language Violation",
        Verdict.SURVIVES,
        avoided_word.ROW,
        Feed(avoided_word.AVOIDED_WORD, avoided_word.judge),
    ),
    Smell(
        "Untranslated Context Crossing",
        Verdict.NEEDS_VERIFIER,
        foreign_type.ROW,
        Feed(foreign_type.FOREIGN_IMPORT, foreign_type.judge),
    ),
    Smell(
        "Domain Logic in the Application Layer",
        Verdict.NEEDS_VERIFIER,
        branch_in_application.ROW,
        Feed(branch_in_application.BRANCH_ON_STATE, branch_in_application.judge),
    ),
    Smell(
        "Delivery-Aware Use Case",
        Verdict.NEEDS_VERIFIER,
        delivery_shape.ROW,
        Feed(delivery_shape.DELIVERY_NAME, delivery_shape.judge),
    ),
    Smell(
        "Buried Use Case",
        Verdict.NEEDS_VERIFIER,
        buried_use_case.ROW,
        Feed(buried_use_case.BURIED, buried_use_case.judge),
    ),
)


def scripts_over(changes: Changes) -> tuple[CandidateScript, ...]:
    """Return each smell's script as a Candidate-set script over `changes`, in the smells' order.

    `changes` is read once for every script; each runs on it, whatever Diff it is handed.
    """
    return tuple(
        CandidateScript(smell.row, (smell.script.rule,), _over(smell.script, changes))
        for smell in SMELLS
        if smell.script is not None
    )


def _over(feed: Feed, changes: Changes) -> Callable[[Diff], Sequence[Hit]]:
    def run(_diff: Diff) -> Sequence[Hit]:
        return feed.judge(changes)

    return run
