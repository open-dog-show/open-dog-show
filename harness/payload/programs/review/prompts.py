"""The prompt assembler (ADR-0030, ADR-0031, ADR-0046): three class prompts and one per Finding.

Every prompt is rendered from the review's inputs alone, so the same inputs
give the same bytes, and no reviewer or Verifier is asked to read the repo:
the prompt holds all it may judge. Rule compliance gets the quotable Rule
lines whose `paths:` match the Diff, never a line only a Gate carries in the
context kind, each with the aspect it judges where a Gate carries the rest,
the glossary terms the Diff uses and its Candidate set; definite defect gets its rules, what the
change is for and its Candidate set; disposition gets each script-fed hit
with its kind's dispositions verbatim and what the change is for. A class
with nothing to judge gets no prompt and says why: rule compliance reports
that no rule matched rather than invent one. The Verifier's prompt holds one
Finding, the hunk it cites or its hit's own lines, and what it rests on, the
rule with its scope, the glossary entry, what the change is for, or the
dispositions; never the whole Diff. Each prompt's words are a template under
`prompts/`.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from payload.programs.judgement_set.model import ReviewClass
from payload.programs.review.glossary import GLOSSARY_ROW
from payload.programs.review.inputs import holds_quote

if TYPE_CHECKING:
    from collections.abc import Mapping

    from payload.programs.review.findings import Finding
    from payload.programs.review.inputs import ReviewInputs
    from payload.programs.review.rule_lines import QuotableLine

TEMPLATES = Path(__file__).parent / "prompts"
VERIFIER = "verifier.md.j2"
RETRY = "retry.md.j2"
# The order the classes are asked in, and the order deduplication keeps copies by.
ORDER = (ReviewClass.COMPLIANCE, ReviewClass.DEFECT, ReviewClass.DISPOSITION)
EMPTY = "the diff changes nothing"
NOTHING: Mapping[ReviewClass, str] = MappingProxyType(
    {
        ReviewClass.COMPLIANCE: (
            "no rule's paths match the touched files, and the change uses no glossary term "
            "and has no candidate: no rule matched"
        ),
        ReviewClass.DEFECT: (
            "no definite-defect rule's paths match the touched files, and it has no candidate"
        ),
        ReviewClass.DISPOSITION: "no script flagged anything to dispose",
    }
)


@dataclass(frozen=True)
class Assembly:
    """Each class's prompt, in the order they are asked, and why each other class has none."""

    prompts: tuple[tuple[ReviewClass, str], ...]
    skipped: tuple[tuple[ReviewClass, str], ...]


def assemble(inputs: ReviewInputs) -> Assembly:
    """Return the three classes' prompts from `inputs` alone, each class without one skipped."""
    prompts: list[tuple[ReviewClass, str]] = []
    skipped: list[tuple[ReviewClass, str]] = []
    for review in ORDER:
        why = _nothing(review, inputs)
        if why is None:
            prompts.append((review, class_prompt(review, inputs)))
        else:
            skipped.append((review, why))
    return Assembly(tuple(prompts), tuple(skipped))


def _nothing(review: ReviewClass, inputs: ReviewInputs) -> str | None:
    """Return why `review` has nothing to judge in `inputs`, None when it has something."""
    if not inputs.diff.files:
        return EMPTY
    held = {
        ReviewClass.COMPLIANCE: (inputs.rules[review], inputs.glossary, inputs.candidates[review]),
        ReviewClass.DEFECT: (inputs.rules[review], inputs.candidates[review]),
        ReviewClass.DISPOSITION: (inputs.candidates[review],),
    }[review]
    return None if any(held) else NOTHING[review]


def class_prompt(review: ReviewClass, inputs: ReviewInputs) -> str:
    """Return the prompt that asks the reviewer of `review` for its Findings over `inputs`."""
    return _render(f"{review.value}.md.j2", _view(inputs) | _class_view(review, inputs))


def verifier_prompt(finding: Finding, inputs: ReviewInputs) -> str:
    """Return the prompt that asks a Verifier to disprove `finding`, with what it rests on alone."""
    quotable = inputs.quotable(finding.review_class, finding.row)
    quoted = [text for text in quotable if holds_quote(text, finding.quote)] or list(quotable)
    view = _view(inputs) | {
        "finding": finding,
        "claim": _claim(finding),
        "hunk": None if finding.line is None else inputs.diff.citing(finding.file, finding.line),
        "quoted": quoted,
        "rule": _rule(finding, inputs),
        "contracts": inputs.contract_of(finding.file),
    }
    return _render(VERIFIER, view)


def _rule(finding: Finding, inputs: ReviewInputs) -> QuotableLine | None:
    """Return the Rule line a Finding rests on: the one its quote is from, else its row's own.

    A quote from a glossary entry rests on no Rule line.
    """
    lines = [line for line in inputs.rules[finding.review_class] if line.row == finding.row]
    if not finding.quote:
        return lines[0] if lines else None
    return next((line for line in lines if holds_quote(line.text, finding.quote)), None)


def retry_prompt(prompt: str, answer: str, why: str) -> str:
    """Return `prompt` again, with the answer that could not be read and why, to answer anew."""
    return _render(RETRY, {"prompt": prompt.rstrip("\n"), "answer": answer, "why": why})


def _claim(finding: Finding) -> dict[str, object]:
    """Return the Finding as its Verifier reads it: what it claims, without the reviewer's model."""
    claim: dict[str, object] = {"row": finding.row, "file": finding.file}
    if finding.line is not None:
        claim["line"] = finding.line
    claim["claim"] = finding.claim
    if finding.quote:
        claim["quote"] = finding.quote
    if finding.proof:
        claim["proof"] = finding.proof
    return claim


def _view(inputs: ReviewInputs) -> dict[str, object]:
    return {
        "context": inputs.context,
        "intent": inputs.intent,
        "files": inputs.diff.files,
        "contracts": inputs.contracts,
    }


def _class_view(review: ReviewClass, inputs: ReviewInputs) -> dict[str, object]:
    return {
        "rules": inputs.rules[review],
        "glossary": inputs.glossary if review is ReviewClass.COMPLIANCE else (),
        "glossary_row": GLOSSARY_ROW,
        "candidates": inputs.candidates[review],
    }


def _render(template: str, view: dict[str, object]) -> str:
    templates = Environment(
        loader=FileSystemLoader(TEMPLATES),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
        trim_blocks=True,
        lstrip_blocks=True,
        autoescape=False,  # noqa: S701 - renders a Markdown prompt, not HTML, so nothing is escaped
    )
    templates.filters.update(json=_json)
    return templates.get_template(template).render(view)


def _json(document: object) -> str:
    return json.dumps(document, indent=2, ensure_ascii=False)
