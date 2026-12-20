"""The seam every Gate crosses (ADR-0031): a Gate runs over one Diff and returns its hits.

A Gate is a value, not a subclass: its row, the tool rules it declares, and
its run. Each Gate module builds its own through a factory whose parameters are
the Gate's collaborators, so the Self-test injects them and runs the Gate's
real wiring without the pinned tools. A Gate returns every hit it finds and
reads no Suppression list itself: the Gate runner builds the Diff once per
Claim and splits every Gate's hits by the Suppression list once
(`runner/claim.py`). A counting Gate also returns the counts its hits were
judged from, which the Evidence report states beside them (ADR-0032).
"""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.judgement_set.model import ContextKind
from payload.programs.pull_request_kind import PullRequestKind

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from payload.programs.gates.hit import Hit, Rule


@dataclass(frozen=True)
class Diff:
    """What a Gate holds on: the tree at `tip`, and the range from `base`, at a context's home.

    A Gate that compares the tree reads the work tree at `home` and ignores the
    range; nothing here checks that work tree is `tip`'s, so whoever builds the
    Diff checks `tip` out at `home` first. `seed` is the Claim's shuffled-order
    seed, which a Gate that runs unit tests orders them by and the Evidence
    report records (ADR-0046); None runs them in their declared order.
    `kind` is the kind of the pull request the Diff is, read from its
    branch's name, which a Gate holding a kind's diff to its surface reads
    (ADR-0074), and HAR-GATE-DEVTRAILER for a prose skill's branch
    (ADR-0045). `ticket_slices` names the Slices the pull request's Slice
    tickets name, which the gate job holds to no skip whatever region holds them.
    """

    home: Path
    base: str
    tip: str
    seed: int | None = None
    kind: PullRequestKind = PullRequestKind.SLICE
    ticket_slices: frozenset[str] = frozenset()


class Stage(StrEnum):
    """Where a Gate is to run, as the judgement set's `where` names it (ADR-0032, ADR-0073).

    The pre-push hook runs every Gate marked for it, its fast subset, on a
    Slice branch (`runner/pre_push.py`). The integration workflow runs the
    Gates marked for it on a Slice pull request and on main
    (`runner/integration.py`). The gate job runs a Claim on every kind of pull
    request (ADR-0074): a Gate marked for the gate job runs on each kind a
    program or an implement session writes, one marked for the gate job on
    Slice PRs on a Slice PR alone, and one placed on a Translation PR there
    alone. A prose-skill PR, a prose skill's commits with no Evidence report,
    runs only the Gates marked for the gate job on prose-skill PRs (ADR-0045).
    A Gate placed nowhere runs on each other kind until its place is built,
    so no built Gate goes unrun (`claimed`). The
    closure job runs the review's closure after the review, never in a Claim
    (`runner/closure.py`), and the Spec review runs its cross-Slice Gates once
    every Slice of a Spec has merged, never in a Claim (`spec_review/`).
    """

    PRE_PUSH = "pre-push"
    GATE_JOB = "gate job"
    GATE_JOB_SLICE = "gate job on Slice PRs"
    GATE_JOB_PROSE = "gate job on prose-skill PRs"
    TRANSLATION_PR = "Translation PR"
    INTEGRATION_SLICE = "integration workflow on Slice PRs"
    INTEGRATION_MAIN = "integration workflow on main"
    CLOSURE_JOB = "closure job"
    SPEC_REVIEW = "Spec review"


PRE_PUSH_AND_GATE_JOB = frozenset({Stage.PRE_PUSH, Stage.GATE_JOB})
GATE_JOB = frozenset({Stage.GATE_JOB})
GATE_JOB_AND_SLICE_PRS = frozenset({Stage.GATE_JOB, Stage.INTEGRATION_SLICE})
ON_MAIN = frozenset({Stage.INTEGRATION_MAIN})
INTEGRATION = frozenset({Stage.INTEGRATION_SLICE, Stage.INTEGRATION_MAIN})
GATE_JOB_SLICE = frozenset({Stage.GATE_JOB_SLICE})
GATE_JOB_PROSE = frozenset({Stage.GATE_JOB_PROSE})
TRANSLATION_PR = frozenset({Stage.TRANSLATION_PR})
GATE_JOB_AND_TRANSLATION_PR = frozenset({Stage.GATE_JOB, Stage.TRANSLATION_PR})


