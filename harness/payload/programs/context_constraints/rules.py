"""Rules (ADR-0026, ADR-0040): categories in place, and every invariant illustrated by a refusal.

A policy Slice's Rules are all policy and policy is on no other Slice; a read
model's are happy and alternative paths; every Slice but a policy's has a happy
path; on a command Slice a happy or alternative path's Then is its outcome
events, never a refusal. Every aggregate invariant is referenced by a Rule, and
every invariant Rule without a Guarantor has a rejecting Scenario. A rejecting
Scenario's Then is a refusal, or a stored failure event (ADR-0040): an event
none of the Slice's happy or alternative paths records, since those record its
outcome events and an accepting edge case records them too.

Such a Rule's refusals, other than the Input gate's two, name one reason: an
example illustrates one Rule, so a second reason is a second Rule, the
lifecycle guard's reason counted with the others. The Code model declares one
rejection under the Rule (HAR-MODEL-ONEREJ), and none for the guard's reason,
which is the aggregate's: the reason its Scenarios refuse with, across the
context, where the Given leaves the aggregate in a state that does not allow
the command (`lifecycles.guard_reasons`). So a Rule whose one reason is the
guard's names the lifecycle as a Code-model constraint Guarantor. A command
allowed in no state is the lifecycle check's to report and is not read here.
The Translation runs the same check as its backstop (`rejection_findings`)
and returns each Slice it finds.
"""

from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.context_constraints.board import (
    CONTEXT_PATH,
    SliceKind,
    slice_path,
)
from payload.programs.context_constraints.lifecycles import guard_reasons, judge
from payload.programs.context_model import Recorded, Rejected, RuleCategory, gate_refusal
from payload.programs.model_constraints.violation import Violation

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from payload.programs.context_constraints.board import Board
    from payload.programs.context_model import Rule, Scenario, Slice

UNREFERENCED = "invariant-unreferenced"
WITHOUT_REJECTION = "invariant-rule-without-rejection"
SEVERAL_REASONS = "invariant-rule-with-several-reasons"
LIFECYCLE_ONLY = "invariant-rule-refused-by-lifecycle-only"
MISPLACED = "rule-category-misplaced"
OUTCOME_REFUSES = "outcome-rule-refuses"
NO_HAPPY_PATH = "happy-path-missing"

OUTCOMES = frozenset({RuleCategory.HAPPY_PATH, RuleCategory.ALTERNATIVE_PATH})
ALLOWED: Mapping[SliceKind, frozenset[RuleCategory]] = MappingProxyType(
    {
        SliceKind.COMMAND: frozenset(RuleCategory) - {RuleCategory.POLICY},
        SliceKind.READ_MODEL: OUTCOMES,
        SliceKind.POLICY: frozenset({RuleCategory.POLICY}),
        SliceKind.DOMAIN_SERVICE: frozenset(RuleCategory) - {RuleCategory.POLICY},
    }
)


@dataclass(frozen=True)
class RejectionFinding:
    """An invariant Rule the Code model cannot give one rejection of its own, and why.

    `tool_rule` is SEVERAL_REASONS or LIFECYCLE_ONLY.
    """

    slice: Slice
    tool_rule: str
    reason: str


def rules(board: Board) -> list[Violation]:
    """Return a violation per Rule out of its category's place and per invariant unillustrated."""
    return [*_unreferenced(board), *(v for s in board.model.slices for v in _slice(board, s))]


def _unreferenced(board: Board) -> Iterator[Violation]:
    referenced = {
        (board.owners[s.name].name, rule.invariant)
        for s in board.model.slices
        if s.name in board.owners
        for rule in s.rules
        if rule.category is RuleCategory.INVARIANT
    }
    for aggregate in board.model.aggregates:
        for invariant in aggregate.invariants:
            if (aggregate.name, invariant.name) not in referenced:
                reason = (
                    f"invariant {invariant.name!r} of {aggregate.name!r} is referenced"
                    " by no invariant Rule of its commands"
                )
                yield Violation(UNREFERENCED, CONTEXT_PATH, reason)


def _slice(board: Board, slice_: Slice) -> Iterator[Violation]:
    kind = board.kind(slice_)
    if kind is None:
        return
    path = slice_path(slice_)
    for rule in slice_.rules:
        if rule.category not in ALLOWED[kind]:
            reason = f"Rule {rule.name!r} is {rule.category}, which no {kind} Slice holds"
            yield Violation(MISPLACED, path, reason)
    if kind is not SliceKind.POLICY and not any(
        r.category is RuleCategory.HAPPY_PATH for r in slice_.rules
    ):
        reason = f"{kind} Slice {slice_.name!r} has no happy-path Rule for its usual outcome"
        yield Violation(NO_HAPPY_PATH, path, reason)
    if kind is SliceKind.COMMAND:
        yield from _refusing_outcomes(slice_)
        yield from _unrejected(slice_)
        for found in _rejections(board, slice_):
            yield Violation(found.tool_rule, path, found.reason)


