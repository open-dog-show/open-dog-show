"""The trust ledger on the pull request (ADR-0035, ADR-0076): each entry joined to one commit.

The committed entry holds file and symbol and nothing a run produces; the
rendering joins the commit's evidence to it, so the human merges from it
without reading the diff. It opens with the Claim's verdict, the counter's
line and open Stops, and the agent's four fields. For each Slice the diff
touches it shows the Fill files to read, with the read-only Gate's verdict
that nothing else in the diff is hand-written and the Coverage gate's unrun
arms in each; the Scenario tests' count; one row per Rule with its category,
its Scenarios, its homes, each linked at the lines of the commit the shell
found for it (ADR-0075): a rejection's or a violation's builds, an actor
check's build, a constructor's declaration, or the bare file where none was
found; or its Guarantor; and the Coverage gate's arms in its filled homes.
A row carries no test result: a commit the human can merge has every
Scenario test passed, or HAR-GATE-SCEN and HAR-GATE-TESTCOUNT hit. Then the
actors' checks and the conditional save, what is unresolved, and each
invariant of the Slices shown, with a home per command. Coverage is read
from the Coverage gate's row alone, which runs the Scenario tests together,
so it says which arms of a Fill file no Scenario test ran, not which test
ran which. The Ticket review's Findings join later, in the closure's section
(`runner/comment.py`), against what `entry.rules_by_file` names for their
file. The rendering reads no clock, so one commit renders the same bytes.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING
from urllib.parse import quote

from payload.programs.evidence.report import (
    Outcome,
    claim_lines,
    field_lines,
    last_lines,
    slice_counts,
    summary,
)
from payload.programs.gates import coverage, readonly
from payload.programs.ledger.entry import Made
from payload.programs.scenario_names import SEPARATOR

if TYPE_CHECKING:
    from collections.abc import Collection, Iterator, Mapping, Sequence

    from payload.programs.evidence.report import EvidenceReport, GateRow
    from payload.programs.gates.hit import Hit
    from payload.programs.ledger.entry import Entry, GuarantorTrace, Home, RuleTrace
    from payload.programs.region_manifest import ManifestRegion

NONE = "—"


@dataclass(frozen=True)
class Links:
    """Where the rendering links a file: the context's home at the commit, or nowhere.

    `tree` is the URL of the home's tree at the commit, ending in `/`; with
    none, a location is named in code and links nowhere.
    """

    tree: str | None = None

    @classmethod
    def on_forge(cls, page: str, tip: str, folder: str) -> Links:
        """Return the links into `folder` at `tip` of the repository whose pull request is `page`.

        `folder` is the home's path from the repository's root, empty at the root;
        a page that is no pull request's links nowhere.
        """
        repository, _pull, _number = page.rpartition("/pull/")
        return cls.in_repository(repository, tip, folder)

    @classmethod
    def in_repository(cls, repository: str, revision: str, folder: str) -> Links:
        """Return the links into `folder` at `revision` of the repository at URL `repository`.

        `folder` is the path from the repository's root, empty at the root; an
        empty `repository` links nowhere.
        """
        if not repository:
            return cls()
        return cls(f"{repository}/blob/{revision}/{f'{folder}/' if folder else ''}")

    def at(self, file: str, line: int | None = None) -> str:
        """Return the file, at `line` if one is given, as a link named by its file name."""
        name = file.rsplit("/", 1)[-1]
        label = name if line is None else f"{name}:{line}"
        if self.tree is None:
            return f"`{label}`"
        anchor = "" if line is None else f"#L{line}"
        return f"[{label}]({self.tree}{quote(file)}{anchor})"


@dataclass(frozen=True)
class Commit:
    """What the rendering joins to the entries: the commit's report, its homes' lines, its links.

    `lines` holds, for each home, the lines of its file at the commit that hold it.
    """

    report: EvidenceReport
    lines: Mapping[Home, tuple[int, ...]]
    links: Links

    def row(self, row: str) -> GateRow | None:
        """Return the report's row of the Gate `row`; None when the Claim did not run it."""
        return next((found for found in self.report.rows if found.row == row), None)

    def where(self, home: Home) -> str:
        """Return the home's file, linked at each of its lines, or at the file without them."""
        lines = self.lines.get(home, ())
        return ", ".join(self.links.at(home.at.file, line) for line in lines) or self.links.at(
            home.at.file
        )


