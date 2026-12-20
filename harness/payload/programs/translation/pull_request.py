"""The Translation PR's shape (ADR-0027, ADR-0033, ADR-0061): one PR per storm, for the human.

The pull request commits the ledger, the Code model, the Wire mapping and the
regenerated shell; its body is what the human approves them by. It names each
Hole filled since main, new or re-opened, with its choice and the Verifier's
verdict, and how many filled Holes were carried forward unchanged; each ledger
entry dropped; each drift finding of the Code model on main (HAR-TR-DRIFT);
each open orphan, with its last live commit, the Slices to re-ticket and the
lines the generate program prints for it, so the re-fill tickets can be
opened from them; each Fill file kept red on an unchanged Slice, the
unchanged-Slice row; and the scaffolds and deletions of the regenerated shell.
"""

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.generator.open_orphan import OpenOrphan, open_orphan_line
from payload.programs.pull_request_kind import translation_branch
from payload.programs.translation.ledger import Verdict
from payload.programs.translation.rerun import WINS

if TYPE_CHECKING:
    from collections.abc import Mapping

    from payload.programs.generate import Generation
    from payload.programs.generator.orphans import BrokenFill
    from payload.programs.translation.ledger import Ledger, LedgerEntry


@dataclass(frozen=True)
class LedgerChanges:
    """What a Translation did to the ledger on main: the Holes it filled, kept and dropped.

    `filled` holds each entry new or changed since main, `carried` counts those
    unchanged, and `dropped` holds each entry main had that the ledger no longer does.
    """

    filled: tuple[LedgerEntry, ...]
    carried: int
    dropped: tuple[LedgerEntry, ...]


@dataclass(frozen=True)
class TranslationPr:
    """One Translation PR's content: its context, the ledger changes, drift and the generation.

    `drift` is None for the context's first Translation, when main holds no
    Code model; `live_at` names the last commit each orphan was live at;
    `wire` names each Wire mapping file the Translation changed.
    """

    context: str
    ledger: LedgerChanges
    drift: tuple[str, ...] | None
    generation: Generation
    live_at: Mapping[str, str]
    wire: tuple[str, ...] = ()


def ledger_changes(before: Ledger | None, after: Ledger) -> LedgerChanges:
    """Return how the ledger `after` differs from the ledger on main, `before`; None for none."""
    old = before.by_key() if before is not None else {}
    filled = tuple(entry for entry in after.entries if old.get(entry.hole.key) != entry)
    kept = {entry.hole.key for entry in after.entries}
    dropped = tuple(entry for key, entry in old.items() if key not in kept)
    return LedgerChanges(filled, len(after.entries) - len(filled), dropped)


def title(context: str) -> str:
    """Return the Translation PR's title."""
    return f"Translation of {context}"


def body(pr: TranslationPr) -> str:
    """Return the Translation PR's body, the same bytes for the same Translation."""
    sections = [
        (
            f"The Translation of the bounded context {pr.context} from its Context model on main"
            " (ADR-0027): the ledger, the Code model, the Wire mapping and the regenerated shell."
        ),
        *_filled(pr.ledger),
        *_drift(pr.drift),
        *_wire(pr.wire),
        *_orphans(pr),
        *_kept_red(pr.generation.report.kept_red),
        *_shell(pr.generation),
    ]
    return "\n\n".join(sections) + "\n"


def _filled(changes: LedgerChanges) -> list[str]:
    lines = [_entry(entry) for entry in changes.filled] or ["None: every Hole stands as on main."]
    carried = f"{changes.carried} filled Hole{'s' * (changes.carried != 1)}"
    found = ["## Holes filled", "\n".join(lines), f"{carried} carried forward unchanged."]
    if changes.dropped:
        dropped = (f"- {entry.hole.named}" for entry in changes.dropped)
        found += ["## Ledger entries dropped", "\n".join(dropped)]
    return found


def _entry(entry: LedgerEntry) -> str:
    choice = json.dumps(entry.choice, ensure_ascii=False, separators=(", ", ": "))
    shown = choice.strip('"') if isinstance(entry.choice, str) else choice
    return f"- {entry.hole.named}: `{shown}`, by {entry.by}; {_verdict(entry)}"


def _verdict(entry: LedgerEntry) -> str:
    verification = entry.verification
    if verification is None:
        return "no model verified it: the human checks it at approval"
    if verification.verdict is Verdict.CONFIRMED:
        return f"confirmed by {verification.by}"
    return f"**flagged** by {verification.by}: {verification.reason}"


def _drift(drift: tuple[str, ...] | None) -> list[str]:
    if drift is None:
        text = "None: the context's first Translation, so main holds no Code model to drift from."
    elif not drift:
        text = "None: the Code model on main is what the Context model and the ledger derive."
    else:
        text = "\n".join(f"- {line}; {WINS}" for line in drift)
    return ["## Drift (HAR-TR-DRIFT)", text]


def _wire(wire: tuple[str, ...]) -> list[str]:
    changed = "\n".join(f"- `{path}`" for path in wire)
    return ["## Wire mapping", changed or "Unchanged from main."]


def _orphans(pr: TranslationPr) -> list[str]:
    report = pr.generation.report
    if not report.open:
        return ["## Orphans", "None: approving the models merges the Translation."]
    branch = translation_branch(pr.context)
    listed = "\n".join(_orphan(orphan, pr.live_at.get(orphan.fill)) for orphan in report.open)
    lines = "\n".join(
        open_orphan_line(OpenOrphan(orphan, pr.live_at.get(orphan.fill))) for orphan in report.open
    )
    return [
        "## Orphans",
        (
            "Every orphan holds the Translation off main until it is re-filled in its own pull"
            f" request against `{branch}` (ADR-0061). Approving the models opens a re-fill"
            " ticket per Slice to re-ticket; the Translation merges once each is green."
        ),
        listed,
        f"Slices to re-ticket: {', '.join(report.retickets)}.",
        f"```text\n{lines}\n```",
    ]


def _orphan(orphan: BrokenFill, live: str | None) -> str:
    since = f"; last live at {live}" if live else ""
    return f"- {orphan.described}{since}"


def _kept_red(kept: tuple[BrokenFill, ...]) -> list[str]:
    if not kept:
        return ["## Unchanged Slices kept red", "None."]
    lines = (
        f"- {fill.described}; the model change is amended or the Slice re-stormed" for fill in kept
    )
    return ["## Unchanged Slices kept red", "\n".join(lines)]


def _shell(generation: Generation) -> list[str]:
    report = generation.report
    lines = [f"- scaffolded `{path}`" for path in generation.scaffolded]
    lines += [f"- deleted `{fill}`, a scaffold whose region is gone" for fill in report.dropped]
    lines += [f"- deleted `{gone.fill}`: its region is gone" for gone in report.gone]
    return ["## Regenerated shell", "\n".join(lines) or "Every generated file as on main."]
