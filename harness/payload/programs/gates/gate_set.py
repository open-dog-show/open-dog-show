"""The Payload's built Gate set, the one list every caller iterates (ADR-0031, ADR-0050).

A Gate is built when it is listed here; the Self-test then holds every SF cell
it carries, and every tool rule it declares, to a dirty fixture. A Gate joins by
adding its `GATE`. The tool rules are derived from the set, never listed apart.
A Claim runs the Gates its pull request's kind places at a home of its
context kind (`gate.claimed`); `CLAIMED` is a Slice PR's at a stormed home,
the set less the Gates only a Translation PR, the integration workflow, the
closure job or the Spec review runs, and the Legacy-only ones; `LEGACY_CLAIMED`
is a Slice PR's at a Legacy home.
"""

from payload.programs.gates import (
    clone,
    closure,
    context_constraint,
    contract,
    coverage,
    crash,
    cross_context,
    decision_coverage,
    dependency,
    deviations_trailer,
    diff_coverage,
    evidence_claims,
    evidence_fields,
    exhaustive,
    fill_cast,
    fill_globals,
    fill_mut,
    journey,
    layout,
    ledger,
    lint,
    model,
    models,
    module_state,
    one_rejection,
    readonly,
    regen,
    safeties,
    scenario_count,
    scenarios,
    translation_check,
    tsconfig,
    type_check,
    unit_suite,
)
from payload.programs.gates.gate import claimed
from payload.programs.judgement_set.model import ContextKind
from payload.programs.pull_request_kind import PullRequestKind

GATES = (
    regen.GATE,
    readonly.GATE,
    ledger.GATE,
    model.GATE,
    one_rejection.GATE,
    decision_coverage.GATE,
    translation_check.GATE,
    context_constraint.GATE,
    contract.GATE,
    scenarios.GATE,
    scenario_count.GATE,
    unit_suite.GATE,
    coverage.GATE,
    diff_coverage.GATE,
    evidence_fields.GATE,
    evidence_claims.GATE,
    deviations_trailer.GATE,
    fill_cast.GATE,
    fill_mut.GATE,
    fill_globals.GATE,
    tsconfig.GATE,
    type_check.GATE,
    lint.GATE,
    module_state.GATE,
    exhaustive.GATE,
    dependency.GATE,
    cross_context.GATE,
    layout.GATE,
    safeties.GATE,
    models.GATE,
    journey.GATE,
    crash.GATE,
    closure.GATE,
    clone.GATE,
)
RULES = tuple(rule for gate in GATES for rule in gate.rules)
CLAIMED = claimed(GATES, PullRequestKind.SLICE)
LEGACY_CLAIMED = claimed(GATES, PullRequestKind.SLICE, ContextKind.LEGACY)