def rejection_findings(board: Board) -> list[RejectionFinding]:
    """Return each invariant Rule of a command Slice with several reasons, or the guard's only."""
    return [
        found
        for slice_ in board.model.slices
        if board.kind(slice_) is SliceKind.COMMAND
        for found in _rejections(board, slice_)
    ]


@dataclass(frozen=True)
class _Guard:
    """A command's lifecycle guard: its aggregate, the states allowing the command, its reasons."""

    aggregate: str
    command: str
    allowed: tuple[str, ...]
    reasons: frozenset[str]

    @property
    def detail(self) -> str:
        """The Guarantor's detail a Rule only this guard refuses names, in the domain's words."""
        states = " or ".join(state.lower() for state in self.allowed)
        return (
            f"{self.aggregate}'s lifecycle allows {self.command} only while the"
            f" {self.aggregate.lower()} is {states}."
        )


def _rejections(board: Board, slice_: Slice) -> Iterator[RejectionFinding]:
    guard = _guard(board, slice_)
    for rule in slice_.rules:
        if not _needs_a_rejection(rule):
            continue
        reasons = sorted({r for s in rule.scenarios if (r := _reason(s)) is not None})
        if len(reasons) > 1:
            yield RejectionFinding(slice_, SEVERAL_REASONS, _split(rule, reasons, guard))
        elif guard is not None and reasons and reasons[0] in guard.reasons:
            reason = (
                f"invariant Rule {rule.name!r} is refused only by {guard.aggregate}'s lifecycle:"
                f" give it the guarantor kind 'Code-model constraint', detail \"{guard.detail}\""
            )
            yield RejectionFinding(slice_, LIFECYCLE_ONLY, reason)


def _split(rule: Rule, reasons: list[str], guard: _Guard | None) -> str:
    """Return why a Rule refusing with `reasons` splits, and which Rule the guard's reason makes."""
    listed = ", ".join(repr(r) for r in reasons[:-1]) + f" and {reasons[-1]!r}"
    split = (
        f"invariant Rule {rule.name!r} refuses for the reasons {listed}:"
        " split it into one invariant Rule per reason"
    )
    if guard is None:
        return split
    return split + "".join(
        f"; the Rule for {r!r}, the refusal of {guard.aggregate}'s lifecycle,"
        " takes the lifecycle's Guarantor"
        for r in reasons
        if r in guard.reasons
    )


def _guard(board: Board, slice_: Slice) -> _Guard | None:
    """Return the lifecycle guard of the Slice's command, its reasons read across the context.

    None for a command of no lifecycle, or one allowed in no state: that is the lifecycle
    check's to report, so the Scenarios of such a command are not read for the guard either.
    """
    owner = board.owners.get(slice_.name)
    stated = None if owner is None else owner.lifecycle
    if owner is None or stated is None or not stated.allowed_in.get(slice_.name):
        return None
    somewhere = {command for command, states in stated.allowed_in.items() if states}
    judged = (j for j in judge(owner, board.model.slices) if j.command in somewhere)
    allowed = stated.allowed_in[slice_.name]
    return _Guard(owner.name, slice_.name, allowed, guard_reasons(judged))


def _reason(scenario: Scenario) -> str | None:
    """Return the reason the Scenario refuses with, None for a Then that is no refusal of its own.

    The Input gate's two refusals are the gate's, not the command's.
    """
    then = scenario.then
    return then.reason if isinstance(then, Rejected) and not gate_refusal(then) else None


def _refusing_outcomes(slice_: Slice) -> Iterator[Violation]:
    for rule, scenario in slice_.ruled_scenarios:
        if rule.category in OUTCOMES and isinstance(scenario.then, Rejected):
            reason = (
                f"Scenario {scenario.title!r} of {rule.category} Rule {rule.name!r} refuses"
                " the command; a refusal sits under the invariant or validation it enforces"
            )
            yield Violation(OUTCOME_REFUSES, slice_path(slice_), reason)


def _outcome_events(slice_: Slice) -> frozenset[str]:
    return frozenset(
        outcome.event
        for rule, scenario in slice_.ruled_scenarios
        if rule.category in OUTCOMES and isinstance(scenario.then, Recorded)
        for outcome in scenario.then.events
    )


def _rejects(scenario: Scenario, outcomes: frozenset[str]) -> bool:
    then = scenario.then
    if isinstance(then, Rejected):
        return True
    return isinstance(then, Recorded) and not any(e.event in outcomes for e in then.events)


def _unrejected(slice_: Slice) -> Iterator[Violation]:
    outcomes = _outcome_events(slice_)
    for rule in slice_.rules:
        if _needs_a_rejection(rule) and not any(_rejects(s, outcomes) for s in rule.scenarios):
            reason = (
                f"invariant Rule {rule.name!r} has no rejecting Scenario and names no Guarantor"
            )
            yield Violation(WITHOUT_REJECTION, slice_path(slice_), reason)


def _needs_a_rejection(rule: Rule) -> bool:
    return rule.category is RuleCategory.INVARIANT and rule.guarantor is None