@dataclass(frozen=True)
class SliceCount:
    """One Slice's Scenario tests in a run: how many executed and passed, of its Scenarios."""

    slice: str
    executed: int
    passed: int
    scenarios: int


@dataclass(frozen=True)
class Counted:
    """A counting Gate's run over a Diff: its hits, and the per-Slice counts they come from."""

    hits: tuple[Hit, ...]
    counts: tuple[SliceCount, ...]


@dataclass(frozen=True)
class Gate:
    """One Gate: the row id it is named by, the tool rules it carries, and its run over a Diff.

    `stages` marks where it is to run (`Stage`), as its row's `where` places
    it; a Gate placed only elsewhere, a Translation PR, has none. `context`
    is the context kind its row names, stormed, Legacy or both, None for a
    row that names none; a Claim at a home of the other kind leaves it out
    (`claimed`). A counting
    Gate also has `count`, the run that returns its counts beside its hits;
    the Gate runner calls `count` in its place, so the Gate's module builds
    `run` as `count`'s hits. A Gate that warns
    also has `warn`, which returns lines the Evidence report states and
    which never turn a Claim red, such as a model's coming retirement.
    """

    row: str
    rules: tuple[Rule, ...]
    run: Callable[[Diff], Sequence[Hit]]
    stages: frozenset[Stage] = frozenset()
    count: Callable[[Diff], Counted] | None = None
    warn: Callable[[Diff], Sequence[str]] | None = None
    context: ContextKind | None = ContextKind.STORMED

    def __post_init__(self) -> None:
        """Refuse a rule the Gate does not carry, so every hit it raises names it as carrier."""
        stray = [f"{rule.gate} {rule.name}" for rule in self.rules if rule.gate != self.row]
        if stray:
            msg = f"{self.row} declares rules another Gate carries: {', '.join(stray)}"
            raise ValueError(msg)


CLAIMING: Mapping[PullRequestKind, frozenset[Stage]] = MappingProxyType(
    {
        PullRequestKind.SLICE: frozenset({Stage.GATE_JOB, Stage.GATE_JOB_SLICE}),
        PullRequestKind.TRANSLATION: frozenset({Stage.GATE_JOB, Stage.TRANSLATION_PR}),
        PullRequestKind.REGENERATION: frozenset({Stage.GATE_JOB}),
        PullRequestKind.PROSE: GATE_JOB_PROSE,
    }
)
# The kinds a Gate placed nowhere yet runs on: every kind but a prose skill's,
# whose commits hold no code for such a Gate to read.
UNPLACED_RUN_ON = frozenset(set(PullRequestKind) - {PullRequestKind.PROSE})


def claimed(
    gates: Sequence[Gate], kind: PullRequestKind, home: ContextKind = ContextKind.STORMED
) -> tuple[Gate, ...]:
    """Return the Gates a Claim on a pull request of `kind` at a `home` of a context kind runs.

    Those its kind places it at, and on every kind but a prose-skill PR those
    placed nowhere yet. A Gate the
    integration workflow alone runs needs what only that workflow provides, an
    instance of the target or its real adapters (ADR-0073), and is left out.
    At a Legacy home only a Gate whose row names Legacy or both context kinds
    runs, since every other reads what a stormed context alone has, its models
    or its Region manifest (ADR-0029); at a stormed home every Gate but a
    Legacy-only one does.
    """
    return tuple(
        gate
        for gate in gates
        if (gate.stages & CLAIMING[kind] or (not gate.stages and kind in UNPLACED_RUN_ON))
        and runs_at(gate, home)
    )


def runs_at(gate: Gate, home: ContextKind) -> bool:
    """Whether a Gate runs at a home of a context kind: a Legacy one runs Legacy and both Gates."""
    if home is ContextKind.LEGACY:
        return gate.context in {ContextKind.LEGACY, ContextKind.BOTH}
    return gate.context is not ContextKind.LEGACY
