"""Every Given event of another aggregate is covered, HAR-GATE-DMCOV.

Crisp over the two models (ADR-0024, ADR-0078): a command Scenario whose Given
holds an event of another aggregate or instance needs a Decision model that
reads that event, or an Existence check on the aggregate that event starts, or
the generated handler never sees it (`model_constraints.coverage`). Coverage
is by event name, not by instance.
"""

from payload.programs.gates.constraint import GateConstraints, constraint_gate, read_models
from payload.programs.gates.gate import TRANSLATION_PR
from payload.programs.gates.hit import Rule
from payload.programs.model_constraints import coverage

ROW = "HAR-GATE-DMCOV"
UNCOVERED = Rule(ROW, coverage.UNCOVERED, ROW)
RULES = (UNCOVERED,)

GATE = constraint_gate(
    GateConstraints(
        ROW, RULES, read_models, coverage.decision_model_coverage, stages=TRANSLATION_PR
    )
)
