"""One rejection per invariant Rule per command (HAR-MODEL-ONEREJ, ADR-0035).

An invariant Rule's home is the statement in the command's decide Fill that
constructs the Rule's declared rejection, and the trust ledger finds the home
by that rejection. So each invariant Rule a command owns declares exactly one:
with none the ledger finds no home, with two the home is ambiguous. A Rule
that names a Guarantor has no rejection to find and is not counted. The
Rule's category is the Context model's.
"""

from collections import Counter
from typing import TYPE_CHECKING

from payload.programs.code_model import aggregate_path
from payload.programs.context_model import RuleCategory
from payload.programs.model_constraints.violation import Violation

if TYPE_CHECKING:
    from collections.abc import Iterator

    from payload.programs.code_model import CodeCommand
    from payload.programs.context_model import Rule
    from payload.programs.model_constraints.models import Models

WITHOUT = "invariant-rule-without-rejection"
SEVERAL = "invariant-rule-with-rejections"


def one_rejection(models: Models) -> list[Violation]:
    """Return a violation per invariant Rule a command owns with no rejection, or with several."""
    slices = {slice_.name: slice_ for slice_ in models.context.slices}
    violations = []
    for aggregate in models.code.aggregates:
        for command in aggregate.commands:
            slice_ = slices.get(command.slice)
            rules = () if slice_ is None else slice_.rules
            violations += [
                Violation(rule, aggregate_path(aggregate.name), reason)
                for rule, reason in _miscounted(command, rules)
            ]
    return violations


def _miscounted(command: CodeCommand, rules: tuple[Rule, ...]) -> Iterator[tuple[str, str]]:
    """Yield the tool rule and the reason for each owned invariant Rule not declared once."""
    counts = Counter(rejection.rule for rejection in command.rejections)
    for rule in rules:
        if not _needs_a_rejection(rule) or rule.name not in command.rules:
            continue
        count = counts[rule.name]
        where = f"invariant Rule {rule.name!r} of command {command.name!r}"
        if count == 0:
            yield WITHOUT, f"{where} declares no rejection"
        elif count > 1:
            yield SEVERAL, f"{where} declares {count} rejections"


def _needs_a_rejection(rule: Rule) -> bool:
    return rule.category is RuleCategory.INVARIANT and rule.guarantor is None
