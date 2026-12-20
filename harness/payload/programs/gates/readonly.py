"""The read-only Gate, HAR-GATE-READONLY (ADR-0033, ADR-0074): each PR kind's diff to its surface.

It reads the Diff's pull request kind, named by its branch, and holds each kind
to what it may change, so a branch named for another kind may change only what
that kind may.

A Slice PR's implement diff that adds, edits or deletes a generated file, the
Region manifest, a model file, the Wire mapping or the Suppression list is a
hit; a diff of Fill files alone passes. The Wire mapping is written in the
Translation PR alone, since the wire declaration and the inbound adapter are
generated from it (ADR-0033). The generated files are the ones the diff's base
manifest lists, so a diff cannot edit the manifest to free a file. The Slice's
trust ledger entry is not guarded here: the Gate runner writes it on every
Claim, so an implement diff carries it, and the ledger Gate holds it (ADR-0035).
In a stormed context's `domain/` and `application/` the allow list admits
Fill files and the Legacy files of a partly stormed context: a file the base
already tracks there that is neither generated nor a Fill file is Legacy, and
an implement diff may edit it, a small fix under review, or delete it, the
change that replaces it (ADR-0039). A file the diff adds there that is no
Fill file is a hit, which closes the route of a helper beside a Fill. The
Translation ledger joins as it is built.

A Translation PR's own commits, the first-parent ones that are not merges,
change no Fill file: no filled code is written in a model PR. They may add a
new region's scaffold and delete a gone region's Fill file, as the generator
does, and they leave the Suppression list to the human. A Fill file they add
is judged as the last own commit to touch it left it, so a re-fill merged
since, which fills a new region's scaffold on the branch (ADR-0082), is not
the Translation's change to it. A re-fill reaches the
Translation branch as the merge of its own reviewed PR, and main as a merge
too, so neither is the Translation's own. Each merged side but main's history
is held to the Slice PR's deny list, from where it forked off the branch, so a
merge may bring in Fill files and nothing the deny list keeps; whether a Fill
edit merged in had a reviewed PR of its own is the approver's (ADR-0074).
A regeneration PR holds only what the generator writes: the generated files
the tip's manifest lists, the manifest, the LF rule and the trust ledger.
"""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import yaml

from payload.programs import git
from payload.programs.gates.gate import PRE_PUSH_AND_GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.generator.attributes import ATTRIBUTES
from payload.programs.generator.core import MANIFEST, scaffold_hash
from payload.programs.ledger.entry import LEDGER
from payload.programs.pull_request_kind import PullRequestKind
from payload.programs.region_manifest import parse_region_manifest
from payload.programs.suppression_list import SUPPRESSION_LIST
from payload.programs.typescript.places import place_of
from payload.programs.wire_mapping import DIRECTORY as WIRE_DIRECTORY

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Mapping

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.region_manifest import RegionManifest

ROW = "HAR-GATE-READONLY"
MODEL_FOLDERS = ("context-model/", "code-model/")
GENERATED_CHANGED = Rule(ROW, "generated-changed", ROW)
MODEL_CHANGED = Rule(ROW, "model-changed", ROW)
WIRE_MAPPING_CHANGED = Rule(ROW, "wire-mapping-changed", ROW)
SUPPRESSION_CHANGED = Rule(ROW, "suppression-list-changed", ROW)
FILL_CHANGED = Rule(ROW, "fill-changed", ROW)
NOT_GENERATED = Rule(ROW, "not-generated", ROW)
NOT_FILL_ADDED = Rule(ROW, "not-fill-added", ROW)
RULES = (
    GENERATED_CHANGED,
    MODEL_CHANGED,
    WIRE_MAPPING_CHANGED,
    SUPPRESSION_CHANGED,
    FILL_CHANGED,
    NOT_GENERATED,
    NOT_FILL_ADDED,
)
FILL_REASON = (
    "the Translation's own commits change a Fill file;"
    " a Fill file changes in its re-fill or Slice PR"
)
NOT_FILL_REASON = (
    "a file added in domain/ or application/ is a Fill file; write the logic in the Slice's Fills"
)
NOT_GENERATED_REASON = (
    "a regeneration PR holds only what the generator writes; this file is not generated"
)


