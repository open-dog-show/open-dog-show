"""A Ticket review's inputs, read from the committed tree at the Diff's tip (ADR-0030).

The review reads its inputs once, here, and the assembler renders from them
alone. The Diff is git's from the base to the tip; the rule files, the
glossary, the Region manifest and the Slices are read as the tip holds them,
which the green Gate set the review runs on has held to their sources. A
home with no Region manifest at the tip is a Legacy context: its intent is
the ticket's text, which it must be given. In a stormed context the intent
is every Slice a Fill file the Diff touches serves, and every Slice file the
Diff touches, and each touched Fill file has its contract, read from the
generated file the tip's manifest lists that declares its type (ADR-0083).
The Candidate sets are the Gate runner's scripts run over the same Diff,
with the scripts of the seventeen smells with a residual over the source
files it touches (`candidates/residual.py`), split by the Suppression list
at the base, which read the work tree, so the program refuses a dirty one,
beside the Survivors the mutation job wrote, which it is given.
"""

from dataclasses import dataclass
from pathlib import PurePosixPath
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, cast

from payload.programs import git, suppression_list
from payload.programs.candidates.changed import read_changes
from payload.programs.candidates.residual import scripts_over
from payload.programs.candidates.script_set import SCRIPTS
from payload.programs.context_model import CONTEXT_FILE
from payload.programs.context_model import DIRECTORY as CONTEXT_MODEL
from payload.programs.files import parse_yaml
from payload.programs.generator.core import MANIFEST
from payload.programs.judgement_set.model import DATA, ContextKind, load_judgement_set
from payload.programs.region_manifest import parse_region_manifest
from payload.programs.review.contracts import FillContract, contract, declaring_file
from payload.programs.review.diff import parse_diff
from payload.programs.review.glossary import GLOSSARY, parse_glossary, used_terms
from payload.programs.review.inputs import Intent, ReviewInputs, SliceText, candidates_by_class
from payload.programs.review.rule_lines import RuleFile, by_class, matching, parse_rule_file
from payload.programs.runner.claim import run_scripts

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from payload.programs.candidates.script import CandidateScript
    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.region_manifest import RegionManifest
    from payload.programs.review.diff import ReviewDiff

RULE_FILES = ".claude/rules/*.md"
SLICES = f"{CONTEXT_MODEL}/slices/*.yml"


class ReviewInputError(Exception):
    """A review's inputs cannot be read: the message names what is missing or what failed."""


@dataclass(frozen=True)
class Given:
    """What the review is given beside the tree: the ticket's text, and the Survivors' hits."""

    ticket: str = ""
    survivors: tuple[Hit, ...] = ()


def read_inputs(
    diff: Diff, given: Given, scripts: Sequence[CandidateScript] = SCRIPTS
) -> ReviewInputs:
    """Return the review's inputs over `diff`, read at its tip, with what it is `given`.

    Raises:
        ReviewInputError: a Legacy context was given no ticket's text, or a script crashed.
    """
    home, tip = diff.home, diff.tip
    changed = parse_diff(git.diff_text(home, diff.base, tip))
    manifest = git.show_optional(home, tip, MANIFEST)
    kind = ContextKind.LEGACY if manifest is None else ContextKind.STORMED
    catalogue = MappingProxyType({row.id: row for row in load_judgement_set(DATA).catalogue()})
    rules = by_class(matching(_rule_files(home, tip), changed.paths), catalogue, kind)
    glossary = git.show_optional(home, tip, GLOSSARY)
    terms = parse_glossary(glossary.decode("utf-8")) if glossary is not None else ()
    feeds = scripts_over(read_changes(diff, changed))
    hits = (*_candidates(diff, (*scripts, *feeds)), *given.survivors)
    contracts: tuple[FillContract, ...] = ()
    if manifest is None:
        if not given.ticket.strip():
            msg = "a Legacy context's review needs its ticket's text, which frames its defects"
            raise ReviewInputError(msg)
        intent = Intent(kind, (), given.ticket)
    else:
        regions = parse_region_manifest(parse_yaml(manifest.decode("utf-8")))
        intent = Intent(kind, _slices(home, tip, _served(regions, changed)))
        contracts = _contracts(diff, regions, changed)
    return ReviewInputs(
        context=_context(home, tip),
        diff=changed,
        intent=intent,
        rules=MappingProxyType(rules),
        glossary=used_terms(terms, changed.added),
        candidates=candidates_by_class(hits, catalogue, kind),
        contracts=contracts,
    )


def _rule_files(home: Path, tip: str) -> list[RuleFile]:
    paths = git.tracked_at(home, tip, RULE_FILES)
    return [parse_rule_file(path, git.show(home, tip, path).decode("utf-8")) for path in paths]


def _candidates(diff: Diff, scripts: Sequence[CandidateScript]) -> list[Hit]:
    """Return every script's kept candidates over the Diff, or raise naming a crashed script."""
    suppression = suppression_list.read_at(diff.home, diff.base)
    rows = run_scripts(scripts, diff, suppression)
    crashed = [row for row in rows if row.crash is not None]
    if crashed:
        msg = f"{crashed[0].row} crashed, so its Candidate set is unknown: {crashed[0].crash}"
        raise ReviewInputError(msg)
    return [hit for row in rows for hit in row.candidates]


def _served(manifest: RegionManifest, changed: ReviewDiff) -> tuple[frozenset[str], frozenset[str]]:
    """Return the Slices the touched Fill files serve, by name, and the touched Slice files."""
    touched = set(changed.paths)
    names = frozenset(name for r in manifest.regions if r.fill in touched for name in r.serves)
    files = frozenset(path for path in touched if PurePosixPath(path).full_match(SLICES))
    return names, files


def _slices(
    home: Path, tip: str, served: tuple[frozenset[str], frozenset[str]]
) -> tuple[SliceText, ...]:
    """Return each Slice file at the tip that a touched Fill serves or the Diff touches."""
    names, files = served
    found: list[SliceText] = []
    for path in git.tracked_at(home, tip, SLICES):
        text = git.show(home, tip, path).decode("utf-8")
        document = cast("dict[str, Any]", parse_yaml(text))
        if path in files or document.get("slice") in names:
            found.append(SliceText(path, text))
    return tuple(found)


def _contracts(
    diff: Diff, manifest: RegionManifest, changed: ReviewDiff
) -> tuple[FillContract, ...]:
    """Return the contract of each Fill file the Diff touches, by path, from its generated file."""
    touched = set(changed.paths)
    fills = sorted({region.fill for region in manifest.regions if region.fill in touched})
    found = (_contract(diff, fill, frozenset(manifest.generated)) for fill in fills)
    return tuple(each for each in found if each is not None)


def _contract(diff: Diff, fill: str, generated: frozenset[str]) -> FillContract | None:
    """Return a Fill file's contract at the tip, None where its type is in no generated file."""
    text = git.show_optional(diff.home, diff.tip, fill)
    declared = None if text is None else declaring_file(fill, text.decode("utf-8"))
    if declared is None or declared.path not in generated:
        return None
    declaring = git.show(diff.home, diff.tip, declared.path).decode("utf-8")
    return contract(fill, declared, declaring)


def _context(home: Path, tip: str) -> str:
    """Return the context's name as its Context model gives it, else its home's folder name."""
    found = git.show_optional(home, tip, f"{CONTEXT_MODEL}/{CONTEXT_FILE}")
    if found is None:
        return home.resolve().name
    document = parse_yaml(found.decode("utf-8"))
    name = document.get("context") if isinstance(document, dict) else None
    return name if isinstance(name, str) else home.resolve().name
