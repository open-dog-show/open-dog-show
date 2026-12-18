"""The Stop's eight kinds and the Handover it posts on the ticket (ADR-0032, ADR-0047).

Each kind has one fixed destination: the three Scenario kinds go to the Storm,
law change, broader repair, cap reached and model unavailable to the human,
and a red Journey to a repair ticket. The Handover is the typed record a Stop
posts: the kind, the subject by name, the agent's diagnosis as one free
paragraph, a proposed Hot spot text where the destination is the Storm, the
Failure identities with their counts, the last Evidence report, and the
branch and commit the work stopped on. Its first line marks it and its kind,
so CI finds a posted Handover among the ticket's comments, and the local
runner the copy `stop` keeps in the runner's folder; the Claude Code `Stop`
hook reads the branch that copy stopped on back from its opening.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.evidence.fields import RUNNER_FOLDER
from payload.programs.github import Label

if TYPE_CHECKING:
    from collections.abc import Iterator

    from payload.programs.runner.counter import Tally

HANDOVER_OPEN = "<!-- gate-runner handover "
HANDOVER_CLOSE = " -->"
HANDOVER = f"{RUNNER_FOLDER}/handover.md"
# The opening's last sentence, which ends its line; a subject quoting one is earlier on it.
STOPPED_ON = re.compile(r"Stopped on `(?P<branch>[^`]+)` at `(?P<commit>[0-9a-f]+)`\.$", re.M)
LABEL_PREFIX = "stopped:"
LABEL_COLOR = "B60205"
STOP_USAGE = (
    "python -m payload.programs.runner.stop <home> cap-reached --ticket <n> "
    "--subject <name> --diagnosis <paragraph>"
)


class Destination(StrEnum):
    """Where a Stop hands the work: who reopens the ticket."""

    STORM = "the Storm"
    HUMAN = "the human"
    REPAIR = "a repair ticket"


class StopKind(StrEnum):
    """The eight kinds of Stop, each by the slug its `stopped:<kind>` label carries."""

    WRONG_SCENARIO = "wrong-scenario"
    AMBIGUOUS_SCENARIO = "ambiguous-scenario"
    MISSING_SCENARIO = "missing-scenario"
    LAW_CHANGE = "law-change"
    BROADER_REPAIR = "broader-repair"
    CAP_REACHED = "cap-reached"
    MODEL_UNAVAILABLE = "model-unavailable"
    RED_JOURNEY = "red-journey"

    @property
    def glossary_name(self) -> str:
        """Return the kind's name as the glossary writes it, such as `Wrong Scenario`."""
        return CATALOGUE[self].name

    @property
    def destination(self) -> Destination:
        """Return where the kind hands the work."""
        return CATALOGUE[self].destination

    @property
    def label(self) -> Label:
        """Return the `stopped:<kind>` label the Stop puts on the ticket."""
        description = f"A Stop of kind {self.glossary_name}, handed to {self.destination}"
        return Label(f"{LABEL_PREFIX}{self}", LABEL_COLOR, description)


@dataclass(frozen=True)
class Entry:
    """One kind's row of the Stop catalogue: its glossary name and its destination."""

    name: str
    destination: Destination


CATALOGUE = MappingProxyType(
    {
        StopKind.WRONG_SCENARIO: Entry("Wrong Scenario", Destination.STORM),
        StopKind.AMBIGUOUS_SCENARIO: Entry("Ambiguous Scenario", Destination.STORM),
        StopKind.MISSING_SCENARIO: Entry("Missing Scenario", Destination.STORM),
        StopKind.LAW_CHANGE: Entry("Law change", Destination.HUMAN),
        StopKind.BROADER_REPAIR: Entry("Broader repair", Destination.HUMAN),
        StopKind.CAP_REACHED: Entry("Cap reached", Destination.HUMAN),
        StopKind.MODEL_UNAVAILABLE: Entry("Model unavailable", Destination.HUMAN),
        StopKind.RED_JOURNEY: Entry("Red Journey", Destination.REPAIR),
    }
)


@dataclass(frozen=True)
class Stopped:
    """Where the work stopped: the branch and the commit."""

    branch: str
    commit: str