def render_ledger(entries: Sequence[Entry], commit: Commit) -> str:
    """Return the ledger of the Slices `entries` names as Markdown, joined to the commit.

    It opens with the verdict, the counter's line and the agent's four fields
    as the Claim read them, the copy HAR-GATE-EVFIELDS checked, which a later
    edit of the pull request's body does not change.
    """
    report = commit.report
    lines = [*_head(report), *claim_lines(report), *field_lines(report.fields)]
    if not entries:
        lines += ["The diff touches no Slice's files, so no entry is rendered.", ""]
    for entry in entries:
        lines += _slice_lines(entry, commit)
    lines += _invariant_lines(entries, commit)
    return "\n".join(lines).rstrip("\n") + "\n"


def missing_ledger(report: EvidenceReport, crash: str) -> str:
    """Return the ledger's place when it could not be derived: the verdict, and what was raised."""
    lines = [
        *_head(report),
        "The trust ledger could not be derived at this commit:",
        "",
        "```text",
        *last_lines(crash.splitlines()),
        "```",
    ]
    return "\n".join(lines) + "\n"


def _head(report: EvidenceReport) -> list[str]:
    return ["# Trust ledger", "", summary(report), ""]


def _slice_lines(entry: Entry, commit: Commit) -> list[str]:
    return [
        f"## {entry.slice}",
        "",
        *_fill_lines(entry.fills, commit),
        *_scenario_lines(entry, commit),
        *_rule_table(entry.rules, commit),
        *_actor_lines(entry, commit.links),
        *_unresolved_lines(entry),
    ]


def _fill_lines(fills: Sequence[ManifestRegion], commit: Commit) -> list[str]:
    if not fills:
        return ["No Fill file: every file of the Slice is generated.", ""]
    lines = [f"Fill files to read.{_read_only(commit.row(readonly.ROW))}", ""]
    measured = commit.row(coverage.ROW)
    for region in fills:
        unrun = tuple(_unrun(measured, (region.fill,)))
        covered = _coverage_text(measured, (region.fill,))
        lines.append(f"- {commit.links.at(region.fill)}, {region.name}: {covered}")
        lines += [f"  - {hit.reason}{' (suppressed)' * silenced}" for hit, silenced in unrun]
    return [*lines, ""]


def _read_only(row: GateRow | None) -> str:
    if row is None:
        return ""
    if row.outcome is Outcome.PASSED:
        return f" {readonly.ROW} passes: the diff holds nothing else hand-written."
    return (
        f" {readonly.ROW} {row.outcome}: the diff holds hand-written code outside them, "
        "or the Gate could not tell; see the Evidence report."
    )


def _unrun(row: GateRow | None, files: Collection[str]) -> Iterator[tuple[Hit, bool]]:
    """Yield each arm the Coverage gate left unrun in `files`, and whether it is suppressed."""
    if row is None or row.outcome is Outcome.CRASHED:
        return
    yield from ((hit, False) for hit in row.hits if hit.path in files)
    yield from ((hit, True) for hit in row.suppressed if hit.path in files)


def _coverage_text(row: GateRow | None, files: Collection[str]) -> str:
    if row is None:
        return "not measured"
    if row.outcome is Outcome.CRASHED:
        return f"not measured: {coverage.ROW} crashed"
    unrun = [silenced for _hit, silenced in _unrun(row, files)]
    if not unrun:
        return "every branch run"
    suppressed = sum(unrun)
    text = f"{len(unrun)} arm{'s' * (len(unrun) != 1)} unrun"
    return f"{text}, {suppressed} suppressed" if suppressed else text


def _scenario_lines(entry: Entry, commit: Commit) -> list[str]:
    tests = sorted({s.test.file for r in entry.rules for s in r.scenarios if s.test is not None})
    if not tests:
        return []
    files = ", ".join(commit.links.at(test) for test in tests)
    counts = [c for c in slice_counts(commit.report.rows) if c.slice == entry.slice]
    if not counts:
        return [f"Scenario tests in {files}: not counted on this commit.", ""]
    count = counts[0]
    ran = f"{count.executed} executed and {count.passed} passed of {count.scenarios} Scenarios"
    return [f"Scenario tests in {files}: {ran}.", ""]


