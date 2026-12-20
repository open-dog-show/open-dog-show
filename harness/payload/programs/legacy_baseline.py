"""The Legacy baseline (ADR-0029, ADR-0031, HAR-INST-04): a Legacy context's first Gate run, kept.

Run as `python -m payload.programs.legacy_baseline <context-home>` by the
installer at cut-over, after the Install check, once per Legacy context. It
runs every Gate a Legacy Claim runs over code, those the judgement set marks
for the pre-push hook or the gate job whose row names Legacy or both context
kinds, once over the whole committed tree, from the empty tree to the
checked-out commit, and writes each hit to the context's Suppression list as
a baseline entry: keyed like a suppressed Finding by its tool rule, its file
and its hunk's fingerprint, the reason "legacy baseline", judged by the
installer and dated by the commit. From then on a Gate fails only on a hit
not in the baseline, and the baseline's size is the context's visible debt.
The Evidence-report Gates judge a pull request, not code, and the
diff-coverage Gate is scoped to a diff by its nature, so neither runs here.
The Deviations-trailer Gate judges a prose skill's commits, never code, so
it does not run here either.

Whether the result is acceptable is the installer's call: the program
prints every entry it wrote. It exits 0 once written, 1 when a Gate
crashed, writing nothing, and 2, before anything runs, on a home that is
no Legacy context, one with a Region manifest, on a work tree with a
change git does not ignore, and on a Suppression list that holds a
baseline already, since a baseline is written once.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git, suppression_list
from payload.programs.files import parse_yaml, read_bytes, write_text, yaml_text
from payload.programs.gates.gate import Diff, Stage, runs_at
from payload.programs.gates.gate_set import GATES
from payload.programs.judgement_set.model import ContextKind
from payload.programs.region_manifest import context_kind
from payload.programs.runner.claim import crash_text
from payload.programs.suppression_list import (
    BASELINE,
    EMPTY,
    SUPPRESSION_LIST,
    SuppressionList,
    entry_documents,
    fingerprint,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.gates.gate import Gate
    from payload.programs.gates.hit import Hit

WRITTEN, FAILED, REFUSED = 0, 1, 2
# The empty tree's id, which every git repository holds: a range from it is the whole tree.
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
BASELINE_STAGES = frozenset({Stage.PRE_PUSH, Stage.GATE_JOB})
REASON = "legacy baseline"
JUDGE = "installer"


class BaselineRefusedError(Exception):
    """The home takes no baseline; the message says why."""


class GateCrashedError(Exception):
    """A Gate raised over the tree; the message names it and what it raised."""


@dataclass(frozen=True)
class Held:
    """The Suppression list at a home: typed, and its entries as written, kept verbatim."""

    listed: SuppressionList = EMPTY
    entries: tuple[object, ...] = ()


@dataclass(frozen=True)
class Entry:
    """One baseline entry: a hit's tool rule, its file and its hunk's fingerprint."""

    rule: str
    file: str
    hunk: str


def baseline_gates(gates: Sequence[Gate]) -> tuple[Gate, ...]:
    """Return the Gates a baseline runs: a Legacy Claim's over code, in the set's order."""
    return tuple(
        gate
        for gate in gates
        if gate.stages & BASELINE_STAGES and runs_at(gate, ContextKind.LEGACY)
    )


def entries_of(hits: Sequence[Hit]) -> list[Entry]:
    """Return a baseline entry per hit, each once, in the hits' order."""
    keyed = (Entry(hit.tool_rule, hit.path, fingerprint(hit.hunk)) for hit in hits)
    return list(dict.fromkeys(keyed))


def listed(held: Held, entries: Sequence[Entry], date: str) -> dict[str, list[object]]:
    """Return the Suppression list document `held` makes with the baseline entries appended."""
    written: list[object] = [
        {
            "kind": BASELINE,
            "rule": entry.rule,
            "file": entry.file,
            "hunk": entry.hunk,
            "reason": REASON,
            "judge": JUDGE,
            "date": date,
        }
        for entry in entries
    ]
    return {"entries": [*held.entries, *written]}


def refusal(home: Path) -> str | None:
    """Return why the home takes no baseline; None when it does."""
    if context_kind(home) is not ContextKind.LEGACY:
        return "the home has a Region manifest; a stormed context has no baseline"
    dirty = git.dirty_paths(home)
    if dirty:
        return f"the work tree has changes; a baseline holds the committed tree: {', '.join(dirty)}"
    if _held(home).listed.baselines:
        return "the Suppression list holds a baseline already; a baseline is written once"
    return None


def _held(home: Path) -> Held:
    """Return the Suppression list at the home, schema-checked; the empty list if none.

    Raises:
        SuppressionListError: the list misfits its schema.
    """
    content = read_bytes(home / SUPPRESSION_LIST)
    if content is None:
        return Held()
    document = parse_yaml(content.decode("utf-8"))
    return Held(suppression_list.parse_suppression_list(document), entry_documents(document))


def run_baseline(home: Path, gates: Sequence[Gate]) -> list[Hit]:
    """Run each Gate over the whole committed tree at the home; return every hit, in order.

    Raises:
        GateCrashedError: a Gate raised; nothing is to be written.
    """
    diff = Diff(home, EMPTY_TREE, git.head(home))
    hits: list[Hit] = []
    for gate in gates:
        try:
            hits += gate.run(diff)
        except Exception as error:
            msg = f"{gate.row} crashed: {crash_text(error)}"
            raise GateCrashedError(msg) from error
    return hits


def write_baseline(home: Path, entries: Sequence[Entry]) -> None:
    """Append the baseline entries to the home's Suppression list, dated by the commit."""
    written = listed(_held(home), entries, git.commit_date(home, git.head(home)))
    write_text(home / SUPPRESSION_LIST, yaml_text(written))


def parse_home(argv: Sequence[str]) -> Path:
    """Return the context's home the command line names."""
    parser = argparse.ArgumentParser(prog="legacy-baseline", description="Write a Legacy baseline.")
    parser.add_argument("home", type=Path, help="the Legacy context's home")
    home: Path = parser.parse_args(argv).home
    return home


def main(argv: Sequence[str], gates: Sequence[Gate] | None = None) -> int:
    """Write the Legacy baseline at the home `argv` names; 0 written, 1 a crash, 2 refused."""
    home = parse_home(argv)
    refused = refusal(home)
    if refused is not None:
        print(f"legacy baseline: refused; {refused}")  # noqa: T201 - the program's report
        return REFUSED
    try:
        hits = run_baseline(home, baseline_gates(GATES) if gates is None else gates)
    except GateCrashedError as crashed:
        print(f"legacy baseline: nothing written; {crashed}")  # noqa: T201 - the program's report
        return FAILED
    entries = entries_of(hits)
    write_baseline(home, entries)
    for hit in hits:
        print(f"  {hit}")  # noqa: T201 - the program's report
    print(f"legacy baseline: {len(entries)} entries written to {SUPPRESSION_LIST}")  # noqa: T201 - the program's report
    return WRITTEN


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