@dataclass(frozen=True)
class Handover:
    """The typed record a Stop posts; `report` is None when no Claim wrote one.

    `hot_spot` is the proposed Hot spot text, given only where the destination is the Storm.
    """

    kind: StopKind
    subject: str
    diagnosis: str
    hot_spot: str | None
    stopped: Stopped
    tally: Tally
    report: str | None


def problems(handover: Handover) -> tuple[str, ...]:
    """Return what keeps the Handover from being posted; none when it is whole."""
    return tuple(_problems(handover))


def _problems(handover: Handover) -> Iterator[str]:
    if not handover.subject.strip():
        yield "the subject is empty: name the Slice, Rule, Scenario, region, Finding or Journey"
    diagnosis = handover.diagnosis.strip()
    if not diagnosis:
        yield "the diagnosis is empty: write it as one free paragraph"
    elif "\n\n" in diagnosis.replace("\r\n", "\n"):
        yield "the diagnosis is more than one paragraph"
    kind = handover.kind
    storm = kind.destination is Destination.STORM
    if storm and not (handover.hot_spot or "").strip():
        yield f"a {kind.glossary_name} Stop goes to the Storm and needs a proposed Hot spot"
    if not storm and handover.hot_spot is not None:
        yield f"a {kind.glossary_name} Stop goes to {kind.destination}, not the Storm"


def handover_kind(body: str) -> StopKind | None:
    """Return the kind of Stop whose Handover the text is, or None when it is no Handover."""
    first = body.split("\n", 1)[0].strip()
    if not (first.startswith(HANDOVER_OPEN) and first.endswith(HANDOVER_CLOSE)):
        return None
    slug = first[len(HANDOVER_OPEN) : -len(HANDOVER_CLOSE)]
    return StopKind(slug) if slug in set(StopKind) else None


def stopped_on(body: str) -> Stopped | None:
    """Return where the Handover in `body` stopped, its branch and commit; None for no Handover."""
    if handover_kind(body) is None:
        return None
    found = STOPPED_ON.search(body)
    return None if found is None else Stopped(found["branch"], found["commit"])


def is_stopped_label(name: str) -> bool:
    """Whether a label is a `stopped:<kind>` label, an open Stop on its ticket."""
    return name.startswith(LABEL_PREFIX)


def render(handover: Handover) -> str:
    """Return the Handover as the Markdown comment the Stop posts, the same bytes every time."""
    kind = handover.kind
    opening = (
        f"A Stop of kind **{kind.glossary_name}** on **{handover.subject.strip()}**, handed to "
        f"{kind.destination}. Stopped on `{handover.stopped.branch}` at "
        f"`{handover.stopped.commit}`."
    )
    lines = [
        f"{HANDOVER_OPEN}{kind}{HANDOVER_CLOSE}",
        f"# Stop: {kind.glossary_name}",
        "",
        opening,
        "",
        "## Diagnosis",
        "",
        handover.diagnosis.strip(),
        "",
        *_hot_spot(handover.hot_spot),
        *_failures(handover.tally),
        *_report(handover.report),
    ]
    return "\n".join(lines).rstrip("\n") + "\n"


def _hot_spot(text: str | None) -> list[str]:
    return [] if text is None else ["## Proposed Hot spot", "", text.strip(), ""]


def _failures(counted: Tally) -> list[str]:
    counts = f"{counted.claims} Claims on `{counted.branch}`, {counted.failing} failing"
    lines = ["## Failure identities", "", f"{counts}, {counted.source}.", ""]
    if not counted.failures:
        return [*lines, "No Failure identity failed.", ""]
    return [
        *lines,
        "| Failure identity | Failures |",
        "|---|---|",
        *(f"| `{identity}` | {count} |" for identity, count in counted.failures),
        "",
    ]


def _report(report: str | None) -> list[str]:
    if report is None:
        return ["## Last Evidence report", "", "None: no Claim wrote one.", ""]
    return [
        "## Last Evidence report",
        "",
        "<details>",
        "<summary>The last Evidence report</summary>",
        "",
        report.strip(),
        "",
        "</details>",
        "",
    ]
