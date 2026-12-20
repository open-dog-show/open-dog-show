"""The per-Finding record (ADR-0030, ADR-0034): one per verified Finding, standing or fallen.

A record carries what the Scoreboard measures a Finding by: its class and
row, where it is, its Failure identity and which attempt on it this is, what
the reviewer claimed and offered, the Verifier's verdict and proof and who
judged, a standing disposition Finding's Disposition, and the fingerprint of
the lines it cites, the Suppression list's key; a fallen disposition's
proposal stays in its claim. Each is held to
`payload/schemas/finding-record.schema.json` before it is written, and named
by its tip and a digest of what deduplication tells Findings apart by, its
identity, line, hit and claim, so two Findings of one review never share a
file. The review writes them under the runner's folder, and the review job
in CI writes each to the Scoreboard under `finding/` on its branch, keyed the
same, where the writer stamps it and holds it to the schema's stamped record.
"""

import hashlib
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.git import BranchFile
from payload.programs.review.findings import identity
from payload.programs.schemas import Definition, validate
from payload.programs.scoreboard import Kind, Record

if TYPE_CHECKING:
    from payload.programs.review.findings import Verified

SCHEMA = Definition("finding-record.schema.json", "finding")
DIGEST = 16


@dataclass(frozen=True)
class FindingRecord:
    """One verified Finding as the Scoreboard records it, on the review's range.

    `symbol` encloses its line, `attempt` counts its identity's reports, and
    `hunk` is the fingerprint of the lines it cites.
    """

    base: str
    tip: str
    verified: Verified
    symbol: str
    attempt: int
    hunk: str

    @property
    def identity(self) -> str:
        """Return the Finding's Failure identity."""
        return identity(self.verified.finding, self.symbol)


def record_document(record: FindingRecord) -> dict[str, object]:
    """Return the record's document, held to its schema.

    Raises:
        ModelInvalidError: the document misfits the Finding record's schema.
    """
    verified = record.verified
    finding = verified.finding
    proposal = finding.proposal if verified.verdict.stands else None
    document: dict[str, object] = {
        "kind": "finding",
        "base": record.base,
        "tip": record.tip,
        "class": finding.review_class.value,
        "row": finding.row,
        "file": finding.file,
        "line": finding.line,
        "symbol": record.symbol,
        "identity": record.identity,
        "attempt": record.attempt,
        "claim": finding.claim,
        "evidence": finding.quote or finding.proof,
        "reviewer": finding.reviewer,
        "verdict": verified.verdict.value,
        "proof": verified.proof,
        "judge": verified.judge,
        "disposition": None
        if proposal is None
        else {"name": proposal.name, "settles": proposal.settles},
        "hunk": record.hunk,
    }
    validate(document, SCHEMA, f"the Finding record of {record.identity}")
    return document


def record_key(record: FindingRecord) -> str:
    """Return the record's key: its tip and a digest of its identity, line, hit and claim."""
    finding = record.verified.finding
    hit = 0 if finding.candidate is None else finding.candidate.number
    key = f"{record.identity}\n{finding.line}\n{hit}\n{finding.claim}"
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:DIGEST]
    return f"{record.tip}-{digest}"


def scoreboard_record(record: FindingRecord) -> Record:
    """Return the record as the Scoreboard's writer takes it, under its key."""
    return Record(Kind.FINDING, record_key(record), record_document(record))


def record_file(record: FindingRecord) -> BranchFile:
    """Return the record as its file: `finding/<tip>-<digest>.json`, keys sorted, LF."""
    document = record_document(record)
    content = json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    path = f"{Kind.FINDING.value}/{record_key(record)}.json"
    return BranchFile(path, content.encode("utf-8"))
