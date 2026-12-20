"""The tickets the Feature cut opens (ADR-0038, ADR-0044): Effort, Feature and Journeys bodies.

The **Effort ticket** names its map on its first line, `Map: [<title>](<link>)`,
then carries the brief's Why and Who, the features grouped by capability,
each capability traced to the Decisions-so-far lines that shaped it, each
with its gist and any ADR it wrote, the lines the cut dropped, the map's
Out of scope, the appetite, and the empty Proposed Feature entries and
Deferred lists that Feature reviews fill. Its Feature tickets are its
sub-issues in the order they are taken. One line is to name the effort's
Walking skeleton, `Walking skeleton: <journey>`, which the Slice-ticket job
reads; the Journeys ticket's final decision writes it (`journeys_ticket`).

A **Feature ticket** holds one feature in one context in six sections. Why:
the goal, the impact and each capability's example of use. Who: the brief's
actors. Where: the context, its phase, the features that supply a domain
service it consumes, which the frontier offers for storming first, the
context map's relationships with its context at
either end, and the journeys, which the Journeys ticket names later on one
line the Spec projection reads, `- Journeys: <name>, <name>`. Bound by:
the Decisions-so-far lines that shaped it, and the effort's givens.
Assumed: those of its lines grounded on say-so. Still to check: each check
its lines name. One cut from a `/grill-with-docs` thread is written the same
way, from the thread's brief and its decisions, every one of which shaped it.

The **Journeys ticket** asks for each persona's journeys across the
features, its last decision the effort's Walking skeleton.

The **Big Picture storm ticket** the one-session route opens, when no
context the target knows holds a thread's capability, asks which context
does, names the capability as its scope, and holds the thread whole, for
the session that, once the storm has placed it, copies the thread out,
keyed anew, and proposes it again.
Every text here is the target's: it names no harness ADR.
"""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.feature_cut.closed_map import Grounding

if TYPE_CHECKING:
    from payload.programs.feature_cut.closed_map import ClosedMap, DecisionLine, Planned
    from payload.programs.feature_cut.cut import Cut, CutFeature
    from payload.programs.feature_cut.refusal import StormNeededError
    from payload.programs.feature_cut.thread import Thread
    from payload.programs.fit_check.context_map import ContextMap
    from payload.programs.fit_check.map_body import CapabilityLine
    from payload.programs.github import Issue

MAP_LINE = "Map: "
# The Effort ticket's line naming the Walking skeleton, the Journeys ticket's final decision.
WALKING_SKELETON_LINE = "Walking skeleton: "
# Where's first line: the one context the feature is in.
CONTEXT = "- Context: "
NOT_STATED = "Not stated on the map."
# Where's line naming the phase the feature falls in, read when a later ticket is inserted by it.
PHASE = "- Phase: "
# Where's line naming the features supplying a domain service it consumes, read by the frontier.
SUPPLIED_BY = "- Supplied by: "
SUPPLIED_BY_END = ", a domain service this feature consumes; storm it first"
BOLD = re.compile(r"\*\*(.+?)\*\*")
# Where's last line: the journeys the feature takes part in, which the Spec projection reads.
JOURNEYS = "- Journeys: "
NO_JOURNEYS = "none named yet; the Journeys ticket names them"
# The Effort ticket's feature list, and where in it the dropped lines start.
FEATURES, DROPPED = "## Features", "### Dropped at the cut"
ADDED_LATE = "- Added after the cut, through a `/grill-with-docs` thread."
STORM_TITLE = "Big Picture storm: "
STORM_ASKS = (
    "Run the `big-picture-storm` skill over the scope below. Its distillate goes to "
    "`CONTEXT-MAP.md` and `CONTEXT.md` through `/domain-modeling`. Keep a boundary broad "
    "when in doubt."
)
WAITING = (
    "A Feature ticket waits on this storm: the one-session `/grill-with-docs` thread below "
    "settled it, and the cut refused it until a context on `CONTEXT-MAP.md` holds its "
    "capability. Once this storm's pull request merges, write the thread to a file again, its "
    "`- Context:` line keyed to the context the storm decided, and run the one-session route "
    "on it."
)


class LateFeatureError(Exception):
    """The Effort ticket has no Features section, so a feature cut late cannot be added to it."""


@dataclass(frozen=True)
class Ticket:
    """An issue to open: its title and its body."""

    title: str
    body: str


@dataclass(frozen=True)
class Effort:
    """What every ticket of the cut is written from: the closed map, its context map, the list."""

    closed: ClosedMap
    context_map: ContextMap
    approved: Cut


def map_line(issue: Issue) -> str:
    """Return the Effort ticket's first line, naming its map by title with the link inside."""
    named = f"[{issue.title}]({issue.url})" if issue.url else f"{issue.title} (#{issue.number})"
    return f"{MAP_LINE}{named}"


def names_map(body: str, number: int) -> bool:
    """Whether an Effort ticket's body opens with the line naming map `number`."""
    first = body.replace("\r\n", "\n").split("\n", 1)[0].rstrip()
    return first.startswith(MAP_LINE) and first.endswith((f"/issues/{number})", f"(#{number})"))


