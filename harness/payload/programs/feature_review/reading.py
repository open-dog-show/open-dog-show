"""What the Review sheet is read from (ADR-0044): the tracker through the GitHub port, and main.

A Spec's sheet reads the Slices its signed Spec lists on the Feature ticket,
their Rules from the Context model on main, the journeys its Feature ticket
names from the journey files on main, and from the tracker its Findings
issue's items and, where the Feature ticket has an Effort ticket, the
effort's Feature tickets, their Slice tickets and the open proposed Feature
entries. A Slice has shipped once a Slice ticket of it closed as completed
and none is open, so one re-ticketed by orphaning waits on its new ticket. A
feature has shipped once its signed Spec lists Slices and every one has
shipped; a journey is runnable once every feature it crosses, by its Feature
ticket's title, has shipped, and otherwise names the features it waits for.
Only this effort's Feature tickets are read, so a feature of another effort
is named as outside it, for the human to check, never as one waited for.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.feature_cut.program import EFFORT, FEATURE
from payload.programs.feature_cut.tickets import feature_context
from payload.programs.feature_review.budget import FeatureSlices, count, slice_budget
from payload.programs.feature_review.entries import appetite, open_entries
from payload.programs.feature_review.sheet import Effort, Sheet, SheetJourney, SheetRule
from payload.programs.spec_done.done import slice_tickets
from payload.programs.spec_projection.feature import feature, signed_spec, storm_input
from payload.programs.spec_projection.spec import spec_slices
from payload.programs.spec_review.findings_issue import items

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from payload.programs.context_model import ContextModel
    from payload.programs.github import GitHub, Issue
    from payload.programs.journeys import Journey


@dataclass(frozen=True)
class Due:
    """A Spec whose Feature review is due: its Feature ticket and its own Findings issue."""

    spec: Issue
    findings: Issue


@dataclass(frozen=True)
class Main:
    """What main holds that the sheet reads: the context's Context model and its journeys."""

    model: ContextModel
    journeys: tuple[Journey, ...]


def sheet(main: Main, due: Due, github: GitHub) -> Sheet:
    """Return the Review sheet of the due Spec, read as the tracker and main hold it now."""
    spec = due.spec
    effort = effort_of(spec.number, github)
    features = _effort_features(effort, github) if effort is not None else ()
    named = {spec.title: _feature_slices(spec, github)}
    named.update((issue.title, slices) for issue, slices in features)
    return Sheet(
        spec=spec.number,
        feature=spec.title,
        rules=_rules(main.model, spec_slices(signed_spec(spec.body) or "")),
        journeys=_journeys(feature(spec).journeys, main.journeys, named),
        findings=items(due.findings.body),
        effort=None if effort is None else _effort(effort, tuple(s for _, s in features)),
    )


def effort_of(spec: int, github: GitHub) -> Issue | None:
    """Return the open Effort ticket whose sub-issues hold the Feature ticket, or None."""
    return next(
        (
            effort
            for effort in github.open_issues(EFFORT.name)
            if any(sub.number == spec for sub in github.sub_issues(effort.number))
        ),
        None,
    )


def _effort_features(effort: Issue, github: GitHub) -> tuple[tuple[Issue, FeatureSlices], ...]:
    return tuple(
        (sub, _feature_slices(sub, github))
        for sub in github.sub_issues(effort.number)
        if FEATURE.name in github.labels(sub.number)
    )


def _feature_slices(issue: Issue, github: GitHub) -> FeatureSlices:
    """Return the Feature ticket's Slices as the count reads them, None while not yet stormed."""
    context = feature_context(storm_input(issue.body)) or ""
    spec = signed_spec(issue.body)
    if spec is None:
        return FeatureSlices(context, None, frozenset())
    tickets = slice_tickets(github.sub_issues(issue.number), context)
    done = {t.slice_ for t in tickets if t.closed and not t.not_planned}
    reopened = {t.slice_ for t in tickets if not t.closed}
    return FeatureSlices(context, spec_slices(spec), frozenset(done - reopened))


def _effort(effort: Issue, features: Sequence[FeatureSlices]) -> Effort:
    budget = slice_budget(appetite(effort.body))
    return Effort(effort.number, count(budget, features), open_entries(effort.body))


def _rules(model: ContextModel, slices: Sequence[str]) -> tuple[SheetRule, ...]:
    by_name = {slice_.name: slice_ for slice_ in model.slices}
    return tuple(
        SheetRule(name, rule.name, rule.category)
        for name in slices
        if name in by_name
        for rule in by_name[name].rules
    )


def _journeys(
    names: Sequence[str], journeys: Sequence[Journey], features: Mapping[str, FeatureSlices]
) -> tuple[SheetJourney, ...]:
    files = {journey.name: journey for journey in journeys}
    return tuple(
        SheetJourney(name, ("its journey file on main",))
        if name not in files
        else _journey(files[name], features)
        for name in names
    )


def _journey(journey: Journey, features: Mapping[str, FeatureSlices]) -> SheetJourney:
    unshipped = [name for name in journey.features if not _shipped(features, name)]
    return SheetJourney(
        journey.name,
        tuple(name for name in unshipped if name in features),
        tuple(name for name in unshipped if name not in features),
    )


def _shipped(features: Mapping[str, FeatureSlices], name: str) -> bool:
    found = features.get(name)
    return found is not None and bool(found.slices) and set(found.slices or ()) <= found.shipped
