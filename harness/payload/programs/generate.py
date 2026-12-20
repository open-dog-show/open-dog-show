"""Generate a target's shell, scaffolds, Scenario tests and Region manifest from its models.

Run as `python -m payload.programs.generate <target-root> [--since <commit>]`.
The target is layer-first with one context, so the context's home is the
target's root: it holds `harness.yml`, `context-model/` and `code-model/`, and
the generator writes `src/`, `tests/`, the rule files of `.claude/rules/` and
`region-manifest.yml` there, and its LF rule into `.gitattributes`. The stack
key picks the Emitter and the Stack profile; the formatter and the test runner
are the Stack profile's, installed at the root. The rule files are rendered
from the Payload's judgement set.

After writing, the post-generation step (ADR-0033) orphans each Fill file the
regenerated shell no longer fits on a changed Slice, one whose file differs
from `--since`; with no `--since`, no Slice is changed. The caller passes the
last Translation merged to main, never one only approved: a held Translation is
not merged, so `--since` stays put while it is held, and approving its models
does not turn its orphans into Fill files kept red (ADR-0061). Every orphan is
left in place, red, and the program reports each with the commit it was last
live at and the Slices to re-ticket, in lines `parse_open_orphan` reads back,
the form the gate job will take as its allow list; a gone region's Fill file
is deleted. The program fails while any orphan is open, holding the
Translation off main until each is re-filled, and when a Fill file is kept red:
the PR stays open until whoever caused the model change, the Storm or the
Translation's approver, amends it.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.code_model import DIRECTORY as CODE_MODEL
from payload.programs.code_model import load_code_model
from payload.programs.context_model import DIRECTORY, load_context_model
from payload.programs.files import read_bytes
from payload.programs.generator.attributes import install_lf_rule
from payload.programs.generator.core import (
    MANIFEST,
    GenerationInput,
    GeneratorStack,
    generate,
    generate_twice,
    write_tree,
)
from payload.programs.generator.open_orphan import OpenOrphan, open_orphan_line
from payload.programs.generator.orphans import OrphanReport, WorkTree, post_generation
from payload.programs.judgement_set.model import DATA as JUDGEMENT_SET
from payload.programs.judgement_set.model import load_judgement_set
from payload.programs.ledger.entry import LEDGER
from payload.programs.region_manifest import load_region_manifest
from payload.programs.target_config import Stack, load_target_config
from payload.programs.typescript.emitter import TypeScriptEmitter
from payload.programs.typescript.profile import PrettierFormatter, TypeScriptProfile
from payload.programs.wire_mapping import load_wire_mapping

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from payload.programs.context_model import Slice
    from payload.programs.generator.core import Emitter, Formatter, GeneratedTree
    from payload.programs.region_manifest import RegionManifest
    from payload.programs.target_config import TargetConfig


@dataclass(frozen=True)
class Generation:
    """What one generation did at the target: the scaffolds it created, and its orphan report."""

    scaffolded: tuple[str, ...]
    report: OrphanReport


def emitter_for(config: TargetConfig, formatter: Formatter | None = None) -> Emitter:
    """Return the Emitter the target's stack key picks, finishing with its pinned formatter.

    `formatter` takes the pinned formatter's place; the target's header is added all the same.
    """
    match config.stack:
        case Stack.TYPESCRIPT:
            pinned = PrettierFormatter() if formatter is None else formatter
            return TypeScriptEmitter(config.header, pinned)


def stack_for(config: TargetConfig, root: Path) -> GeneratorStack:
    """Return the Emitter and the Stack profile the target's stack key picks, on its tools."""
    match config.stack:
        case Stack.TYPESCRIPT:
            return GeneratorStack(emitter_for(config), TypeScriptProfile(root))


def _input(root: Path) -> GenerationInput:
    return GenerationInput(
        load_code_model(root),
        load_context_model(root),
        load_wire_mapping(root),
        load_judgement_set(JUDGEMENT_SET).catalogue(),
    )


def generated_tree(root: Path) -> GeneratedTree:
    """Return what the generator emits from the target's committed models, writing nothing."""
    return generate(_input(root), stack_for(load_target_config(root), root))


def deterministic_tree(root: Path) -> GeneratedTree:
    """Return what the generator emits from the target's models, once two runs emit it alike."""
    return generate_twice(_input(root), stack_for(load_target_config(root), root))


def generate_target(root: Path, since: str | None = None) -> Generation:
    """Generate into the target at `root`, then judge each Fill file against the new shell.

    The LF rule covers every file the generator writes and the trust ledger,
    which the ledger Gate compares as the regenerate-and-compare Gate does.
    """
    stack = stack_for(load_target_config(root), root)
    models = _input(root)
    previous = load_region_manifest(root) if (root / MANIFEST).exists() else None
    tree = generate(models, stack)
    fills = read_fills(root, fill_paths(tree, previous))
    changed = changed_slices(models.context_model.slices, root, since)
    created = write_tree(root, tree)
    install_lf_rule(root, [*tree.generated, *tree.scaffolds, f"{LEDGER}/"])
    report = post_generation(tree, WorkTree(fills, changed, previous), stack.profile)
    delete_gone(root, report)
    return Generation(created, report)


