"""The whole-map proposals (ADR-0052, HAR-CHART-03): a discovery step on its Model assignment.

No signal over one capability shows that the capabilities together imply a
different cut, so an agent proposes a few: a split, a merge, a new or a
retired context, each naming the capabilities behind it with one reason. The
proposals have no enumerated options, so this is a discovery and not a Hole.
The prompt holds the capability list and the context map, and nothing else:
the step runs with no tools. Their number is capped by Payload config, the
prompt asking for at most the cap and the program keeping the first that
many, counting the rest. A kept proposal that names a capability off the
list, or a context the map contradicts, is an invalid answer, since the
human could not rule it; a dropped one is never read.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from payload.programs.files import PAYLOAD, read_yaml
from payload.programs.fit_check.items import Item, ItemKind
from payload.programs.headless.answer import AnswerInvalidError, json_answer
from payload.programs.headless.step import ask
from payload.programs.schemas import Definition, validate

if TYPE_CHECKING:
    from payload.programs.fit_check.context_map import ContextMap
    from payload.programs.fit_check.map_body import Capability
    from payload.programs.headless.claude import Headless

CAP_FILE = PAYLOAD / "fit-check-cap.yml"
SCHEMA = "fit-check.schema.json"
TEMPLATES = Path(__file__).parent / "prompts"
PROMPT = "proposals.md.j2"
SOURCE = "the Fit check's whole-map proposals"


@dataclass(frozen=True)
class ProposalInputs:
    """What the proposals are asked over: the What list, the context map, and the cap."""

    capabilities: tuple[Capability, ...]
    context_map: ContextMap
    cap: int


@dataclass(frozen=True)
class Proposed:
    """The proposals kept, at most the cap, and how many past it were dropped."""

    items: tuple[Item, ...]
    dropped: int


def load_cap(path: Path = CAP_FILE) -> int:
    """Return the cap on the whole-map proposals at `path`, the Payload's by default."""
    document = read_yaml(path)
    validate(document, Definition(SCHEMA, "cap"), path.name)
    return int(cast("dict[str, Any]", document)["proposals"])


def proposals_prompt(inputs: ProposalInputs) -> str:
    """Return the prompt that asks for at most the cap of whole-map proposals."""
    templates = Environment(
        loader=FileSystemLoader(TEMPLATES),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
        trim_blocks=True,
        lstrip_blocks=True,
        autoescape=False,  # noqa: S701 - renders a Markdown prompt, not HTML, so nothing is escaped
    )
    return templates.get_template(PROMPT).render(
        cap=inputs.cap,
        capabilities=inputs.capabilities,
        context_map=inputs.context_map.text,
    )


def propose(headless: Headless, model: str, inputs: ProposalInputs) -> Proposed:
    """Ask `model` for the whole-map proposals through `headless`, and return them read.

    Raises:
        ModelUnavailableError: another model answered, or none did.
        AnswerInvalidError: the answer is no proposal list the human could rule.
    """
    return read_proposals(ask(headless, model, proposals_prompt(inputs)).text, inputs)


def read_proposals(text: str, inputs: ProposalInputs) -> Proposed:
    """Return the first `cap` proposals the answer holds, each checked; one dropped is not."""
    proposals = json_answer(text, Definition(SCHEMA, "answer"), SOURCE)["proposals"]
    kept = tuple(_item(proposal, inputs) for proposal in proposals[: inputs.cap])
    return Proposed(kept, max(len(proposals) - inputs.cap, 0))


def _item(proposal: dict[str, Any], inputs: ProposalInputs) -> Item:
    item = Item(
        ItemKind(proposal["kind"]),
        tuple(proposal["capabilities"]),
        tuple(proposal["contexts"]),
        proposal["reason"],
    )
    listed = {capability.name for capability in inputs.capabilities}
    why = [f"{name} is not on the What list" for name in item.capabilities if name not in listed]
    why.extend(_contradicted(item, inputs.context_map.contexts))
    if why:
        msg = f"{SOURCE}: {item.kind} {', '.join(item.contexts)}: {'; '.join(why)}"
        raise AnswerInvalidError(msg)
    return item


def _contradicted(item: Item, mapped: tuple[str, ...]) -> list[str]:
    """Return why the map contradicts what the proposal says about its contexts; none if not."""
    count = len(item.contexts)
    if item.kind is ItemKind.MERGE and count < 2:  # noqa: PLR2004 - a merge joins two or more
        return [f"merge names two contexts or more, not {count}"]
    if item.kind is not ItemKind.MERGE and count != 1:
        return [f"{item.kind} names one context, not {count}"]
    if item.kind is ItemKind.NEW:
        return [f"new context names {n}, which is on the map" for n in item.contexts if n in mapped]
    return [
        f"{item.kind} names {n}, which is not on the map" for n in item.contexts if n not in mapped
    ]
