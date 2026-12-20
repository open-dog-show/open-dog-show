"""The Translation's Gate, HAR-TR-CHECK (ADR-0027, ADR-0031, ADR-0074), placed on Translation PRs.

It runs the Translation once over the Diff and raises the translation check's
findings and the upstream refusal as hits: an open Hole and an entry no Hole
raised, on the ledger; a drifted declaration, on its `code-model/` file; and a
consumed event its upstream does not produce, on the context's Context model,
which HAR-TR-UPSTREAM is the row of. A drifted declaration is the drift
finding; its disposition, re-derive or override in the ledger, is the human's
at the Translation's approval, which no Gate carries (HAR-TR-DRIFT).

It reads two trees. The upstream is read at the Diff's base, main, since a
downstream Translation waits for its upstream's Context model on main (ADR-0043);
the context's own Context model, Code model and ledger are read at the tip, the
work tree. Any other refusal of the Translation raises, its row's red result.
A storm PR drifts by design until its Translation, so the Gate runs on a
Translation PR alone.
"""

from typing import TYPE_CHECKING

from payload.programs.code_model import load_code_model
from payload.programs.context_model import CONTEXT_FILE, load_context_model
from payload.programs.context_model import DIRECTORY as CONTEXT_MODEL
from payload.programs.gates.gate import TRANSLATION_PR, Gate
from payload.programs.gates.hit import Rule
from payload.programs.repo_contexts import read_other_contexts_at
from payload.programs.translation.check import CheckRule, translation_check
from payload.programs.translation.draft import translate
from payload.programs.translation.ledger import load_ledger
from payload.programs.translation.refusals import UpstreamMissingError

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from payload.programs.context_constraints.other_context import OtherContext
    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit

ROW = "HAR-TR-CHECK"
UPSTREAM_ROW = "HAR-TR-UPSTREAM"
HOLE_OPEN = Rule(ROW, CheckRule.HOLE_OPEN.value, ROW)
ENTRY_UNCLAIMED = Rule(ROW, CheckRule.ENTRY_UNCLAIMED.value, ROW)
DECLARATION_DRIFTED = Rule(ROW, CheckRule.DECLARATION_DRIFTED.value, ROW)
UPSTREAM_MISSING = Rule(ROW, "upstream-missing", UPSTREAM_ROW)
RULES = (HOLE_OPEN, ENTRY_UNCLAIMED, DECLARATION_DRIFTED, UPSTREAM_MISSING)
BY_CHECK = {rule.name: rule for rule in (HOLE_OPEN, ENTRY_UNCLAIMED, DECLARATION_DRIFTED)}
CONTEXT_PATH = f"{CONTEXT_MODEL}/{CONTEXT_FILE}"

type OthersAt = Callable[[Path, str], tuple[OtherContext, ...]]
"""What reads the repo's other Context models beside a home, as a revision holds them."""


def gate(*, others_at: OthersAt = read_other_contexts_at) -> Gate:
    """Return the Gate that runs the Translation over the Diff's tip, its upstream at the base.

    `others_at` reads the other Context models at a revision.

    Raises:
        TranslationError: a refusal other than the upstream's, such as a returned Slice.
        ModelInvalidError: a model or the ledger that does not load.
    """

    def run(diff: Diff) -> list[Hit]:
        context = load_context_model(diff.home)
        ledger = load_ledger(diff.home, context.name)
        try:
            translation = translate(context, ledger, others_at(diff.home, diff.base))
        except UpstreamMissingError as missing:
            return [UPSTREAM_MISSING.hit(CONTEXT_PATH, str(missing))]
        findings = translation_check(translation, load_code_model(diff.home))
        return [BY_CHECK[f.rule.value].hit(f.path, f.reason) for f in findings]

    return Gate(ROW, RULES, run, TRANSLATION_PR)


GATE = gate()