def effort_ticket(effort: Effort) -> Ticket:
    """Return the Effort ticket of the closed map's cut."""
    closed = effort.closed
    sections = (
        map_line(closed.issue),
        _section("Why", closed.brief.why),
        _section("Who", closed.brief.who),
        _section("Features", _features(closed, effort.approved)),
        _section("Out of scope", closed.brief.out_of_scope or "Nothing named."),
        _section("Appetite", closed.brief.appetite or NOT_STATED),
        _section("Proposed Feature entries", "None yet."),
        _section("Deferred", "None yet."),
    )
    return Ticket(f"Effort: {closed.issue.title}", "\n\n".join(sections) + "\n")


def feature_ticket(effort: Effort, feature: CutFeature) -> Ticket:
    """Return the Feature ticket of one feature of the map's cut, in its six sections."""
    return feature_ticket_from(effort.closed, effort.context_map, feature)


def feature_ticket_from(planned: Planned, context_map: ContextMap, feature: CutFeature) -> Ticket:
    """Return the Feature ticket of one feature cut from a map or a thread, in six sections."""
    shaping = tuple(
        dict.fromkeys(decision for line in feature.lines for decision in planned.shaping(line))
    )
    sections = (
        _section("Why", _why(planned.brief.why, feature.lines)),
        _section("Who", planned.brief.who or NOT_STATED),
        _section("Where", _where(context_map, feature)),
        _section("Bound by", _bound_by(shaping, planned.brief.givens)),
        _section("Assumed", _assumed(shaping)),
        _section("Still to check", _still_to_check(shaping)),
    )
    return Ticket(feature.name, "\n\n".join(sections) + "\n")


def journeys_ticket(effort: Effort) -> Ticket:
    """Return the Journeys ticket over the cut's features and the brief's personas."""
    question = (
        "For each persona below, draft the journeys that persona takes across this effort's "
        "features, from that persona's seat, and decide each with the human. Name each accepted "
        "journey on the Where of every Feature ticket it crosses. The last decision is the "
        "effort's Walking skeleton."
    )
    features = "\n".join(
        f"- **{feature.name}**, in {feature.context}" for feature in effort.approved.features
    )
    sections = (
        _section("Question", question),
        _section("Personas", effort.closed.brief.who or NOT_STATED),
        _section("Features", features),
    )
    return Ticket(f"Journeys: {effort.closed.issue.title}", "\n\n".join(sections) + "\n")


def storm_ticket(thread: Thread, needed: StormNeededError) -> Ticket:
    """Return the Big Picture storm ticket placing the capability `needed` names, with the thread.

    `needed` says why no known context holds it: no context map, or a context not on it.
    """
    line, why = needed.capability, str(needed)
    scope = (
        f"- **{line.name}**: {line.example or NOT_STATED}\n"
        f"  - Impact: {line.impact or 'none named'}\n"
        f"  - Context: {', '.join(line.contexts) or 'none'}\n"
        "- The events one step across each edge from the neighbouring contexts."
    )
    sections = (
        _section("Question", f"Which bounded context holds {line.name}? {why}. {STORM_ASKS}"),
        _section("Scope", scope),
        _section("Waiting", WAITING),
        _section("The thread", f"````markdown\n{thread.text.rstrip()}\n````"),
    )
    return Ticket(f"{STORM_TITLE}{line.name}", "\n\n".join(sections) + "\n")


def with_late_features(body: str, planned: Planned, approved: Cut) -> str:
    """Return the Effort ticket's body with the features cut late added to its Features section.

    Each capability's block is written as the cut writes one, marked as added
    after the cut, before the lines the cut dropped, or last in the section.

    Raises:
        LateFeatureError: the body has no Features section.
    """
    lines = body.replace("\r\n", "\n").rstrip("\n").split("\n")
    if FEATURES not in lines:
        msg = f"the Effort ticket has no {FEATURES} section to add the feature to"
        raise LateFeatureError(msg)
    start = lines.index(FEATURES) + 1
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines))
    at = next((i for i in range(start, end) if lines[i] == DROPPED), end)
    head = lines[:at]
    while head and not head[-1].strip():
        head.pop()
    tail = lines[at:]
    while tail and not tail[0].strip():
        tail.pop(0)
    blocks = dict.fromkeys(line for feature in approved.features for line in feature.lines)
    added = "\n\n".join(
        f"{_capability(line, planned.shaping(line), approved)}\n{ADDED_LATE}" for line in blocks
    )
    return "\n".join([*head, "", added, *(["", *tail] if tail else [])]) + "\n"


def _section(heading: str, text: str) -> str:
    return f"## {heading}\n\n{text}"


def _features(closed: ClosedMap, approved: Cut) -> str:
    """Return the feature list grouped by capability, then each line the cut dropped."""
    lines = dict.fromkeys(line for feature in approved.features for line in feature.lines)
    groups = [_capability(line, closed.shaping(line), approved) for line in lines]
    if approved.dropped:
        dropped = "\n".join(f"- **{each.line.name}**: {each.reason}" for each in approved.dropped)
        groups.append(f"{DROPPED}\n\n{dropped}")
    return "\n\n".join(groups)


