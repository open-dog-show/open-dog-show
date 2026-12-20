"""The Payload's built Candidate-set scripts, the list the Gate runner runs beside the Gates.

A script joins by adding its `SCRIPT`; its hits are candidates for the
disposition class, never a Gate's failure (`script.py`). The Mutation signal's
Survivors are candidates too, but the signal runs in the mutation job, after
the Claim, and never here (`runner/mutation.py`).
"""

from payload.programs.candidates import conformance, scenario_literal

SCRIPTS = (scenario_literal.SCRIPT, conformance.SCRIPT)
