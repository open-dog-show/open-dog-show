"""One Claim's work (ADR-0032, ADR-0035): every Gate over the Diff, and the ledger regenerated.

Every Gate runs, whatever another found, so one Claim names every failure, and
the Suppression list splits each Gate's hits once, here, so no Gate reads it.
A Gate that raises is its row's red result, with what it raised as its tail,
and the rest still run. A counting Gate's row carries its counts, and a
warning Gate's its warnings, which never turn the row red. Every
Candidate-set script runs over the same Diff, its hits split the same way,
as candidates awaiting a disposition; one that raises is its row's crash.
After the Gates the ledger program rewrites `trust-ledger/` from the
committed tree: the ledger Gate has already held the committed entries, so a
rewrite is reported for the next commit and never masks a stale entry from
this Claim. A Legacy context has no ledger.

At a Legacy home the Gates are scoped to the Diff (ADR-0031): a hit on a
file the tip tracks and the Diff left unchanged is dropped before the
Suppression list splits the rest, so a Legacy ticket answers for the files
it touches, and its baseline for what they held at cut-over. A hit on a
file the tip does not track, a deleted test or the agent's fields, stays.
"""

from dataclasses import replace
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.evidence.report import NO_TOKENS, CandidateRow, GateRow, ProgramRow
from payload.programs.files import read_bytes, same_text, write_bytes
from payload.programs.generator.core import MANIFEST
from payload.programs.judgement_set.model import ContextKind
from payload.programs.ledger.program import derive_entries
from payload.programs.region_manifest import context_kind
from payload.programs.suppression_list import split

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from payload.programs.candidates.script import CandidateScript
    from payload.programs.gates.gate import Counted, Diff, Gate
    from payload.programs.gates.hit import Hit
    from payload.programs.ledger.program import DerivedEntry
    from payload.programs.suppression_list import SuppressionList

LEDGER = "ledger"
EVERY_FILE = "**"
LEDGER_COMMAND = "python -m payload.programs.ledger.program"


def crash_text(error: Exception) -> str:
    """Return what a Gate or program raised as its failure output: its type and message."""
    return f"{type(error).__name__}: {error}"


def run_gate(gate: Gate, diff: Diff, suppression: SuppressionList) -> GateRow:
    """Run one Gate over the Diff and return its row, its hits split by the Suppression list."""
    try:
        counted = gate.count(diff) if gate.count is not None else None
        hits = gate.run(diff) if counted is None else counted.hits
        warnings = tuple(gate.warn(diff)) if gate.warn is not None else ()
    except Exception as error:  # noqa: BLE001 - a Gate's crash is its row's red result, reported
        return GateRow(gate.row, crash=crash_text(error))
    kept, suppressed = split(hits, suppression)
    counts = () if counted is None else counted.counts
    return GateRow(gate.row, tuple(kept), tuple(suppressed), counts=counts, warnings=warnings)


def run_gates(
    gates: Sequence[Gate], diff: Diff, suppression: SuppressionList
) -> tuple[GateRow, ...]:
    """Run every Gate over the Diff, in the set's order, and return a row per Gate."""
    return tuple(run_gate(gate, diff, suppression) for gate in gates)


def scoped_to(diff: Diff, gates: Sequence[Gate]) -> tuple[Gate, ...]:
    """Return the Gates as they run over the Diff: at a Legacy home, each scoped to the Diff.

    A stormed home's Gates are returned as they are.
    """
    if context_kind(diff.home) is not ContextKind.LEGACY:
        return tuple(gates)
    tracked = frozenset(git.tracked(diff.home, EVERY_FILE))
    unchanged = tracked - frozenset(git.changed_paths(diff.home, diff.base, diff.tip))
    return tuple(scoped(gate, unchanged) for gate in gates)


def scoped(gate: Gate, unchanged: frozenset[str]) -> Gate:
    """Return the Gate with every hit on a file in `unchanged` dropped, its counts' hits too."""

    def kept(hits: Sequence[Hit]) -> list[Hit]:
        return [hit for hit in hits if hit.path not in unchanged]

    def run(diff: Diff) -> list[Hit]:
        return kept(gate.run(diff))

    counting = gate.count
    if counting is None:
        return replace(gate, run=run)

    def count(diff: Diff) -> Counted:
        counted = counting(diff)
        return replace(counted, hits=tuple(kept(counted.hits)))

    return replace(gate, run=run, count=count)


def run_script(script: CandidateScript, diff: Diff, suppression: SuppressionList) -> CandidateRow:
    """Run one Candidate-set script over the Diff; return its row, split by the Suppression list."""
    try:
        hits = script.run(diff)
    except Exception as error:  # noqa: BLE001 - a script's crash is its row's, reported
        return CandidateRow(script.row, crash=crash_text(error))
    kept, suppressed = split(hits, suppression)
    return CandidateRow(script.row, tuple(kept), tuple(suppressed))


def run_scripts(
    scripts: Sequence[CandidateScript], diff: Diff, suppression: SuppressionList
) -> tuple[CandidateRow, ...]:
    """Run every Candidate-set script over the Diff, in the set's order; return a row per script."""
    return tuple(run_script(script, diff, suppression) for script in scripts)


def regenerate_ledger(
    home: Path, derive: Callable[[Path], Sequence[DerivedEntry]] = derive_entries
) -> tuple[ProgramRow, ...]:
    """Rewrite every Slice's trust ledger entry at a stormed home; return the ledger's row.

    The row names each entry whose text changed. A home without a Region
    manifest is a Legacy context, which has no ledger and no row.
    """
    if not (home / MANIFEST).is_file():
        return ()
    command = f"{LEDGER_COMMAND} {home.as_posix()}"
    try:
        derived = derive(home)
    except Exception as error:  # noqa: BLE001 - the program's crash is its row's, reported
        return (ProgramRow(LEDGER, command, NO_TOKENS, (), crash=crash_text(error)),)
    rewritten = tuple(entry.path for entry in derived if _changed(home, entry))
    for entry in derived:
        if entry.path in rewritten:
            write_bytes(home / entry.path, entry.content)
    return (ProgramRow(LEDGER, command, NO_TOKENS, rewritten),)


def _changed(home: Path, entry: DerivedEntry) -> bool:
    found = read_bytes(home / entry.path)
    return found is None or not same_text(found, entry.content)
