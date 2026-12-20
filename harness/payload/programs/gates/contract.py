"""The Contract Gate, HAR-GATE-CONTRACT (ADR-0021, ADR-0024, ADR-0046, ADR-0064, ADR-0073).

A repository's fake simulates its adapter, so a generated Contract test runs
the same cases against both: the fake's half is generated, and every other
Contract test file is a real adapter's half, hand-written residue (ADR-0033)
that runs the same cases. The Gate judges one half where it runs: the fakes'
halves in the gate job, with the unit suite, and the real adapters' in the
integration workflow, the integration suite's place (ADR-0021), where a
target's real stores are to run (`Halves`). It runs each
Contract test file of its half once. It reads each test's case back from its
title, and the aggregate a file is for from the Contract title its cases are
grouped under (`contract_cases.py`).

A case that fails or does not run is a hit of its own tool rule, mapped to
the row it proves:
- a stale version, DDD-AGG-10;
- the outbox append, DDD-EVT-02;
- the failed save's state, the adapter's one save being atomic, DDD-REPO-01;
- the failed save's outbox row, DDD-EVT-02;
- the rest, HAR-GATE-CONTRACT itself.

EAA-UOW-01 also names the failed save as its carrier; the same assertion is
proved by DDD-REPO-01's hit, so it has no rule of its own.

A half owes every case its aggregate's halves run, a conditional save per
Decision model included, and a real adapter's half the failed save's two
cases besides: only its store can fail a save. A file whose cases sit under
no aggregate's Contract or under several, a file that did not run, and a
failing test no case names are a broken Contract test.

A real adapter not yet built has no half, which is no hit (ADR-0021); a real
adapter's half deleted over the Diff's range is a broken Contract test, and
one moved or renamed is kept.

It reads the work tree, and the range only for deleted files, which the real
adapters' run judges. Its hits name the test file.
"""

from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING

import yaml

from payload.programs import git
from payload.programs.code_model import load_code_model
from payload.programs.gates.gate import GATE_JOB_AND_SLICE_PRS, INTEGRATION, Gate
from payload.programs.gates.hit import Rule
from payload.programs.generator.contract_cases import (
    ContractCase,
    case_of,
    contract_title,
    every_half_titles,
    real_half_titles,
)
from payload.programs.generator.core import MANIFEST
from payload.programs.region_manifest import load_region_manifest, parse_region_manifest
from payload.programs.suite_report import Status
from payload.programs.target_config import Stack, load_target_config
from payload.programs.typescript import profile

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
    from pathlib import Path

    from payload.programs.code_model import CodeAggregate
    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.suite_report import FileResult

ROW = "HAR-GATE-CONTRACT"
ROUND_TRIP = Rule(ROW, "round-trip", ROW)
NOT_FOUND = Rule(ROW, "not-found", ROW)
STALE_VERSION = Rule(ROW, "stale-version", "DDD-AGG-10")
OUTBOX_APPEND = Rule(ROW, "outbox-append", "DDD-EVT-02")
CONDITIONAL_SAVE = Rule(ROW, "conditional-save", ROW)
FAILED_SAVE_STATE = Rule(ROW, "failed-save-state", "DDD-REPO-01")
FAILED_SAVE_OUTBOX = Rule(ROW, "failed-save-outbox", "DDD-EVT-02")
BROKEN = Rule(ROW, "contract-broken", ROW)
CASE_RULES: Mapping[ContractCase, Rule] = MappingProxyType(
    {
        ContractCase.ROUND_TRIP: ROUND_TRIP,
        ContractCase.NOT_FOUND: NOT_FOUND,
        ContractCase.STALE_VERSION: STALE_VERSION,
        ContractCase.OUTBOX_APPEND: OUTBOX_APPEND,
        ContractCase.CONDITIONAL_SAVE: CONDITIONAL_SAVE,
        ContractCase.FAILED_SAVE_STATE: FAILED_SAVE_STATE,
        ContractCase.FAILED_SAVE_OUTBOX: FAILED_SAVE_OUTBOX,
    }
)
RULES = (*CASE_RULES.values(), BROKEN)


class Halves(StrEnum):
    """Which half of every Contract test a run judges: the fakes' or the real adapters'."""

    FAKE = "the fakes' halves"
    REAL = "the real adapters' halves"


def _outcome_hits(file: FileResult) -> Iterator[Hit]:
    """Yield a hit per test of the file that did not pass, under its case's rule."""
    for outcome in file.outcomes:
        if outcome.status is Status.PASSED:
            continue
        case = case_of(outcome.title)
        if case is None:
            reason = f"{outcome.title!r} {outcome.status}, a test no Contract case names"
            yield BROKEN.hit(file.path, reason)
        else:
            yield CASE_RULES[case].hit(file.path, f"{outcome.title!r} {outcome.status}")


