"""The implement prompt (ADR-0021, ADR-0032, ADR-0033): one Slice ticket, filled Rule by Rule.

The prompt hands the implement run its ticket, the Slice's Rules in the order
red-green takes them, and the commands of its loop. The order is the
rejections first, since they fix the validating type and the aggregate's
assertions the happy path relies on, then the happy and alternative paths,
then the policies, which react to the events the paths produce: validations,
invariants, happy paths, alternative paths, policies, each category in file
order. Each Rule is named by its group's title among the generated Scenario
tests, which the target's stack's test runner selects by. After green comes one refactor pass
inside the Fill files, then the Gate runner, a Claim; a Scenario the run
cannot fill as signed is a Stop. The Gate runner and the Stop are the
Payload's programs, run from its uv project at the context's home. A re-fill
ticket's run works on a branch of its own, named for its ticket, so it never
carries on with the branch an earlier Slice ticket of the same Slice left
behind; the action has cut it from the Translation branch before the run
starts. Every text here is the target's: it names no harness ADR.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from payload.programs.commands import program_command
from payload.programs.context_model import RuleCategory
from payload.programs.evidence.fields import FIELDS
from payload.programs.names import kebab
from payload.programs.scenario_names import rule_title

if TYPE_CHECKING:
    from payload.programs.context_model import Rule, Slice

TEMPLATES = Path(__file__).parent / "prompts"
PROMPT = "implement.md.j2"
BRANCH_PREFIX = "slice/"
REFILL_INFIX = "-refill-"
RED_GREEN_ORDER = (
    RuleCategory.VALIDATION,
    RuleCategory.INVARIANT,
    RuleCategory.HAPPY_PATH,
    RuleCategory.ALTERNATIVE_PATH,
    RuleCategory.POLICY,
)


@dataclass(frozen=True)
class StackRunner:
    """The stack's test runner: the command selecting tests by title, and its permission rule."""

    run_by_title: str
    rule: str


@dataclass(frozen=True)
class ImplementRequest:
    """What the implement run is handed: the Slice ticket and its body, the context, the Slice.

    `tests` is the target's stack's test runner, which the run's method calls;
    `translation` the Translation branch a re-fill ticket's pull request merges
    into, None for a Slice ticket's, which merges into main.
    """

    ticket: int
    body: str
    context: str
    slice_: Slice
    home: Path
    tests: StackRunner
    translation: str | None = None


@dataclass(frozen=True)
class RuleLine:
    """One Rule as the prompt lists it: its test group's title and its kind, with its article."""

    title: str
    kind: str


def rule_order(slice_: Slice) -> tuple[Rule, ...]:
    """Return the Slice's Rules in red-green order, each category's in file order."""
    return tuple(sorted(slice_.rules, key=lambda rule: RED_GREEN_ORDER.index(rule.category)))


def branch(request: ImplementRequest) -> str:
    """Return the branch the implement run works on: the Slice's, or the re-fill ticket's own."""
    name = f"{BRANCH_PREFIX}{kebab(request.slice_.name)}"
    return name if request.translation is None else f"{name}{REFILL_INFIX}{request.ticket}"


def implement_prompt(request: ImplementRequest) -> str:
    """Return the prompt the implement run is started on."""
    templates = Environment(
        loader=FileSystemLoader(TEMPLATES),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
        trim_blocks=True,
        lstrip_blocks=True,
        autoescape=False,  # noqa: S701 - renders a Markdown prompt, not HTML, so nothing is escaped
    )
    return templates.get_template(PROMPT).render(
        slice=request.slice_.name,
        context=request.context,
        ticket=request.ticket,
        body=request.body.strip(),
        branch=branch(request),
        translation=request.translation,
        run_by_title=request.tests.run_by_title,
        rules=[_line(rule) for rule in rule_order(request.slice_)],
        fields=FIELDS,
        runner=program_command("runner.program", f'"{request.home}"'),
        stop=_stop(request),
    )


def _line(rule: Rule) -> RuleLine:
    article = "an" if rule.category[0] in "aeiou" else "a"
    return RuleLine(rule_title(rule.name), f"{article} {rule.category}")


def _stop(request: ImplementRequest) -> str:
    return program_command(
        "runner.stop",
        f'"{request.home}"',
        "<kind>",
        f"--ticket {request.ticket}",
        f'--subject "{request.slice_.name}"',
        '--diagnosis "<one paragraph>"',
    )