def _rule_table(rules: Sequence[RuleTrace], commit: Commit) -> list[str]:
    return [
        "| Rule | Category | Scenarios | Home or Guarantor | Coverage |",
        "|---|---|---|---|---|",
        *(_rule_row(rule, commit) for rule in rules),
        "",
    ]


def _rule_row(rule: RuleTrace, commit: Commit) -> str:
    cells = (
        rule.name,
        _category(rule),
        _scenarios(rule),
        _held(rule, commit),
        _rule_coverage(rule, commit),
    )
    return f"| {' | '.join(_cell(cell) for cell in cells)} |"


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def _category(rule: RuleTrace) -> str:
    return rule.category if rule.invariant is None else f"{rule.category}: {rule.invariant}"


def _scenarios(rule: RuleTrace) -> str:
    tested = sum(1 for scenario in rule.scenarios if scenario.test is not None)
    total = len(rule.scenarios)
    return str(total) if tested == total else f"{tested} of {total} with a test"


def _held(rule: RuleTrace, commit: Commit) -> str:
    if rule.homes:
        return "<br>".join(_home_text(home, commit) for home in rule.homes)
    if rule.guarantor is not None:
        return _guarantor_text(rule.guarantor, commit.links)
    return NONE


def _home_text(home: Home, commit: Commit) -> str:
    via = f" via {SEPARATOR.join(f'`{helper}`' for helper in home.via)}" if home.via else ""
    builds = f", builds `{home.builds}`" if home.builds is not None else ""
    made = f"{home.kind.value}, {home.made.value}"
    return f"{made}: `{home.at.symbol}`{via} in {commit.where(home)}{builds}"


def _guarantor_text(guarantor: GuarantorTrace, links: Links) -> str:
    held = [f"`{at.symbol}` in {links.at(at.file)}" for at in guarantor.declarations]
    held += [f"checked by `{check}`" for check in guarantor.checks]
    text = f"Guarantor, {guarantor.kind.value}"
    return f"{text}: {', '.join(held)}" if held else text


def _rule_coverage(rule: RuleTrace, commit: Commit) -> str:
    filled = sorted({home.at.file for home in rule.homes if home.made is Made.FILLED})
    if filled:
        return _coverage_text(commit.row(coverage.ROW), filled)
    return "generated, not measured" if rule.homes else NONE


def _actor_lines(entry: Entry, links: Links) -> list[str]:
    lines: list[str] = []
    if entry.actors:
        checks = "; ".join(
            f"{check.actor}, checked by `{check.at.symbol}` in {links.at(check.at.file)}"
            for check in entry.actors
        )
        lines.append(f"Actors: {checks}.")
    if entry.conditional_save:
        saves = "; ".join(f"`{at.symbol}` in {links.at(at.file)}" for at in entry.conditional_save)
        lines.append(f"Conditional save: {saves}.")
    return [*lines, ""] if lines else []


def _unresolved_lines(entry: Entry) -> list[str]:
    if not entry.unresolved:
        return ["Nothing is unresolved.", ""]
    return [
        "**Unresolved**, so HAR-GATE-LEDGER fails:",
        "",
        *(f"- {item.text}" for item in entry.unresolved),
        "",
    ]


def _invariant_lines(entries: Sequence[Entry], commit: Commit) -> list[str]:
    grouped: dict[str, list[str]] = {}
    for entry in entries:
        for rule in entry.rules:
            if rule.invariant is not None:
                held = ", ".join(commit.where(home) for home in rule.homes)
                where = f"at {held}" if held else "by its Guarantor"
                grouped.setdefault(rule.invariant, []).append(
                    f"{entry.slice}{SEPARATOR}{rule.name}, {where}"
                )
    if not grouped:
        return []
    return [
        "## Invariants",
        "",
        *(f"- {invariant}: {'; '.join(homes)}" for invariant, homes in grouped.items()),
        "",
    ]