def judged_at(
    root: Path, stack: GeneratorStack, changed: frozenset[str]
) -> tuple[OrphanReport, Mapping[str, str]]:
    """Return the post-generation step's report of the tree at `root`, and each test file's Slice.

    The models and the Fill files are read at `root`, the shell generated in
    memory on `stack`, and nothing is written; `changed` names the Slices
    changed since the last Translation merged to main. A re-fill's Claim judges
    its Translation branch's tree with it, read from git (ADR-0061).
    """
    models = _input(root)
    previous = load_region_manifest(root) if (root / MANIFEST).exists() else None
    tree = generate(models, stack)
    fills = read_fills(root, fill_paths(tree, previous))
    return post_generation(tree, WorkTree(fills, changed, previous), stack.profile), tree.tests


def fill_paths(tree: GeneratedTree, previous: RegionManifest | None) -> list[str]:
    """Return every Fill file path of the new regions and of the previous manifest's, sorted."""
    old = previous.regions if previous else ()
    return sorted({*tree.scaffolds, *(region.fill for region in old)})


def read_fills(root: Path, paths: Iterable[str]) -> dict[str, bytes]:
    """Return the bytes of each Fill file present at `root`, keyed by its path."""
    return {path: content for path in paths if (content := read_bytes(root / path)) is not None}


def last_translation(root: Path, revision: str) -> str | None:
    """Return the last Translation merged to main before `revision` forked from it; None if none.

    Only a Translation changes `code-model/` on main, since the read-only Gate
    keeps every other pull request off it, so it is the last commit there that
    did, from the merge base of `revision` with main, the remote's once
    fetched. It is what `--since` takes.
    """
    fork = git.merge_base(root, revision, git.fetched(root, git.MAIN))
    return git.last_commit_at(root, fork, f"{CODE_MODEL}/")


def changed_slices(slices: Iterable[Slice], root: Path, since: str | None) -> frozenset[str]:
    """Return the Slices whose file the work tree changed from `since`; none without it."""
    if since is None:
        return frozenset()
    paths = set(git.changed_since(root, since, DIRECTORY))
    return frozenset(s.name for s in slices if f"{DIRECTORY}/{s.source}" in paths)


def delete_gone(root: Path, report: OrphanReport) -> None:
    """Delete each Fill file whose region is gone; every open orphan stays in place, red."""
    for fill in [*report.dropped, *(broken.fill for broken in report.gone)]:
        (root / fill).unlink()


def last_live(root: Path, report: OrphanReport) -> dict[str, str]:
    """Return the last commit each orphaned Fill file was live at, where git has one."""
    if git.toplevel(root) is None:
        return {}
    commits = {broken.fill: git.last_commit(root, broken.fill) for broken in report.orphaned}
    return {fill: commit for fill, commit in commits.items() if commit}


def report_lines(generation: Generation, live_at: Mapping[str, str]) -> list[str]:
    """Return the program's report: each scaffold created, each orphan and each Fill kept red."""
    report = generation.report
    lines = [f"generate: scaffolded {path}" for path in generation.scaffolded]
    lines += [
        f"generate: dropped {path}, a scaffold whose region is gone" for path in report.dropped
    ]
    for broken in report.gone:
        live = f"; last live at {live_at[broken.fill]}" if broken.fill in live_at else ""
        lines.append(
            f"generate: deleted {broken.fill}: {broken.region} {broken.cause},"
            f" serving {', '.join(broken.serves)}{live}"
        )
    lines += [open_orphan_line(OpenOrphan(b, live_at.get(b.fill))) for b in report.open]
    if report.open:
        lines.append(
            f"generate: re-ticket {', '.join(report.retickets)};"
            " the Translation stays off main until each is re-filled"
        )
    lines += [
        f"generate: kept red {b.fill}: {b.region} {b.cause}, serving {', '.join(b.serves)};"
        " the model change is amended or the Slice re-stormed"
        for b in report.kept_red
    ]
    return lines


def _arguments(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="generate", description=__doc__.split("\n")[0])
    parser.add_argument("home", type=Path, help="the context's home, holding the models")
    parser.add_argument("--since", help="the commit of the last Translation merged to main")
    return parser.parse_args(argv)


def exit_status(report: OrphanReport) -> int:
    """Return 1 while an orphan is open or a Fill file is kept red, else 0."""
    return 1 if report.open or report.kept_red else 0


def main(argv: Sequence[str]) -> int:
    """Generate into the target root `argv[0]`; return 1 while it leaves a Fill file red."""
    arguments = _arguments(argv)
    generation = generate_target(arguments.home, arguments.since)
    for line in report_lines(generation, last_live(arguments.home, generation.report)):
        print(line)  # noqa: T201 - the program's report
    return exit_status(generation.report)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