def _capability(line: CapabilityLine, shaping: tuple[DecisionLine, ...], approved: Cut) -> str:
    """Return one capability's heading, its example and impact, what shaped it, its features."""
    said = [f"### {line.name}", "", line.example or NOT_STATED, ""]
    said.append(f"- Impact: {line.impact or 'none named'}")
    if shaping:
        said.append("- Shaped by:")
        said.extend(f"  - {decision.text}" for decision in shaping)
    else:
        said.append("- Shaped by: no decision of the map")
    for feature in approved.features:
        if line in feature.lines:
            said.append(f"- Feature: **{feature.name}**, in {feature.context}{_traits(feature)}")
    return "\n".join(said)


def _traits(feature: CutFeature) -> str:
    traits = []
    if feature.phase:
        traits.append(feature.phase)
    if feature.suppliers:
        traits.append(f"supplied by {', '.join(f'**{name}**' for name in feature.suppliers)}")
    return "".join(f"; {trait}" for trait in traits)


def _why(goal: str, lines: tuple[CapabilityLine, ...]) -> str:
    impacts = dict.fromkeys(line.impact for line in lines if line.impact)
    said = [goal or NOT_STATED, ""]
    said.extend(f"- Impact: {impact}" for impact in impacts)
    said.extend(f"- **{line.name}**: {line.example or NOT_STATED}" for line in lines)
    return "\n".join(said)


def _where(context_map: ContextMap, feature: CutFeature) -> str:
    said = [f"{CONTEXT}{feature.context}"]
    if feature.phase:
        said.append(f"{PHASE}{feature.phase}")
    if feature.suppliers:
        names = ", ".join(f"**{name}**" for name in feature.suppliers)
        said.append(f"{SUPPLIED_BY}{names}{SUPPLIED_BY_END}")
    relationships = context_map.relating(feature.context)
    if relationships:
        said.append("- Relationships on the context map:")
        said.extend(f"  - {relationship}" for relationship in relationships)
    said.append(f"{JOURNEYS}{NO_JOURNEYS}")
    return "\n".join(said)


def feature_context(body: str) -> str | None:
    """Return the context a Feature ticket's Where names on its Context line, or None for none."""
    return _line_value(body, CONTEXT)


def feature_phase(body: str) -> str:
    """Return the phase a Feature ticket's Where names, as written; empty where it names none.

    A phase is named by the pivotal events that bracket it, in code, so its
    marks are kept.
    """
    line = next((line for line in body.splitlines() if line.startswith(PHASE)), "")
    return line.removeprefix(PHASE).strip()


def named_suppliers(body: str) -> tuple[str, ...]:
    """Return the features a Feature ticket's Where names as its suppliers, in its order.

    Each is bold on the Supplied by line, as the Feature cut writes it, so a
    name may hold a comma; no line names none.
    """
    line = next((line for line in body.splitlines() if line.startswith(SUPPLIED_BY)), "")
    return tuple(dict.fromkeys(BOLD.findall(line)))


def walking_skeleton(body: str) -> str | None:
    """Return the journey an Effort ticket names its Walking skeleton, or None before it is chosen.

    The name may be bare, bold or code, as `named_journeys` reads one.
    """
    return _line_value(body, WALKING_SKELETON_LINE)


def _line_value(body: str, prefix: str) -> str | None:
    """Return what follows `prefix` on the body's first line opening with it, unmarked; or None."""
    line = next((line for line in body.splitlines() if line.startswith(prefix)), None)
    value = line.removeprefix(prefix).strip().strip("*`").strip() if line else ""
    return value or None


def named_journeys(where: str) -> tuple[str, ...]:
    """Return the journeys a Feature ticket's Where names on its Journeys line, in its order.

    The line lists them by name, parted by commas, each name bare, bold or
    code; the Feature cut's placeholder, or no line at all, names none.
    """
    line = next((line for line in where.splitlines() if line.startswith(JOURNEYS)), None)
    listed = line.removeprefix(JOURNEYS).strip() if line else ""
    if not listed or listed == NO_JOURNEYS:
        return ()
    names = (name.strip().strip("*`").strip() for name in listed.split(","))
    return tuple(dict.fromkeys(name for name in names if name))


def _bound_by(shaping: tuple[DecisionLine, ...], givens: str) -> str:
    said = [f"- {decision.text}" for decision in shaping]
    if not said:
        said.append("- No decision of the map shaped it.")
    if givens:
        said.extend(["", "The effort's givens:", "", givens])
    return "\n".join(said)


def _assumed(shaping: tuple[DecisionLine, ...]) -> str:
    assumed = [f"- {d.text}" for d in shaping if d.grounding is Grounding.SAY_SO]
    return "\n".join(assumed) or "None: no decision behind it rests on say-so alone."


def _still_to_check(shaping: tuple[DecisionLine, ...]) -> str:
    checks = dict.fromkeys(d.still_to_check for d in shaping if d.still_to_check)
    return "\n".join(f"- {check}" for check in checks) or "None."