def _owed_hits(file: FileResult, root: CodeAggregate, *, real: bool) -> Iterator[Hit]:
    """Yield a hit per case `root`'s half owes and the file does not run."""
    owed = real_half_titles(root) if real else every_half_titles(root)
    half = "the real adapter's half" if real else "the fake's half"
    ran = {outcome.title for outcome in file.outcomes}
    for title in owed:
        case = case_of(title)
        if title not in ran and case is not None:
            yield CASE_RULES[case].hit(file.path, f"{half} runs no {title!r} case")


def _aggregate_of(file: FileResult, contracts: Mapping[str, CodeAggregate]) -> set[str]:
    """Return the Contract titles of every aggregate the file's cases are grouped under."""
    return {group for outcome in file.outcomes for group in outcome.groups if group in contracts}


def _file_hits(
    file: FileResult, contracts: Mapping[str, CodeAggregate], *, real: bool
) -> Iterator[Hit]:
    """Yield the hits on one Contract test file; `real` when it is a real adapter's half."""
    if not file.ran:
        yield BROKEN.hit(file.path, "did not run: the file failed to load")
        return
    yield from _outcome_hits(file)
    titles = _aggregate_of(file, contracts)
    if len(titles) != 1:
        under = ", ".join(sorted(titles)) or "no aggregate's Contract"
        yield BROKEN.hit(file.path, f"its cases are grouped under {under}, not one aggregate's")
        return
    yield from _owed_hits(file, contracts[titles.pop()], real=real)


def judge(
    results: Sequence[FileResult], generated: Collection[str], aggregates: Sequence[CodeAggregate]
) -> list[Hit]:
    """Return the hits on a run of every Contract test file.

    `generated` holds the fake's halves; `aggregates` are the Code model's, each
    file's cases owed by the one its Contract title names.
    """
    contracts = {contract_title(root.name): root for root in aggregates}
    return [
        hit
        for file in results
        for hit in _file_hits(file, contracts, real=file.path not in generated)
    ]


def halved(
    results: Sequence[FileResult], generated: Collection[str], halves: Halves
) -> list[FileResult]:
    """Return the results of the files of one half: the fakes' generated ones, or the rest."""
    fake = halves is Halves.FAKE
    return [file for file in results if (file.path in generated) == fake]


def deleted_halves(deleted: Sequence[str], generated_at_base: Collection[str]) -> list[Hit]:
    """Return a hit per real adapter's half among the Contract test files deleted.

    `deleted` holds the Contract test files deleted over the range, a moved or
    renamed one kept; `generated_at_base` the fake's halves the base generated.
    """
    return [
        BROKEN.hit(path, "a real adapter's half was deleted; its adapter keeps its Contract")
        for path in deleted
        if path not in generated_at_base
    ]


def run_contract_tests(home: Path, seed: int | None, halves: Halves) -> tuple[FileResult, ...]:
    """Run one half's Contract test files at `home` on its Stack profile, shuffled by `seed`."""
    match load_target_config(home).stack:
        case Stack.TYPESCRIPT:
            return profile.run_contract_tests(home, seed, real=halves is Halves.REAL)


def _deleted_contract_tests(diff: Diff) -> list[str]:
    """Return the Contract test files deleted over the Diff's range, a moved one kept."""
    deleted = git.deleted_paths(diff.home, diff.base, diff.tip)
    if not deleted:
        return []
    match load_target_config(diff.home).stack:
        case Stack.TYPESCRIPT:
            return [path for path in deleted if profile.is_contract_test(path)]


def _deletion_hits(diff: Diff) -> list[Hit]:
    """Return the hits on the real adapters' halves deleted over the Diff's range."""
    deleted = _deleted_contract_tests(diff)
    if not deleted:
        return []
    manifest = parse_region_manifest(yaml.safe_load(git.show(diff.home, diff.base, MANIFEST)))
    return deleted_halves(deleted, frozenset(manifest.generated))


def gate(
    *,
    halves: Halves = Halves.FAKE,
    run: Callable[[Path, int | None], Sequence[FileResult]] | None = None,
) -> Gate:
    """Return the Gate that runs one half's Contract tests at the Diff's home and judges each case.

    `run` runs Contract test files at a home, shuffled by the Diff's seed, and
    returns each file's results, the half's own by default; the Region
    manifest there tells the fake's halves apart, so only the half's files are
    judged, and the Code model gives the cases each aggregate's halves owe.
    The real adapters' run also judges a real half deleted over the range.
    """
    ran = run or (lambda home, seed: run_contract_tests(home, seed, halves))

    def judged(diff: Diff) -> list[Hit]:
        generated = frozenset(load_region_manifest(diff.home).generated)
        aggregates = load_code_model(diff.home).aggregates
        results = halved(ran(diff.home, diff.seed), generated, halves)
        deleted = _deletion_hits(diff) if halves is Halves.REAL else []
        return [*judge(results, generated, aggregates), *deleted]

    stages = GATE_JOB_AND_SLICE_PRS if halves is Halves.FAKE else INTEGRATION
    return Gate(ROW, RULES, judged, stages)


GATE = gate()
REAL_GATE = gate(halves=Halves.REAL)
