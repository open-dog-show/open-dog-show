"""The Suppression list (ADR-0023, ADR-0030, ADR-0031, ADR-0039) as typed values, and its use.

One committed file, `suppression-list.yml` at the context's home, the repo's
root in a single-context repo, names what the harness no longer raises: single
mutants and operators the Mutation signal no longer plants, and every
suppressed Finding and Legacy baseline entry, keyed by rule, file and a hunk
fingerprint that survives a line move. The Gate runner reads it once per run
and splits every Gate's hits by it, so a Gate itself reads no list; it is read
at the Diff's base, so an implement diff cannot suppress its own hit, and the
read-only Gate fails a diff that touches it besides. A repo without one has
the empty list. The Mutation signal reads the mutant and operator entries
(`candidates/mutation_signal.py`): an operator is left out of the run, and a
single mutant is not planted. The Ticket review reads it at the same base: a
review Finding a keyed entry names by its row, its file and the fingerprint
of the lines it cites is set aside unverified (`review/reviewing.py`).
"""

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from payload.programs import git
from payload.programs.files import parse_yaml
from payload.programs.schemas import Definition, findings

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from payload.programs.gates.hit import Hit

SUPPRESSION_LIST = "suppression-list.yml"
SCHEMA = Definition("suppression-list.schema.json", "list")
BASELINE = "baseline"
KEYED_KINDS = ("finding", BASELINE)


class SuppressionListError(Exception):
    """The Suppression list misfits its schema; the message names the first failing path."""


@dataclass(frozen=True)
class MutantEntry:
    """A single mutant no longer planted: its region, its operator and the text it mutated."""

    region: str
    operator: str
    mutated: str


@dataclass(frozen=True)
class OperatorEntry:
    """A mutation operator ruled unproductive repo-wide."""

    operator: str


@dataclass(frozen=True)
class KeyedEntry:
    """A suppressed Finding or Legacy baseline entry: its rule, its file and its hunk fingerprint.

    For a Gate's hit the rule is its tool rule as `<Gate id> <rule name>`.
    """

    rule: str
    file: str
    hunk: str


@dataclass(frozen=True)
class SuppressionList:
    """Every entry of the list, by what it keys: mutants, operators, and Findings and baselines.

    `baselines` holds the Legacy baseline's entries alone, each also in `keyed`.
    """

    mutants: tuple[MutantEntry, ...] = ()
    operators: tuple[OperatorEntry, ...] = ()
    keyed: tuple[KeyedEntry, ...] = ()
    baselines: tuple[KeyedEntry, ...] = ()

    def suppresses(self, hit: Hit) -> bool:
        """Whether an entry keys the hit's tool rule, its file and its hunk's fingerprint."""
        return self.holds(KeyedEntry(hit.tool_rule, hit.path, fingerprint(hit.hunk)))

    def holds(self, key: KeyedEntry) -> bool:
        """Whether an entry keys this rule, file and hunk fingerprint, a review Finding's too."""
        return key in self.keyed


EMPTY = SuppressionList()


def fingerprint(hunk: str) -> str:
    """Return the hunk's fingerprint: SHA-256 over its lines stripped, blank lines dropped.

    A line move or a re-indent keeps it; any other edit of the hunk changes it.
    """
    lines = (line.strip() for line in hunk.replace("\r\n", "\n").split("\n"))
    kept = "\n".join(line for line in lines if line)
    return "sha256:" + hashlib.sha256(kept.encode("utf-8")).hexdigest()


def parse_suppression_list(document: object) -> SuppressionList:
    """Return the typed list of a parsed `suppression-list.yml` document.

    Raises:
        SuppressionListError: the document misfits the Suppression list's schema.
    """
    misfits = findings(document, SCHEMA, SUPPRESSION_LIST)
    if misfits:
        raise SuppressionListError(misfits[0])
    entries = cast("list[dict[str, Any]]", cast("dict[str, Any]", document)["entries"])
    return SuppressionList(
        mutants=tuple(
            MutantEntry(e["region"], e["operator"], e["mutated"])
            for e in entries
            if e["kind"] == "mutant"
        ),
        operators=tuple(OperatorEntry(e["operator"]) for e in entries if e["kind"] == "operator"),
        keyed=tuple(
            KeyedEntry(e["rule"], e["file"], e["hunk"]) for e in entries if e["kind"] in KEYED_KINDS
        ),
        baselines=tuple(
            KeyedEntry(e["rule"], e["file"], e["hunk"]) for e in entries if e["kind"] == BASELINE
        ),
    )


def entry_documents(document: object) -> tuple[object, ...]:
    """Return the entries of a `suppression-list.yml` document as written, to keep verbatim.

    Raises:
        SuppressionListError: the document misfits the Suppression list's schema.
    """
    parse_suppression_list(document)
    return tuple(cast("dict[str, list[object]]", document)["entries"])


def read_at(home: Path, revision: str) -> SuppressionList:
    """Return the Suppression list at the context's home as `revision` holds it; empty if none."""
    content = git.show_optional(home, revision, SUPPRESSION_LIST)
    if content is None:
        return EMPTY
    return parse_suppression_list(parse_yaml(content.decode("utf-8")))


def split(hits: Iterable[Hit], suppression: SuppressionList) -> tuple[list[Hit], list[Hit]]:
    """Return the hits the list does not suppress, then those it does, each in their order."""
    kept: list[Hit] = []
    suppressed: list[Hit] = []
    for hit in hits:
        (suppressed if suppression.suppresses(hit) else kept).append(hit)
    return kept, suppressed
