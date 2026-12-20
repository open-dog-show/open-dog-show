"""What a Ticket review disposed (ADR-0030, ADR-0032): the entries of its dispositions file.

Every review run leaves the dispositions file the closure Gate reads
(`dispositions_file.py`): each standing Finding, each Finding a live
Suppression-list entry suppressed, each disposition candidate no standing
disposition disposes, and each Finding the branch's last earlier review
failed on that this one no longer reports, each with its Disposition and who
judged, or open. A Finding is fixed when a re-review no longer reports it,
judged by the re-review, or by the Verifier whose verdict rejected it when
the re-review raised it again, so a verdict that flipped never reads as a
fix; suppressed when an entry the human wrote suppresses it; and a stop once
the Stop its disposition fires is issued. A script-fed hit is disposed by a
disposition that settles it, a domain constant or an equivalent mutant, only
once a Verifier on another model than the filler proved it; one left to the
human stays open until the human's Suppression-list entry or a change of the
code takes the hit away, so the filling agent never disposes one
(HAR-REV-DISP). A rule or defect Finding, and a disposition that asks for
work, stays open until it is fixed, suppressed or stopped. The closure Gate
is red on every open entry (HAR-GATE-CLOSURE).
"""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from payload.programs.dispositions_file import FIXED, STOP, SUPPRESSED, Disposed
from payload.programs.model_assignment import HUMAN
from payload.programs.review.findings import Verdict

if TYPE_CHECKING:
    from payload.programs.review.findings import Finding
    from payload.programs.review.inputs import Candidate
    from payload.programs.review.records import FindingRecord

RE_REVIEW = "the re-review"


@dataclass(frozen=True)
class Closing:
    """What a review's Dispositions are read from.

    `records` holds each verified Finding's record, `suppressed` each Finding a
    live entry suppressed with its Failure identity, `undisposed` each
    disposition candidate no standing disposition disposes, `earlier` the
    identities the branch's last earlier review failed on, and `stopped` the
    identities a Stop was issued for.
    """

    records: tuple[FindingRecord, ...]
    suppressed: tuple[tuple[str, Finding], ...] = ()
    undisposed: tuple[Candidate, ...] = ()
    earlier: tuple[str, ...] = ()
    stopped: frozenset[str] = frozenset()


def disposed(closing: Closing) -> tuple[Disposed, ...]:
    """Return every entry the review leaves: standing, suppressed, undisposed hits, then fixed."""
    standing = [
        _standing(record, closing.stopped)
        for record in closing.records
        if record.verified.verdict.stands
    ]
    suppressed = [
        Disposed(identity, finding.row, finding.file, SUPPRESSED, HUMAN)
        for identity, finding in closing.suppressed
    ]
    hits = [
        Disposed(f"candidate {c.number}: {c.hit}", c.hit.row, c.hit.path)
        for c in closing.undisposed
    ]
    reported = {entry.subject for entry in (*standing, *suppressed)}
    rejected = _rejected(closing.records)
    fixed = [
        Disposed(identity, "", "", FIXED, rejected.get(identity, RE_REVIEW))
        for identity in closing.earlier
        if identity not in reported
    ]
    return (*standing, *suppressed, *hits, *fixed)


def _rejected(records: tuple[FindingRecord, ...]) -> dict[str, str]:
    """Return, per identity the review raised and its Verifier rejected, who rejected it and how."""
    judged: dict[str, str] = {}
    for record in records:
        verified = record.verified
        if not verified.verdict.stands:
            judged.setdefault(record.identity, f"{verified.judge}, rejected as {verified.verdict}")
    return judged


def _standing(record: FindingRecord, stopped: frozenset[str]) -> Disposed:
    """Return a standing Finding's entry: a stop, a proved settling disposition, or open."""
    verified = record.verified
    finding = verified.finding
    entry = Disposed(record.identity, finding.row, finding.file)
    if record.identity in stopped:
        return replace(entry, disposition=STOP, judge=verified.judge)
    proposal = finding.proposal
    if proposal is not None and proposal.settles and verified.verdict is Verdict.PROVED:
        return replace(entry, disposition=proposal.name, judge=verified.judge)
    return entry