@dataclass(frozen=True)
class FillState:
    """The Fill files at a diff's two ends: the base's, and the tip's with their scaffold hashes.

    `contents` holds the bytes of each changed Fill file, None for one deleted:
    of one the Translation added, as its last own commit to touch it left them;
    of any other, at the tip.
    """

    base: frozenset[str]
    tip: Mapping[str, str]
    contents: Mapping[str, bytes | None]


def read_only(path: str) -> bool:
    """Whether an implement diff may never touch `path`, the generated files aside.

    The Region manifest, a model file, the Wire mapping and the Suppression
    list: what the Gate denies by path alone, without the base's manifest.
    """
    return (
        path in {MANIFEST, SUPPRESSION_LIST}
        or path.startswith(MODEL_FOLDERS)
        or path.startswith(f"{WIRE_DIRECTORY}/")
    )


def deny(changed: Iterable[str], generated: Collection[str]) -> list[Hit]:
    """Return a hit per changed generated or model file, Wire mapping or Suppression list."""
    hits = []
    for path in sorted(changed):
        if path in generated or path == MANIFEST:
            hits.append(
                GENERATED_CHANGED.hit(path, "generated file changed; regenerate from the models")
            )
        elif path.startswith(MODEL_FOLDERS):
            hits.append(
                MODEL_CHANGED.hit(path, "model file changed; models change in a Translation")
            )
        elif path.startswith(f"{WIRE_DIRECTORY}/"):
            hits.append(
                WIRE_MAPPING_CHANGED.hit(path, "Wire mapping changed; it changes in a Translation")
            )
        elif path == SUPPRESSION_LIST:
            hits.append(
                SUPPRESSION_CHANGED.hit(path, "Suppression list changed; only the human edits it")
            )
    return hits


def translation_fill_hits(own: Iterable[str], fills: FillState) -> list[Hit]:
    """Return a hit per Fill file the Translation's own commits changed other than as generated.

    A new region's scaffold, added as the generator writes it, and a gone
    region's Fill file, deleted, pass; any other change to a Fill file is a hit.
    """
    return [
        FILL_CHANGED.hit(path, FILL_REASON)
        for path in sorted(own)
        if (path in fills.base or path in fills.tip) and not _as_generated(path, fills)
    ]


def translation_hits(own: Iterable[str], fills: FillState) -> list[Hit]:
    """Return the hits on a Translation's own commits: Fill files, and the Suppression list."""
    listed = [
        SUPPRESSION_CHANGED.hit(path, "Suppression list changed; only the human edits it")
        for path in own
        if path == SUPPRESSION_LIST
    ]
    return [*translation_fill_hits(own, fills), *listed]


def _as_generated(path: str, fills: FillState) -> bool:
    """Whether a Fill file's change is the generator's: a new scaffold, or a gone one deleted."""
    content = fills.contents.get(path)
    if path not in fills.tip:
        return content is None
    new = path not in fills.base
    return new and content is not None and scaffold_hash(content) == fills.tip[path]


def regeneration_hits(changed: Iterable[str], generated: Collection[str]) -> list[Hit]:
    """Return a hit per changed file the generator does not write, on a regeneration PR."""
    return [
        NOT_GENERATED.hit(path, NOT_GENERATED_REASON)
        for path in sorted(changed)
        if path not in generated
        and path not in {MANIFEST, ATTRIBUTES}
        and not path.startswith(f"{LEDGER}/")
    ]


def _manifest_at(diff: Diff, revision: str) -> RegionManifest | None:
    """Return the Region manifest at `revision`, or None where the context has none yet."""
    found = git.show_optional(diff.home, revision, MANIFEST)
    return None if found is None else parse_region_manifest(yaml.safe_load(found))


