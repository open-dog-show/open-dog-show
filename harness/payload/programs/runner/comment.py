"""CI's per-commit comment on the pull request (ADR-0032, ADR-0035): its layout, written and read.

The gate job writes it. On a stormed context it is the trust ledger rendering
(`ledger/rendering.py`), then the closure's section, then the Evidence report
folded in a collapsed block, so the human merges from the ledger without
opening the report; on a Legacy context, which has no ledger, it is the
report alone. Its last line is always the Claim record, which the
comment-replay counter reads (`counter.py`); a body without it zeroes every
count. The closure's section is held between two hidden markers: the gate
job leaves it saying the review has not closed yet, and the closure job
replaces it with its report, each Finding against the Rules it sits on, so
the commit's Findings sit above the fold though they exist only once the
review has run. A comment that holds no section, a Legacy one, gains it
last, before the record. The gate job's Self-drift step adds its findings on
the target's own instruction lines the same way, between markers of its own
(ADR-0050).
"""

from typing import TYPE_CHECKING

from payload.programs.runner.counter import RECORD_OPEN, record_line

if TYPE_CHECKING:
    from payload.programs.runner.counter import ClaimRecord

CLOSURE_OPEN = "<!-- gate-runner closure -->"
CLOSURE_CLOSE = "<!-- gate-runner closure end -->"
CLOSURE = (CLOSURE_OPEN, CLOSURE_CLOSE)
SELF_DRIFT = ("<!-- gate-runner self-drift -->", "<!-- gate-runner self-drift end -->")
FOLD_OPEN = "<details>\n<summary>Evidence report</summary>\n"
FOLD_CLOSE = "</details>"
PENDING = (
    "## Review closure\n\n"
    "The Ticket review has not closed on this commit yet. Once it has, the closure job "
    "writes each Finding and script-fed hit here, with its Disposition and the Rules it "
    "sits on.\n"
)


def gate_comment(report: str, record: ClaimRecord, ledger: str | None) -> str:
    """Return the gate job's comment: the ledger, the closure's section, the report folded.

    With no ledger, a Legacy context's, it is the report alone; the Claim
    record closes it either way.
    """
    if ledger is None:
        return f"{report.rstrip(chr(10))}\n{record_line(record)}\n"
    return (
        f"{ledger.rstrip(chr(10))}\n\n{_section(CLOSURE, PENDING)}\n\n"
        f"{FOLD_OPEN}\n{report.rstrip(chr(10))}\n\n{FOLD_CLOSE}\n{record_line(record)}\n"
    )


def finalised(body: str, section: str) -> str:
    """Return CI's comment with `section` as the closure's, its Claim record kept last.

    It replaces the section the comment holds, or goes last when it holds
    none, so a rerun leaves one.
    """
    return with_section(body, CLOSURE, section)


def with_self_drift(body: str, section: str) -> str:
    """Return CI's comment with `section` as the Self-drift check's, its Claim record kept last."""
    return with_section(body, SELF_DRIFT, section)


def with_section(body: str, markers: tuple[str, str], section: str) -> str:
    """Return CI's comment with `section` between `markers`, its Claim record kept last.

    It replaces the section those markers hold, or goes last when the comment
    holds none, so a rerun leaves one.
    """
    opening, ending = markers
    # A body edited on the forge's page comes back with CRLF; each line is read alike.
    lines = body.rstrip().splitlines()
    records = [line for line in lines if line.startswith(RECORD_OPEN)]
    kept = [line for line in lines if not line.startswith(RECORD_OPEN)]
    closing = "\n".join(records) + "\n"
    if opening not in kept:
        head = "\n".join(kept).rstrip("\n")
        return f"{head}\n\n{_section(markers, section)}\n\n{closing}"
    start = kept.index(opening)
    after = kept[start:]
    end = start + after.index(ending) + 1 if ending in after else len(kept)
    rest = "\n".join(kept[end:]).strip("\n")
    head = "\n".join(kept[:start]).rstrip("\n")
    tail = f"\n\n{rest}\n" if rest else "\n\n"
    return f"{head}\n\n{_section(markers, section)}{tail}{closing}"


def report_in(body: str) -> str:
    """Return the Evidence report a gate job's comment holds: the folded block, else the body.

    The Claim record is left out either way.
    """
    lines = [line for line in body.splitlines() if not line.startswith(RECORD_OPEN)]
    text = "\n".join(lines)
    if FOLD_OPEN not in text:
        return text.strip()
    folded = text[text.index(FOLD_OPEN) + len(FOLD_OPEN) :]
    end = folded.rfind(FOLD_CLOSE)
    return (folded if end < 0 else folded[:end]).strip()


def _section(markers: tuple[str, str], section: str) -> str:
    # The blank line ends a table the section closes with before the marker.
    opening, ending = markers
    return f"{opening}\n{section.rstrip(chr(10))}\n\n{ending}"
