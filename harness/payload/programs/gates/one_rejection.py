"""One rejection per invariant Rule per command, HAR-MODEL-ONEREJ (ADR-0035).

The trust ledger finds an invariant Rule's home by its declared rejection, so
each invariant Rule a command owns declares exactly one (`rejections`).
"""

from payload.programs.gates.constraint import GateConstraints, constraint_gate, read_models
from payload.programs.gates.gate import GATE_JOB_AND_TRANSLATION_PR
from payload.programs.gates.hit import Rule
from payload.programs.model_constraints import rejections

ROW = "HAR-MODEL-ONEREJ"
WITHOUT = Rule(ROW, rejections.WITHOUT, ROW)
SEVERAL = Rule(ROW, rejections.SEVERAL, ROW)
RULES = (WITHOUT, SEVERAL)

GATE = constraint_gate(
    GateConstraints(
        ROW, RULES, read_models, rejections.one_rejection, stages=GATE_JOB_AND_TRANSLATION_PR
    )
)