def _fill_state(diff: Diff, own: Iterable[str]) -> FillState:
    """Return the Fill files at the Diff's base and tip, and the bytes each is judged by."""
    base, tip = _manifest_at(diff, diff.base), _manifest_at(diff, diff.tip)
    fills = {region.fill: region.scaffold_hash for region in (tip.regions if tip else ())}
    before = frozenset(region.fill for region in (base.regions if base else ()))
    changed = [path for path in own if path in fills or path in before]
    added = {path for path in changed if path in fills and path not in before}
    contents = {
        path: git.show_optional(
            diff.home, _last_own(diff, path) if path in added else diff.tip, path
        )
        for path in changed
    }
    return FillState(before, fills, contents)


def _last_own(diff: Diff, path: str) -> str:
    """Return the Diff's last own commit to touch `path`, a path its own commits changed.

    Raises:
        ValueError: no own commit of the Diff touched `path`.
    """
    commit = git.last_own_commit(diff.home, f"{diff.base}..{diff.tip}", path)
    if commit is None:
        msg = f"no own commit from {diff.base} to {diff.tip} touched {path}"
        raise ValueError(msg)
    return commit


def added_beside_fills(added: Iterable[str], fills: Collection[str]) -> list[Hit]:
    """Return a hit per file added in a `domain/` or `application/` layer that is no Fill file.

    A file the base tracked there, a Legacy file of a partly stormed context,
    is never added, so its edit or its deletion passes.
    """
    return [
        NOT_FILL_ADDED.hit(path, NOT_FILL_REASON)
        for path in sorted(added)
        if path not in fills and (place := place_of(path)) is not None and place.layer.inner
    ]


def _slice(diff: Diff) -> list[Hit]:
    """Deny the Diff's range against its base manifest's generated files; allow Fill and Legacy."""
    manifest = parse_region_manifest(yaml.safe_load(git.show(diff.home, diff.base, MANIFEST)))
    changed = git.changed_paths(diff.home, diff.base, diff.tip)
    added = git.added_paths(diff.home, diff.base, diff.tip)
    tip = _manifest_at(diff, diff.tip)
    fills = {region.fill for region in (*manifest.regions, *(tip.regions if tip else ()))}
    return [*deny(changed, frozenset(manifest.generated)), *added_beside_fills(added, fills)]


def _translation(diff: Diff) -> list[Hit]:
    """Hold the Translation's own commits to their Fill files, and each side merged in to Fills."""
    own = git.own_changed_paths(diff.home, diff.base, diff.tip)
    return [*translation_hits(own, _fill_state(diff, own)), *_merged_in(diff)]


def _merged_in(diff: Diff) -> list[Hit]:
    """Deny each side merged into the Diff's range, main's history aside, as a Slice PR is."""
    main = git.fetched(diff.home, git.MAIN)
    hits = []
    for into, side in git.merges(diff.home, diff.base, diff.tip):
        if git.is_ancestor(diff.home, side, main):
            continue
        fork = git.merge_base(diff.home, into, side)
        manifest = _manifest_at(diff, fork)
        generated = frozenset(manifest.generated if manifest else ())
        found = deny(git.changed_paths(diff.home, fork, side), generated)
        hits += [replace(hit, reason=f"merged in at {side}: {hit.reason}") for hit in found]
    return hits


def _regeneration(diff: Diff) -> list[Hit]:
    """Hold the Diff's range to the generated files the tip's manifest lists."""
    tip = _manifest_at(diff, diff.tip)
    generated = frozenset(tip.generated if tip else ())
    return regeneration_hits(git.changed_paths(diff.home, diff.base, diff.tip), generated)


def _run(diff: Diff) -> list[Hit]:
    """Hold the Diff's range at its home to what its pull request's kind may change."""
    match diff.kind:
        case PullRequestKind.SLICE:
            return _slice(diff)
        case PullRequestKind.TRANSLATION:
            return _translation(diff)
        case PullRequestKind.REGENERATION:
            return _regeneration(diff)
        case PullRequestKind.PROSE:
            # Not placed on a prose-skill PR, whose Claim is its trailers' (ADR-0045).
            return []


def gate() -> Gate:
    """Return the Gate that reads the Diff's range; it has no collaborator to inject."""
    return Gate(ROW, RULES, _run, PRE_PUSH_AND_GATE_JOB)


GATE = gate()
