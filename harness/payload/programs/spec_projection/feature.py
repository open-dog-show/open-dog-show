"""The Feature ticket as the Spec projection reads and writes it (ADR-0038): input, then Spec.

A Feature ticket's body has two states: the storm's input, its six sections,
and below them the Spec the projection renders. A marker line parts the two,
so a second rendering replaces the first and never touches the six sections.
The Spec reads its name from the ticket's title, which is the feature's, its
goal from Why's first paragraph, and the journeys it names from Where's
Journeys line. A storm
branch, `storm/<n>-<feature>`, names its Feature ticket by `<n>`.
"""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.feature_cut.tickets import named_journeys
from payload.programs.fit_check.map_body import section_or_empty

if TYPE_CHECKING:
    from payload.programs.github import Issue

MARKER = (
    "<!-- The Spec below is rendered by the Spec projection from the Context model: "
    "change the model, never this text. -->"
)
STORM_BRANCH = re.compile(r"storm/(?P<ticket>[1-9]\d*)-[a-z0-9]+(?:-[a-z0-9]+)*")


@dataclass(frozen=True)
class Feature:
    """What the Spec reads from its Feature ticket: its number, its name, its goal, its journeys.

    `name` is the ticket's title, which is the Spec's name; `goal` is Why's
    first paragraph, the goal, its impacts and examples left on the ticket;
    `journeys` are the names Where's Journeys line gives, in its order.
    """

    number: int
    name: str
    goal: str
    journeys: tuple[str, ...]


def storm_ticket(branch: str) -> int | None:
    """Return the Feature ticket a storm branch names, or None when `branch` is no storm branch."""
    matched = STORM_BRANCH.fullmatch(branch)
    return int(matched["ticket"]) if matched else None


def feature(issue: Issue) -> Feature:
    """Return what the Spec reads from the Feature ticket, from its input above any Spec."""
    body = storm_input(issue.body)
    journeys = named_journeys(section_or_empty(body, "## Where"))
    goal = section_or_empty(body, "## Why").replace("\r\n", "\n").split("\n\n", 1)[0]
    return Feature(issue.number, issue.title, goal.strip(), journeys)


def storm_input(body: str) -> str:
    """Return the Feature ticket's body above its Spec: the six sections, its trailing space cut."""
    return body.split(MARKER, 1)[0].rstrip()


def signed_spec(body: str) -> str | None:
    """Return the Spec a Feature ticket's body holds below its marker, or None before a storm."""
    _input, marker, spec = body.partition(MARKER)
    return spec.lstrip() if marker else None


def with_spec(body: str, spec: str) -> str:
    """Return the Feature ticket's body with `spec` below its six sections, after the marker.

    A Spec rendered before is replaced whole; the six sections are kept as written.
    """
    return f"{storm_input(body)}\n\n{MARKER}\n\n{spec}"
