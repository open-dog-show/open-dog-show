"""The Hole prompts (ADR-0027, ADR-0046): the filler's and the Verifier's, one Hole each.

A prompt carries the Hole as the ledger would hold it, its judgement-set row's
own text, the JSON Schema its kind's choice must fit, the types the Draft's
Code model declares, the Context model files its evidence reaches, and the one
JSON answer it asks for; nothing else. It asks the model to read no generated
code and no other file, which the prompt alone does not enforce: the call runs
with the runtime's own tools. The Verifier's prompt adds the fill, without the
filler's model, and its own row's text. A filler's retry adds its rejected answer and
why. Each prompt's words are a template under `prompts/`, and a kind's own
judgement guidance, where it has any, is its file under `prompts/kinds/`,
named for the kind: each is a unit a Replay case exercises. The schema's field
descriptions say what a choice's keys mean; the guidance says how to judge.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from payload.programs.files import yaml_text
from payload.programs.names import kebab
from payload.programs.translation.ledger import choice_schema, hole_document

if TYPE_CHECKING:
    from payload.programs.judgement_set.model import HarnessRow
    from payload.programs.translation.holes import Hole
    from payload.programs.translation.ledger import LedgerEntry

TEMPLATES = Path(__file__).parent / "prompts"
KINDS = TEMPLATES / "kinds"
FILLER = "filler.md.j2"
VERIFIER = "verifier.md.j2"
FOOTNOTE = re.compile(r"\[\^\d+\]")


@dataclass(frozen=True)
class Grounding:
    """A judgement-set row's own words: its id, its judgement and its grounding."""

    row: str
    judgement: str
    text: str

    @classmethod
    def of(cls, row: HarnessRow) -> Grounding:
        """Return the row's words, its footnote markers dropped, since no footnote travels along."""
        return cls(row.id, row.judgement, FOOTNOTE.sub("", row.grounding))


@dataclass(frozen=True)
class EvidenceFile:
    """One Context model file a Hole's evidence reaches, by its path under `context-model/`."""

    path: str
    text: str


@dataclass(frozen=True)
class Retry:
    """A rejected answer the filler is asked to mend: its text and why it was rejected."""

    answer: str
    why: str


@dataclass(frozen=True)
class Briefing:
    """What a Hole's prompts carry beside the Hole: the context, its row, the evidence files.

    `types` names every type the Draft's Code model declares, a typed field's
    choices. `previous` is the entry a re-run re-opened the Hole from, shown
    to the filler; None for a Hole never filled.
    """

    context: str
    row: Grounding
    files: tuple[EvidenceFile, ...]
    types: tuple[str, ...]
    previous: LedgerEntry | None = None


def filler_prompt(hole: Hole, briefing: Briefing, retry: Retry | None = None) -> str:
    """Return the prompt that asks the filler to choose one option for `hole`, or none.

    With `retry`, it shows the answer rejected and why, and asks for it mended.
    """
    previous = briefing.previous
    shown = None if previous is None else {"choice": previous.choice, "reason": previous.reason}
    return _render(FILLER, _view(hole, briefing) | {"retry": retry, "previous": shown})


def verifier_prompt(entry: LedgerEntry, briefing: Briefing, verifying: Grounding) -> str:
    """Return the prompt that asks the Verifier to disprove the fill `entry` records."""
    fill = {"choice": entry.choice, "reason": entry.reason}
    return _render(VERIFIER, _view(entry.hole, briefing) | {"fill": fill, "verifying": verifying})


def _view(hole: Hole, briefing: Briefing) -> dict[str, object]:
    return {
        "context": briefing.context,
        "hole": hole,
        "document": hole_document(hole),
        "schema": choice_schema(hole.kind),
        "row": briefing.row,
        "files": briefing.files,
        "types": briefing.types,
        "guidance": _guidance(hole),
    }


def _guidance(hole: Hole) -> str:
    """Return the kind's guidance file under `prompts/kinds/`, or nothing when it has none."""
    path = KINDS / f"{kebab(hole.kind.value)}.md"
    return path.read_text(encoding="utf-8").strip() if path.is_file() else ""


def _render(template: str, view: dict[str, object]) -> str:
    templates = Environment(
        loader=FileSystemLoader(TEMPLATES),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
        trim_blocks=True,
        lstrip_blocks=True,
        autoescape=False,  # noqa: S701 - renders a Markdown prompt, not HTML, so nothing is escaped
    )
    templates.filters.update(yaml=_yaml, json=_json)
    return templates.get_template(template).render(view)


def _yaml(document: object) -> str:
    return yaml_text(document).rstrip("\n")


def _json(document: object) -> str:
    return json.dumps(document, indent=2, ensure_ascii=False)
